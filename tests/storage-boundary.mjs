import {readFileSync} from "node:fs";
import {createHash, randomBytes} from "node:crypto";
import {stripTypeScriptTypes} from "node:module";
import assert from "node:assert/strict";
const token = randomBytes(32).toString("hex");
const source = readFileSync("supabase/functions/lesson-store/index.ts","utf8")
  .replace("WORKER_SHA256",createHash("sha256").update(token).digest("hex"));
let handler;
globalThis.Deno = {serve: f => handler=f, env:{get:k=>({
  SUPABASE_URL:"https://stub.invalid",SUPABASE_SECRET_KEYS:'{"default":"stub"}'
})[k]}};
const calls = [];
globalThis.fetch = async (url, opts) => {
  calls.push(url);
  assert.equal(opts.headers.get("apikey"),"stub");
  assert.equal(opts.headers.get("x-upsert"),"false");
  assert.equal(opts.headers.has("authorization"),false);
  return new Response("ok");
};
await import("data:text/javascript,"+encodeURIComponent(stripTypeScriptTypes(source)));
async function check(method,path,status,key=token) {
  const request = new Request("https://stub.invalid/functions/v1/lesson-store/"+path,{
    method,headers:{authorization:"Bearer "+key,"content-length":"3"},
    body:method==="POST"?"abc":undefined});
  assert.equal((await handler(request)).status,status);
}
const item="mandarin-private/01.zip";
await check("POST",item,403,"0".repeat(64));
await check("DELETE",item,404);
await check("POST","mandarin-private/31.zip",404);
await check("POST","another/01.zip",404);
await check("POST","list/mandarin-private",200);
await check("POST",item,200);
await check("GET","authenticated/"+item,200);
assert.equal(calls.length,3);
console.log("7 storage checks passed");
