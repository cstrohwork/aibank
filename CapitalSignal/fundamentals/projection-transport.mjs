// Verified browser-compatible transport primitive. Only an explicitly selected manifest may use it.
// A .gz object must be delivered as raw gzip bytes (no HTTP Content-Encoding).
const LIMIT = 4 * 1024 * 1024;
const hex = /^[a-f0-9]{64}$/;
const cikPattern = /^[0-9]{10}$/;
const validSize = n => Number.isInteger(n) && n >= 1 && n <= LIMIT;

async function boundedBytes(stream, expected) {
  if (!stream || !validSize(expected)) throw Error("Invalid bounded response");
  const reader = stream.getReader();
  const result = new Uint8Array(expected);
  let offset = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      if (!(value instanceof Uint8Array) || value.byteLength > expected - offset)
        throw Error("Transport length exceeds declared bound");
      result.set(value, offset);
      offset += value.byteLength;
    }
    if (offset !== expected) throw Error("Transport length mismatch");
    return result;
  } catch (error) {
    try { await reader.cancel(); } catch {}
    throw error;
  } finally { reader.releaseLock(); }
}
async function sha(bytes, subtle) {
  return Array.from(new Uint8Array(await subtle.digest("SHA-256", bytes)),
    v => v.toString(16).padStart(2, "0")).join("");
}
export async function decodeProjectionTransport(response, entry, manifest, {
  subtle = globalThis.crypto?.subtle, Inflate = globalThis.DecompressionStream
} = {}) {
  if (!entry || !cikPattern.test(entry.cik) || !hex.test(entry.sha256)
      || !hex.test(entry.transport_sha256)
      || entry.file !== entry.cik + "-" + entry.sha256 + ".json"
      || entry.transport_file !== entry.file + ".gz"
      || entry.transport_encoding !== "gzip"
      || !validSize(entry.bytes) || !validSize(entry.transport_bytes))
    throw Error("Invalid transport reference");
  if (!manifest || manifest.schema_version !== 1 || !hex.test(manifest.generation?.sha256)
      || typeof manifest.generation?.source_revision !== "string"
      || typeof manifest.as_of !== "string")
    throw Error("Invalid projection generation");
  if (!subtle || typeof Inflate !== "function") throw Error("Verified gzip unsupported");
  if (!response?.ok || response.headers.get("content-encoding"))
    throw Error("Raw gzip HTTP response required");
  const packed = await boundedBytes(response.body, entry.transport_bytes);
  if (await sha(packed, subtle) !== entry.transport_sha256)
    throw Error("Compressed checksum mismatch");
  const raw = await boundedBytes(new Blob([packed]).stream().pipeThrough(new Inflate("gzip")),
    entry.bytes);
  if (await sha(raw, subtle) !== entry.sha256) throw Error("Raw checksum mismatch");
  const value = JSON.parse(new TextDecoder("utf-8", {fatal:true}).decode(raw));
  if (value.schema_version !== 1 || value.issuer?.cik !== entry.cik
      || value.as_of !== manifest.as_of
      || value.generation?.sha256 !== manifest.generation.sha256
      || value.generation?.source_revision !== manifest.generation.source_revision)
    throw Error("Projection identity mismatch");
  // Caller must still apply the existing annual/quarterly view checks.
  return {raw, value};
}
