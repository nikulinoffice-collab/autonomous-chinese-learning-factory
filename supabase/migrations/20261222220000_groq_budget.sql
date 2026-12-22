-- Use more of the measured free Groq allowance. Groq reports a separate daily limit
-- for each model, and the factory takes at most 60% of one of them in total.
do $$
begin
 if md5((select prosrc from pg_proc where oid='lesson_private.script_cap(text)'::regprocedure)) is distinct from '75173c9bc398511e0198962ec4c7f3e8'
 then raise exception 'unexpected predecessor'; end if;
end $$;

-- The newest answer with limit headers decides, so a malformed answer (400) no longer
-- lowers the ceiling. A refusal lowers it: rate limits for an hour, access for a day.
-- Waiting time after a refusal is still kept in lesson_private.limits.cooldown.
create or replace function lesson_private.script_cap(p text) returns integer language sql stable security definer set search_path=''
as $$
 select case p when 'openrouter' then 45 when 'cloudflare' then 4 when 'groq' then coalesce((
  select case when z.status in ('401','402','403','429') or z.tokens<8000 then 7
   else greatest(7,least(60,z.requests*6/10)) end::int
  from (
   select id,e->>'http_status' status,(e->>'epoch')::bigint epoch,
    (e->>'groq_limit_requests')::bigint requests,(e->>'groq_limit_tokens')::bigint tokens
   from lesson_private.script_events where e->>'provider'='groq' and e->>'sent'='true'
   order by id desc limit 100
  ) z
  where z.epoch between extract(epoch from now())-case when z.status='429' then 3600 else 86400 end
   and extract(epoch from now())+60
  and (z.status in ('401','402','403','429') or z.requests is not null and z.tokens is not null)
  order by z.id desc limit 1),7) else 7 end
$$;
revoke all on function lesson_private.script_cap(text) from public,anon,authenticated;
