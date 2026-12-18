// Replace only the digest at deployment. The bearer secret stays on the worker.
const expected = "WORKER_SHA256";
Deno.serve(async (req: Request) => {
  const credential = req.headers.get("authorization") || "";
  if (!/^Bearer [0-9a-f]{64}$/.test(credential)) return new Response(null, {status: 403});
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(credential.slice(7)));
  const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
  if (hex !== expected) return new Response(null, {status: 403});
  if (req.method !== "POST" || !(Number(req.headers.get("content-length")) <= 512)) {
    return new Response(null, {status:400});
  }
  const input = await req.json();
  const key = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || "{}").default ||
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!key) return new Response(null, {status:503});
  const headers = new Headers({"apikey":key,"content-type":"application/json"});
  if (key.startsWith("eyJ")) headers.set("Authorization","Bearer " + key);
  const response = await fetch(Deno.env.get("SUPABASE_URL") + "/rest/v1/rpc/lesson_quota", {
    method:"POST", headers, redirect:"error",
    body:JSON.stringify({provider_name:input.name, units_requested:input.units ?? null,
      reservation:input.ticket ?? null, result_code:input.status ?? null, wait_seconds:input.wait ?? 0})
  });
  return response.ok ? Response.json(await response.json()) : new Response(null,{status:503});
});
