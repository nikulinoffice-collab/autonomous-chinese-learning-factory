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
  if(url.endsWith("/mm18_edition"))return Response.json("step18");
  calls.push(url);
  if(url.includes("/list/"))assert.equal(JSON.parse(opts.body).prefix,"step18/");
  else assert.ok(url.endsWith("/step18/01.zip"));
  assert.equal(opts.headers.get("apikey"),"stub");
  assert.equal(opts.headers.get("x-upsert"),"false");
  assert.equal(opts.headers.has("authorization"),false);
  return new Response("ok");
};
await import("data:text/javascript,"+encodeURIComponent(stripTypeScriptTypes(source)));
async function check(method,path,status,key=token) {
  const request = new Request("https://stub.invalid/functions/v1/lesson-store/"+path,{
    method,headers:{authorization:"Bearer "+key,"content-length":"3"},
    body:method==="POST"?path.startsWith("list/")?"{}":"abc":undefined});
  assert.equal((await handler(request)).status,status);
}
const item="mandarin-private/01.zip";
await check("POST",item,403,"0".repeat(64));
await check("DELETE",item,404);
await check("POST","mandarin-private/31.zip",403);
await check("POST","another/01.zip",404);
await check("POST","list/mandarin-private",200);
await check("POST",item,403);
await check("GET","authenticated/"+item,200);
assert.equal(calls.length,2);
await check("POST","mandarin-private/031.zip",404);
await check("POST","mandarin-private/00.zip",404);
let authorized;
globalThis.fetch = async (url, opts) => {
  if(url.endsWith("/mm18_edition"))return Response.json("step18");
  if(url.endsWith("/mm12")){
    authorized=JSON.parse(opts.body).p.number;
    return Response.json({ok:true});
  }
  assert.ok(url.endsWith("/step18/"+authorized+".zip"));
  return new Response("ok");
};
for (const n of [31,100,1000]) {
  const request = new Request("https://stub.invalid/functions/v1/lesson-store/mandarin-private/"+n+".zip",{
    method:"POST",headers:{authorization:"Bearer "+token,"x-lease":"stub","content-length":"3"},body:"abc"});
  assert.equal((await handler(request)).status,200);
  assert.equal(authorized,n);
}
for (const [edition,status,path] of [["pilot",200,"/mandarin-private/01.zip"],["step19",200,"/mandarin-private/step19/01.zip"],["step20",200,"/mandarin-private/step20/01.zip"],["step21",503,null]]) {
  let read=null;
  globalThis.fetch = async (url) => {
    if(url.endsWith("/mm18_edition"))return Response.json(edition);
    read=url;
    return new Response("ok");
  };
  await check("GET","authenticated/"+item,status);
  assert.ok(path ? read.endsWith(path) : read===null);
}
console.log("Storage checks passed");
