// Replace only the digest at deployment. The bearer secret stays on the worker.
const expected = "WORKER_SHA256";
const bucket = "mandarin-private";
const route = /^mandarin-private\/(0[1-9]|[1-9][0-9]+)\.zip$/;

Deno.serve(async (req: Request) => {
  const credential = req.headers.get("authorization") || "";
  if (!/^Bearer [0-9a-f]{64}$/.test(credential)) return new Response(null, {status: 403});
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(credential.slice(7)));
  const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
  if (hex !== expected) return new Response(null, {status: 403});

  const path = new URL(req.url).pathname.split("/lesson-store/").pop() || "";
  const list = path === "list/" + bucket && req.method === "POST";
  const get = path.startsWith("authenticated/") && route.test(path.slice(14)) && req.method === "GET";
  const write = route.test(path) && req.method === "POST";
  const job = path === "job" && req.method === "POST";
  if (!list && !get && !write && !job) return new Response(null, {status: 404});
  const length = Number(req.headers.get("content-length"));
  if (write && !(length > 0 && length <= 16000000)) return new Response(null, {status: 413});

  const key = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || "{}").default ||
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!key) return new Response(null, {status: 503});
  const headers = new Headers({"apikey":key, "x-upsert":"false",
      "content-type":list ? "application/json" : "application/zip"});
  if (key.startsWith("eyJ")) headers.set("Authorization", "Bearer " + key);
  const rpc = async (p: unknown) => {
    const h = new Headers(headers);
    h.set("content-type", "application/json");
    return fetch(Deno.env.get("SUPABASE_URL") + "/rest/v1/rpc/mm12", {
      method:"POST", headers:h, redirect:"error", body:JSON.stringify({p})
    });
  };
  if (job) {
    if (!(length > 0 && length < 1600000)) return new Response(null,{status:413});
    const p = await req.json();
    if (p?.op === "authorize") return new Response(null,{status:403});
    const r = await rpc(p);
    return new Response(r.ok ? r.body : null,{status:r.ok ? 200 : 409,
      headers:{"content-type":"application/json","cache-control":"no-store"}});
  }
  // Legacy physical paths are read-only after the edition switch.
  const edition = await fetch(Deno.env.get("SUPABASE_URL") + "/rest/v1/rpc/mm18_edition", {
    method:"POST", headers:new Headers({...Object.fromEntries(headers),"content-type":"application/json"}),
    redirect:"error", body:"{}"
  });
  const active = edition.ok ? await edition.json() : null;
  if (active !== "pilot" && active !== "step18" && active !== "step19") return new Response(null,{status:503});
  const prefix = active === "pilot" ? "" : active + "/";
  const storagePath = list ? path : path.replace(bucket + "/", bucket + "/" + prefix);
  let offset = 0;
  if (list) {
    const page = await req.json().catch(() => null);
    if (!page || typeof page !== "object") return new Response(null,{status:400});
    offset = page.offset ?? 0;
    if (!Number.isSafeInteger(offset) || offset < 0) return new Response(null,{status:400});
  }
  let bytes;
  if (write) {
    const token = req.headers.get("x-lease");
    if (!token) return new Response(null,{status:403});
    bytes = await req.arrayBuffer();
    const hash = await crypto.subtle.digest("SHA-256",bytes);
    const sha = Array.from(new Uint8Array(hash), b=>b.toString(16).padStart(2,"0")).join("");
    const check = await rpc({op:"authorize",token,sha,number:Number(path.slice(bucket.length+1,-4))});
    if (!check.ok || (await check.json()).ok !== true) return new Response(null,{status:409});
  }
  const response = await fetch(Deno.env.get("SUPABASE_URL") + "/storage/v1/object/" + storagePath, {
    method:req.method, headers, redirect:"error",
    body:list ? JSON.stringify({prefix,limit:100,offset,sortBy:{column:"name",order:"asc"}}) : write ? bytes : undefined
  });
  return new Response(response.ok ? response.body : null, {status:response.status,
    headers:{"content-type":get ? "application/zip" : "application/json","cache-control":"no-store"}});
});
