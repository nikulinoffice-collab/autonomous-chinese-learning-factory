// Store only SHA-256 digests in the deployed source.
const workerHash = "WORKER_SHA256";
const cleanupHash = "CLEANUP_SHA256";
const bucket = "mandarin-previews";
const pathPattern = /^(test|daily)\/(0[1-9]|[1-9][0-9]+)-[a-f0-9]{64}\.mp4$/;

async function sha(data: ArrayBuffer) {
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
}

Deno.serve(async (req: Request) => {
  const auth = req.headers.get("authorization") || "";
  const path = new URL(req.url).pathname.split("/lesson-preview/").pop() || "";
  if (req.method !== "POST" || !/^Bearer [0-9a-f]{64}$/.test(auth)) return new Response(null,{status:403});
  const digest = await sha(new TextEncoder().encode(auth.slice(7)).buffer as ArrayBuffer);
  if (digest !== (path==="prune" ? cleanupHash : workerHash)) return new Response(null,{status:403});
  const key = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || "{}").default ||
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!key) return new Response(null,{status:503});
  const base = Deno.env.get("SUPABASE_URL");
  async function send(url:string,method:string,body?:ArrayBuffer|object) {
    const headers = new Headers({apikey:key,"x-upsert":"false"});
    if (key.startsWith("eyJ")) headers.set("Authorization","Bearer "+key);
    headers.set("Content-Type",body instanceof ArrayBuffer ? "video/mp4" : "application/json");
    return await fetch(base+url,{method,headers,redirect:"error",body:body instanceof ArrayBuffer ? body : JSON.stringify(body)});
  }
  async function rpc(args:object) {
    const result = await send("/rest/v1/rpc/lesson_preview","POST",args);
    if (!result.ok) throw new Error("index");
    return await result.json();
  }
  const storage = "/storage/v1/object/";
  async function prune() {
    const files = await rpc({action:"prune"});
    if (!Array.isArray(files)||files.some(x=>typeof x!=="string"||!pathPattern.test(x))) throw new Error("scope");
    if (files.length) {
      const result = await send(storage+bucket,"DELETE",{prefixes:files});
      if (!result.ok) throw new Error("cleanup");
      await result.body?.cancel();
      await rpc({action:"prune"});
    }
    return Response.json({removed:files.length});
  }
  if(path==="prune") return await prune();
  if(!pathPattern.test(path)) return new Response(null,{status:404});
  const size=Number(req.headers.get("content-length"));
  if(!(size>32 && size<=16000000)) return new Response(null,{status:413});
  const data=await req.arrayBuffer();
  const hash=await sha(data);
  if (size!==data.byteLength || !path.endsWith(hash+".mp4") || new TextDecoder().decode(data.slice(4,8))!=="ftyp")
    return new Response(null,{status:422});
  const name=bucket+"/"+path;
  const uploaded=await send(storage+name,"POST",data);
  await uploaded.body?.cancel();
  // Identical retries may find the immutable object already present.
  const read=await send(storage+"authenticated/"+name,"GET");
  if(!read.ok || await sha(await read.arrayBuffer())!==hash) return new Response(null,{status:502});
  const result=await send(storage+"sign/"+name,"POST",{expiresIn:604800});
  if(!result.ok) return new Response(null,{status:503});
  const signed=(await result.json()).signedURL;
  if(typeof signed!=="string" || !signed.startsWith("/object/sign/"+name+"?token=")) return new Response(null,{status:502});
  await rpc({action:"register",object_name:path,signed_path:signed});
  // Uploads never delete objects. Retention uses the separate authenticated cron route.
  return Response.json({sha256:hash});
});
