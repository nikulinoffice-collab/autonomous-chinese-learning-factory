// Optional scheduled function, requires explicit retention opt-in and a dedicated secret.
// The incoming request cannot supply an object name or bucket.
Deno.serve(async (req: Request) => {
  const secret = Deno.env.get("RETIRE_CRON_TOKEN");
  if (req.method !== "POST" || !secret || secret.length < 48 ||
      req.headers.get("authorization") !== "Bearer " + secret)
    return new Response(null,{status:403});
  const key = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || "{}").default ||
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!key) return new Response(null,{status:503});
  const headers = new Headers({apikey:key,"Content-Type":"application/json"});
  if (key.startsWith("eyJ")) headers.set("authorization","Bearer "+key);
  const base = Deno.env.get("SUPABASE_URL");
  const result = await fetch(base+"/rest/v1/rpc/mm14_retire",{
    method:"POST",headers,redirect:"error",body:"{}"
  });
  if (!result.ok) return new Response(null,{status:503});
  const path = await result.json();
  if (path === null) return new Response(null,{status:204});
  if (typeof path !== "string" || !/^(?:step(?:1[89]|20)\/)?(0[2-9]|[1-9][0-9]+)\.zip$/.test(path))
    return new Response(null,{status:409});
  const res = await fetch(base+"/storage/v1/object/mandarin-private",{
    method:"DELETE",headers,redirect:"error",body:JSON.stringify({prefixes:[path]})
  });
  return new Response(null,{status:res.ok ? 204 : 502});
});
