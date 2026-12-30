import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import assert from 'node:assert/strict';
const token='q'.repeat(60);
let handler;
globalThis.Deno={serve:f=>handler=f,env:{get:k=>({RETIRE_CRON_TOKEN:token,SUPABASE_URL:'https://stub.invalid',SUPABASE_SERVICE_ROLE_KEY:'fake'})[k]}};
await import('data:text/javascript,'+encodeURIComponent(stripTypeScriptTypes(readFileSync('supabase/functions/retire-archive/index.ts','utf8'))));
const req=()=>new Request('https://stub.invalid',{method:'POST',headers:{Authorization:'Bearer '+token},body:'{"path":"01.zip"}'});
for(const candidate of [null,'01.zip','../02.zip','02.zip/','10.zip','100.zip','step18/02.zip','step18/100.zip','step19/02.zip','step20/02.zip','step20/01.zip','step19/01.zip','step18/01.zip','step18/../02.zip','step17/02.zip','step18/step18/02.zip']){
 let deleted=[];
 globalThis.fetch=async (url,args)=>{
   if(args.method==='DELETE') deleted=JSON.parse(args.body).prefixes;
   return Response.json(candidate);
 };
 assert.equal((await handler(new Request('https://stub.invalid'))).status,403);
 await handler(req());
 assert.deepEqual(deleted,['10.zip','100.zip','step18/02.zip','step18/100.zip','step19/02.zip','step20/02.zip'].includes(candidate)?[candidate]:[]);
}
console.log('16 retention cases passed');
