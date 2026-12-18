create schema if not exists lesson_private;
revoke all on schema lesson_private from public, anon, authenticated;
create table lesson_private.limits (
 provider text primary key, enabled boolean not null,
 cooldown timestamptz not null default '-infinity'
);
insert into lesson_private.limits(provider, enabled) values
 ('zai',true),('openrouter',true),('groq',false),('cloudflare',false);
create table lesson_private.requests (
 id uuid primary key default gen_random_uuid(),
 provider text not null references lesson_private.limits,
 reserved_at timestamptz not null default clock_timestamp(),
 units integer not null check (units between 1 and 4000), status integer
);
create index on lesson_private.requests(provider,reserved_at);
alter table lesson_private.requests enable row level security;
alter table lesson_private.limits enable row level security;
revoke all on all tables in schema lesson_private from public,anon,authenticated;
create function public.lesson_quota(provider_name text, units_requested int,
 reservation uuid, result_code int, wait_seconds int)
returns text language plpgsql security definer set search_path='' as $$
declare
 policy lesson_private.limits%rowtype;
 ts timestamptz;
 ticket uuid;
begin
 select * into strict policy from lesson_private.limits where provider=provider_name for update;
 ts:=clock_timestamp();
 if reservation is not null then
   if result_code is null or result_code not between 100 and 599 then return 'invalid'; end if;
   update lesson_private.requests set status=result_code
    where id=reservation and provider=provider_name and status is null;
   if not found then return 'invalid'; end if;
   update lesson_private.limits set cooldown=greatest(cooldown,
    ts+make_interval(secs=>greatest(least(coalesce(wait_seconds,0),604800),
     case when result_code in (401,402,403) then 86400 when result_code=429 then 60 else 0 end)))
    where provider=provider_name;
   return 'ok';
 end if;
 if not policy.enabled then return 'disabled'; end if;
 if policy.cooldown>ts or units_requested is null or units_requested not between 1 and 4000 then return 'quota'; end if;
 delete from lesson_private.requests where provider=provider_name and reserved_at<=ts-interval '30 days';
 if (select count(*)>=7 or coalesce(sum(units) filter(where reserved_at>ts-interval '60 seconds'),0)+units_requested>8000
     from lesson_private.requests where provider=provider_name and reserved_at>ts-interval '24 hours')
 then return 'quota'; end if;
 insert into lesson_private.requests(provider,units) values(provider_name,units_requested) returning id into ticket;
 return ticket::text;
end $$;
revoke execute on function public.lesson_quota(text,int,uuid,int,int) from public,anon,authenticated;
grant execute on function public.lesson_quota(text,int,uuid,int,int) to service_role;
