// Private stdin/stdout adapter: no network, writes or endpoint configuration.
import { readSync } from 'node:fs';
import { readStorageForDiagnosis } from './storage-p2-readback.mjs';
const buf=Buffer.alloc(131073);
let n=0;
while(n<buf.length) {
  const count=readSync(0,buf,n,buf.length-n,null);
  if(count===0)break;
  n+=count;
}
if(n===0 || n>=buf.length)throw Error('storage_snapshot_size');
const x=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(buf.subarray(0,n)));
if(!x || Object.keys(x).sort().join(',')!=='after,before,evidence,ref,run_id')throw Error('storage_snapshot_shape');
let reads=0;
const result=await readStorageForDiagnosis(x.run_id,x.ref,{
  readCoreSelection:async()=>structuredClone(reads++===0?x.before:x.after),
  readEvidence:async()=>structuredClone(x.evidence)
});
const raw=JSON.stringify(result);
if(Buffer.byteLength(raw)>65536)throw Error('storage_snapshot_output_size');
process.stdout.write(raw+'\n');
