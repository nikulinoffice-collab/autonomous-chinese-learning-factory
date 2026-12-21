-- Daily allowance and independently bounded attempts. No reset job or history deletion.
lock table lesson_private.factory in share row exclusive mode;
do $$
begin
 if exists(select from lesson_private.factory where expiry>now() or draft is not null or pending is not null)
 or exists(select from lesson_private.script_work where latest#>>'{data,stage}'='CP08')
 then raise exception 'wait for safe boundary';end if;
 if md5((select prosrc from pg_proc where oid='lesson_private.script_cap(text)'::regprocedure)) is distinct from 'c3937c20fa5a037c9ec89a9cf363b205'
 or md5((select prosrc from pg_proc where oid='public.lesson_quota(text,integer,uuid,integer,integer)'::regprocedure)) is distinct from '22544818b18766ba4dca9d992b881e1b'
 or md5((select prosrc from pg_proc where oid='lesson_private.forecast161(integer)'::regprocedure)) is distinct from 'a3bfd580dfc118377def5e9061cf2c72'
 or md5((select prosrc from pg_proc where oid='lesson_private.resources()'::regprocedure)) is distinct from '88f2a81ab7df6537f52796c580469c10'
 then raise exception 'unexpected predecessor'; end if;
 execute replace(pg_get_functiondef('lesson_private.script_cap(text)'::regprocedure),
   'when ''openrouter'' then 40','when ''openrouter'' then 45');
end $$;
create table lesson_private.router_sample164(
 singleton boolean primary key default true check(singleton), observed timestamptz not null,
 spent int not null check(spent>=0), total int not null check(total between 1 and 100000000 and spent<=total));
alter table lesson_private.router_sample164 enable row level security;
revoke all on lesson_private.router_sample164 from public,anon,authenticated;

-- Copy only numeric counters from the worker's authenticated checkpoint.
create function lesson_private.capture_router164() returns trigger language plpgsql security definer set search_path='' as $$
declare p jsonb:=new.latest#>'{data,preflight,openrouter}'; t timestamptz;
begin
 if p->>'status'='200' and (p->>'sample_ms') ~ '^[0-9]{13}$'
 and (p->>'used') ~ '^[0-9]{1,9}$' and (p->>'limit') ~ '^[0-9]{1,9}$'
 and (p->>'remaining') ~ '^[0-9]{1,9}$' then
 t:=to_timestamp((p->>'sample_ms')::bigint/1000.0);
 if t between clock_timestamp()-interval '10 minutes' and clock_timestamp()+interval '5 seconds'
 and (p->>'used')::int+(p->>'remaining')::int=(p->>'limit')::int and (p->>'limit')::int between 1 and 100000000 then
 insert into lesson_private.router_sample164 as prev(observed,spent,total)
 values(t,(p->>'used')::int,(p->>'limit')::int)
 on conflict(singleton) do update set observed=excluded.observed,spent=excluded.spent,total=excluded.total
 where excluded.observed>prev.observed;
 end if;
 end if;
 return new;
end $$;
revoke all on function lesson_private.capture_router164() from public,anon,authenticated;
create trigger router_sample164 after insert or update of latest on lesson_private.script_work
 for each row execute function lesson_private.capture_router164();

create function lesson_private.router164(ts timestamptz) returns jsonb language sql stable security definer set search_path='' as $$
 with bounds as (select date_trunc('day',ts,'UTC') d), sample as (
 select d,observed,spent,total from bounds left join lesson_private.router_sample164
 on observed>=d and observed<=ts
 ), stats as (
 select d,observed,spent,total,count(r.id)::int attempts,
 count(r.id) filter(where status is null or status not in (400,401,402,403,404,429))::int charged,
 count(r.id) filter(where reserved_at>=observed)::int newer
 from sample left join lesson_private.requests r on provider='openrouter' and reserved_at>=d and reserved_at<=ts
 group by d,observed,spent,total
 ), budget as (
 select *,least(lesson_private.script_cap('openrouter'),greatest(0,coalesce(total,50)-5)) cap,
 greatest(charged,coalesce(spent+newer,0)) used from stats)
 select jsonb_build_object('cap',cap,'used',used,'attempts',attempts,'attempt_cap',60,
 'available',greatest(0,least(cap-used,60-attempts)),'observed',observed,'external_used',spent,
 'external_limit',total,'reset_at',d+interval '24 hours') from budget
$$;
revoke all on function lesson_private.router164(timestamptz) from public,anon,authenticated;

-- Keep the existing provider row lock, cooldown, receipt and 60-second checks.
do $$
declare src text:=pg_get_functiondef('public.lesson_quota(text,integer,uuid,integer,integer)'::regprocedure);
begin
 src:=replace(src,'count(*)>=lesson_private.script_cap(provider_name)',
 $a$case when provider_name='openrouter' then (lesson_private.router164(ts)->>'available')::int<1
 else count(*)>=lesson_private.script_cap(provider_name) end$a$);
 src:=replace(src,'requests(provider,units) values(provider_name,units_requested)',
 'requests(provider,units,reserved_at) values(provider_name,units_requested,ts)');
 if strpos(src,'router164(ts)')=0 or strpos(src,'units_requested,ts)')=0 then raise exception 'reservation guard';end if;
 execute src;
end $$;

create or replace function lesson_private.resources() returns jsonb language sql security definer set search_path='' as $$
 with daily as (select lesson_private.router164(now()) b), totals as (
 select l.provider,enabled,cooldown,lesson_private.script_cap(l.provider) cap,
 count(r.id) ct,min(reserved_at) oldest,
 sum(units) filter(where reserved_at>now()-interval '60 seconds') recent,max(reserved_at) latest
 from lesson_private.limits l left join lesson_private.requests r on r.provider=l.provider
 and r.reserved_at>now()-interval '24 hours' group by 1,2,3
 ), slots as (
 select *,greatest(cooldown,case when provider='openrouter' then
   case when (b->>'available')::int=0 then (b->>'reset_at')::timestamptz end
   when ct>=cap then oldest+interval '24 hours' end,
 case when recent>4000 then latest+interval '60 seconds' end) retry from totals cross join daily)
 select jsonb_object_agg(provider,jsonb_build_object('enabled',enabled,'used',ct,'cap',cap,
 'retry',retry,'ready',enabled and retry<=now())||case when provider='openrouter' then b else '{}'::jsonb end) from slots
$$;

create or replace function lesson_private.forecast161(needed int) returns jsonb language sql stable security definer set search_path='' as $$
 with providers as (
 select provider,cooldown,lesson_private.script_cap(provider) cap
 from lesson_private.limits where enabled and provider in ('openrouter','zai','groq','cloudflare')
 ), tickets as (
 select r.* from lesson_private.requests r join providers using(provider) where reserved_at>now()-interval '24 hours'
 ), releases as (
 select reserved_at+interval '24 hours' t from tickets where provider<>'openrouter'
 union select date_trunc('day',now(),'UTC')+interval '24 hours' from providers where provider='openrouter'
 ), instants(t) as (
 select now() union select cooldown from providers where cooldown>now()
 union select t from releases
 union select reserved_at+interval '60 seconds' from tickets where reserved_at>now()-interval '60 seconds'
 ), caps as (
 select t,p.provider,case when p.cooldown>t or coalesce(sum(r.units) filter(where reserved_at>t-interval '60 seconds'),0)>4000
 then 0 when p.provider='openrouter' then (lesson_private.router164(t)->>'available')::int
 else greatest(0,p.cap-count(r.id)) end slots
 from instants cross join providers p left join tickets r on r.provider=p.provider and r.reserved_at>t-interval '24 hours'
 group by t,p.provider,p.cooldown,p.cap
 ), totals as (select t,sum(slots) total from caps group by t)
 select jsonb_build_object('first_release',(select min(t) from releases),
 'full_at',min(t) filter(where total>=needed),'pair_at',min(t) filter(where total>=2),
 'remaining',coalesce(max(total) filter(where t=now()),0)) from totals
$$;
