// Review-only harness: actual retained projection bundles, browser Web Streams,
// Web Crypto and DecompressionStream. No production requests or writes.
import assert from "node:assert/strict";
import {readFile, mkdtemp, readdir, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {createHash, webcrypto} from "node:crypto";
import {decodeProjectionTransport} from "./security_fundamentals_transport_decoder.mjs";
const dir = process.argv[2];
if (!dir) throw Error("Projection directory required");
const digest = v => createHash("sha256").update(v).digest("hex");
const manifest = JSON.parse(await readFile(join(dir,"manifest.json"),"utf8"));
const opts = {subtle:webcrypto.subtle, Inflate:DecompressionStream};
// Exercise exact Python-produced candidate bytes rather than a second encoding.
const staging = await mkdtemp(join(tmpdir(),"fundamentals-transport-"));
const candidate = join(staging,"candidate");
let checks = 0;
try {
const report = execFileSync("python", [
  fileURLToPath(new URL("./security_fundamentals_transport_probe.py",import.meta.url)),
  dir,"--candidate-output",candidate
], {encoding:"utf8"});
const prefix = "FUNDAMENTALS_TRANSPORT_BUDGET_PROBE ";
const line = report.trim().split("\n").find(s=>s.startsWith(prefix));
assert.ok(line,"missing materialization evidence");
const measurement = JSON.parse(line.slice(prefix.length));
const indexName = "experimental-transport-index.json";
const indexBytes = await readFile(join(candidate,indexName));
const transport = JSON.parse(indexBytes);
assert.equal(transport.transport_status,"experimental_not_published");
assert.equal(transport.transport_schema_version,1);
assert.equal(transport.issuers.length,manifest.issuers.length);
assert.equal(measurement.verified_roundtrips,manifest.issuers.length);
assert.equal(measurement.candidate_index_bytes,indexBytes.length);
assert.equal(measurement.candidate_within_budget,true);
const {issuers: unusedRows,transport_status,transport_schema_version,...originalFields}=transport;
const {issuers: ignored,...sourceFields}=manifest;
assert.deepEqual(originalFields,sourceFields);
const entries = new Map(transport.issuers.map(row=>[row.cik,row]));
assert.equal(entries.size,manifest.issuers.length);
assert.deepEqual((await readdir(candidate)).sort(),
  [indexName,...transport.issuers.map(row=>row.transport_file)].sort());
let compressedBytes = 0;

const reject = async (fn, pattern) => {await assert.rejects(fn,pattern);checks++};
for (const row of manifest.issuers) {
  const raw = await readFile(join(dir,row.file));
  assert.equal(raw.length,row.bytes);
  assert.equal(digest(raw),row.sha256);
  const e = entries.get(row.cik);
  assert.ok(e,"missing materialized issuer");
  const {transport_file,transport_bytes,transport_sha256,transport_encoding,...rawReference}=e;
  assert.deepEqual(rawReference,row);
  assert.equal(transport_file,row.file+".gz");
  assert.equal(transport_encoding,"gzip");
  const packed = await readFile(join(candidate,transport_file));
  assert.equal(packed.length,transport_bytes);
  assert.equal(digest(packed),transport_sha256);
  compressedBytes += packed.length;
  const decode = (data=packed, entry=e, m=manifest, headers={}) =>
    decodeProjectionTransport(new Response(data,{headers}),entry,m,opts);
  const result = await decode();
  assert.deepEqual(Buffer.from(result.raw),raw);
  assert.deepEqual(result.value,JSON.parse(raw));
  checks++;
  await reject(()=>decode(packed,{...e,transport_file:"../bad.gz"}),/Invalid transport reference/);
  await reject(()=>decode(packed,{...e,transport_bytes:packed.length-1}),/declared bound/);
  await reject(()=>decode(packed,{...e,transport_bytes:packed.length+1}),/length mismatch/);
  const changed=Buffer.from(packed);changed[10]^=1;
  await reject(()=>decode(changed),/Compressed checksum/);
  await reject(()=>decode(packed,{...e,bytes:raw.length-1}),/declared bound/);
  await reject(()=>decode(packed,{...e,bytes:raw.length+1}),/length mismatch/);
  const different="f".repeat(64);
  assert.notEqual(different,e.sha256);
  await reject(()=>decode(packed,{...e,sha256:different,file:e.cik+"-"+different+".json",
    transport_file:e.cik+"-"+different+".json.gz"}),/Raw checksum/);
  await reject(()=>decode(packed,e,{...manifest,as_of:"1900-01-01"}),/identity mismatch/);
  await reject(()=>decode(packed,e,manifest,{"content-encoding":"gzip"}),/Raw gzip HTTP/);
  const broken=packed.subarray(0,packed.length-8);
  await reject(()=>decode(broken,{...e,transport_bytes:broken.length,
    transport_sha256:digest(broken)}),error =>
      /unexpected|invalid|end|length/i.test(error?.message ?? "") ||
      (error instanceof TypeError && error.code === "Z_BUF_ERROR" &&
       /unexpected end of file/i.test(error.cause?.message ?? "")));
}
assert.equal(measurement.candidate_bundle_bytes,compressedBytes);
assert.equal(measurement.candidate_total_bytes,compressedBytes+indexBytes.length);
assert.equal(measurement.raw_manifest_sha256,digest(await readFile(join(dir,"manifest.json"))));
console.log("FUNDAMENTALS_BROWSER_TRANSPORT_REHEARSAL "+JSON.stringify({
  issuer_count:manifest.issuers.length,checks,generation:manifest.generation.sha256,
  candidate_total_bytes:measurement.candidate_total_bytes,
  scope:"Node Web API compatibility; exact Python-materialized gzip and experimental index from actual retained JSON; no hosted browser or deployment"
}));

} finally { await rm(staging,{recursive:true,force:true}); }
