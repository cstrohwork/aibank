// Review-only harness: actual retained projection bundles, browser Web Streams,
// Web Crypto and DecompressionStream. No production requests or writes.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {gzipSync} from "node:zlib";
import {createHash, webcrypto} from "node:crypto";
import {decodeProjectionTransport} from "./security_fundamentals_transport_decoder.mjs";
const dir = process.argv[2];
if (!dir) throw Error("Projection directory required");
const digest = v => createHash("sha256").update(v).digest("hex");
const manifest = JSON.parse(await readFile(join(dir,"manifest.json"),"utf8"));
const opts = {subtle:webcrypto.subtle, Inflate:DecompressionStream};
let checks = 0;
const reject = async (fn, pattern) => {await assert.rejects(fn,pattern);checks++};
for (const row of manifest.issuers) {
  const raw = await readFile(join(dir,row.file));
  assert.equal(raw.length,row.bytes);
  assert.equal(digest(raw),row.sha256);
  const packed = gzipSync(raw,{level:6});
  const e = {...row,transport_file:row.file+".gz",transport_bytes:packed.length,
    transport_sha256:digest(packed),transport_encoding:"gzip"};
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
console.log("FUNDAMENTALS_BROWSER_TRANSPORT_REHEARSAL "+JSON.stringify({
  issuer_count:manifest.issuers.length,checks,generation:manifest.generation.sha256,
  scope:"Node Web API compatibility; actual retained JSON, locally encoded gzip; no hosted browser or deployment"
}));
