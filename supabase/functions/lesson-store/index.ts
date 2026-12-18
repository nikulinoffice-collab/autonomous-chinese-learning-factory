// Replace only the digest at deployment. The bearer secret stays on the worker.
const expected = "WORKER_SHA256";
const bucket = "mandarin-private";
const route = /^mandarin-private\/(0[1-9]|[12][0-9]|30)\.zip$/;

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
  if (!list && !get && !write) return new Response(null, {status: 404});
  const length = Number(req.headers.get("content-length"));
  if (write && !(length > 0 && length <= 16000000)) return new Response(null, {status: 413});

  const key = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || "{}").default ||
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!key) return new Response(null, {status: 503});
  const headers = new Headers({"apikey":key, "x-upsert":"false",
      "content-type":list ? "application/json" : "application/zip"});
  if (key.startsWith("eyJ")) headers.set("Authorization", "Bearer " + key);
  const response = await fetch(Deno.env.get("SUPABASE_URL") + "/storage/v1/object/" + path, {
    method:req.method, headers, redirect:"error",
    body:list ? JSON.stringify({prefix:"",limit:100}) : write ? await req.arrayBuffer() : undefined
  });
  return new Response(response.ok ? response.body : null, {status:response.status,
    headers:{"content-type":get ? "application/zip" : "application/json","cache-control":"no-store"}});
});
