// Candidate-only bounded read helpers. A timeout covers headers AND body, not
// just fetch(). Fire-and-forget cancellation is intentional: an untrusted
// stream's cancel hook must not keep a rejected client request waiting.
export function discardBody(message) {
  try { if(message?.body&&!message.body.locked)void Promise.resolve(message.body.cancel()).catch(()=>{}); } catch {}
}
export function deadline(milliseconds) {
  if(!Number.isSafeInteger(milliseconds)||milliseconds<1||milliseconds>60000)throw Error('deadline configuration');
  const controller=new AbortController();
  const expired=()=>Error('deadline exceeded');
  const timer=setTimeout(()=>controller.abort(expired()),milliseconds);
  const signal=controller.signal;
  function wait(value) {
    const promise=Promise.resolve(value);
    if(signal.aborted){void promise.catch(()=>{});return Promise.reject(expired());}
    return new Promise((resolve,reject)=>{
      const onAbort=()=>{signal.removeEventListener('abort',onAbort);reject(expired());};
      signal.addEventListener('abort',onAbort,{once:true});
      promise.then(value=>{signal.removeEventListener('abort',onAbort);resolve(value);},
        error=>{signal.removeEventListener('abort',onAbort);reject(error);});
    });
  }
  async function fetchResponse(start) {
    // The late-response hook also handles a service binding or adapter that
    // ignores AbortSignal. The caller still fails closed and discards its body.
    return wait(Promise.resolve().then(()=>{if(signal.aborted)throw expired();return start(signal);}).then(response=>{
      if(signal.aborted){discardBody(response);throw expired();}return response;
    }));
  }
  return {signal,wait,fetchResponse,close(){clearTimeout(timer);}};
}
export async function readBounded(message,max,limit) {
  const length=message.headers.get('Content-Length');
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>max)){
    discardBody(message);throw Error('body size');
  }
  if(!message.body)throw Error('body missing');
  const reader=message.body.getReader();let size=0;
  let raw=new Uint8Array(Math.min(max,4096));
  try{
    for(;;){
      const {done,value}=await limit.wait(reader.read());
      if(done)break;
      if(!(value instanceof Uint8Array)||size+value.length>max)throw Error('body size');
      if(size+value.length>raw.length){
        const grown=new Uint8Array(Math.min(max,Math.max(size+value.length,raw.length*2)));
        grown.set(raw.subarray(0,size));raw=grown;
      }
      raw.set(value,size);size+=value.length;
    }
  }catch(error){
    // A cancellation hook itself may stall; do not await it.
    try{void Promise.resolve(reader.cancel()).catch(()=>{});}catch{}
    throw error;
  }finally{reader.releaseLock();}
  return raw.slice(0,size);
}
