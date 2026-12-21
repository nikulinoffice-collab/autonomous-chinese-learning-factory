-- Workers Free. Keep the 3400-character Aura allowance; 4 text requests at <=4000 units.
lock table lesson_private.factory in share row exclusive mode;
do $$
declare src text;
begin
 if exists(select from lesson_private.factory where expiry>now() or draft is not null or pending is not null)
 then raise exception 'wait for safe boundary';end if;
 if (select md5(prosrc) from pg_proc where oid='lesson_private.script_cap(text)'::regprocedure) is distinct from 'ce28c09e9f1e894089f109a697bd88ad' or
 (select md5(prosrc) from pg_proc where oid='lesson_private.forecast161(integer)'::regprocedure) is distinct from '35cd5c472e801be64cbeb05b70cefe3d'
 then raise exception 'unexpected predecessor'; end if;
 src:=pg_get_functiondef('lesson_private.forecast161(integer)'::regprocedure);
 execute replace(src,$a$('openrouter','zai','groq')$a$,$b$('openrouter','zai','groq','cloudflare')$b$);
end $$;
create or replace function lesson_private.script_cap(p text) returns integer language sql immutable set search_path=''
as $$select case p when 'openrouter' then 40 when 'cloudflare' then 4 else 7 end$$;
create table lesson_private.step162_snapshot(n int primary key,saved_at timestamptz not null default now(),latest jsonb not null,previous jsonb);
alter table lesson_private.step162_snapshot enable row level security;
revoke all on lesson_private.step162_snapshot from public,anon,authenticated;
insert into lesson_private.step162_snapshot(n,latest,previous) select n,latest,previous from lesson_private.script_work;
update lesson_private.limits set enabled=true where provider='cloudflare';
-- Distinguish attempts from confirmed provider responses. A rejected or unknown request
-- still occupies the rolling safety ceiling; we cannot infer a quota refund from HTTP.
create view lesson_private.route_audit162 with (security_invoker=true) as
 select provider,count(*) reservations,count(*) filter(where status=200) responses,
 count(*) filter(where status in (400,401,402,403,404,429)) rejected,
 count(*) filter(where status=429) rate_limited,
 count(*) filter(where status is null or status not in (200,400,401,402,403,404,429)) uncertain
 from lesson_private.requests where reserved_at>now()-interval '24 hours' group by provider;
revoke all on lesson_private.route_audit162 from public,anon,authenticated;
