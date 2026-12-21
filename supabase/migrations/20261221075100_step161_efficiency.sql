-- Activate only with the compatible Render worker. Lock out concurrent claims.
lock table lesson_private.factory in share row exclusive mode;
do $$
begin
 if exists(select from lesson_private.factory where expiry>now() or draft is not null or pending is not null)
 or exists(select from lesson_private.script_work where latest#>>'{data,stage}'='CP08')
 then raise exception 'wait for safe boundary';end if;
 if md5((select prosrc from pg_proc where oid='lesson_private.admission16()'::regprocedure))<>'ada4d46c15fbd75e4b03cccb06374fbc'
 then raise exception 'unexpected predecessor'; end if;
end $$;
create table lesson_private.step161_snapshot(
 n int primary key,saved_at timestamptz not null default now(),latest jsonb not null,previous jsonb);
alter table lesson_private.step161_snapshot enable row level security;
revoke all on lesson_private.step161_snapshot from public,anon,authenticated;
insert into lesson_private.step161_snapshot(n,latest,previous) select n,latest,previous from lesson_private.script_work;

-- Predict capacity at each release/cooldown event, without counting future reservations.
create function lesson_private.forecast161(needed int) returns jsonb language sql stable security definer set search_path='' as $$
 with providers as (
 select provider,cooldown,lesson_private.script_cap(provider) cap
 from lesson_private.limits where enabled and provider in ('openrouter','zai','groq')
 ), tickets as (
 select r.* from lesson_private.requests r join providers using(provider) where reserved_at>now()-interval '24 hours'
 ), instants(t) as (
 select now() union select cooldown from providers where cooldown>now()
 union select reserved_at+interval '24 hours' from tickets
 union select reserved_at+interval '60 seconds' from tickets where reserved_at>now()-interval '60 seconds'
 ), caps as (
 select t,p.provider,case when p.cooldown>t or coalesce(sum(r.units) filter(where reserved_at>t-interval '60 seconds'),0)>4000
 then 0 else greatest(0,p.cap-count(r.id)) end slots
 from instants cross join providers p left join tickets r on r.provider=p.provider and r.reserved_at>t-interval '24 hours'
 group by t,p.provider,p.cooldown,p.cap
 ), totals as (
 select t,sum(slots) total from caps group by t
 )
 select jsonb_build_object('first_release',(select min(reserved_at)+interval '24 hours' from tickets),
 'full_at',min(t) filter(where total>=needed),'pair_at',min(t) filter(where total>=2),
 'remaining',coalesce(max(total) filter(where t=now()),0)) from totals
$$;
revoke all on function lesson_private.forecast161(int) from public,anon,authenticated;
do $$ begin execute replace(pg_get_functiondef('lesson_private.admission16()'::regprocedure),'lesson_private.admission16()','lesson_private.admission16_base()'); end $$;
revoke all on function lesson_private.admission16_base() from public,anon,authenticated;
create or replace function lesson_private.admission16() returns jsonb language plpgsql stable security definer set search_path='' as $$
declare g jsonb:=lesson_private.admission16_base(); st jsonb; fc jsonb;
 needed int:=(g->>'required')::int; reason text:=g->>'reason'; due timestamptz; ready_at timestamptz;
 partial_ok boolean; f lesson_private.factory; tick timestamptz; stats jsonb;
begin
 select * into strict f from lesson_private.factory where id;
 select latest->'data' into st from lesson_private.script_work where n=jsonb_array_length(f.history)+1;
 fc:=lesson_private.forecast161(needed);
 partial_ok:=coalesce(st->>'next' in ('dialog1','dialog2','dialogs','grammar') and
     (fc->>'full_at')::timestamptz<=now()+interval '24 hours',false);
 ready_at:=(fc->>case when partial_ok then 'pair_at' else 'full_at' end)::timestamptz;
 if reason in ('reserve_review','interval','backoff','ready') and f.draft is null and not coalesce(st->>'verdict'='PASS',false) then
   select greatest(max(at)+interval '10 minutes',
     case when count(*) filter(where at>now()-interval '1 hour')>=3 then
      (array_agg(at order by at desc))[3]+interval '1 hour' end)
   into due from lesson_private.tg_runs;
   due:=greatest(due,f.changed+interval '5 minutes',to_timestamp((st->>'retry_at')::bigint));
   if ready_at is null or ready_at>now() then reason:='reserve_review';
     due:=case when ready_at is not null then greatest(due,ready_at) end;
   elsif to_timestamp((st->>'retry_at')::bigint)>now() then reason:='backoff';
   elsif due>now() then reason:='interval';
   else reason:='ready';due:=null;end if;
   g:=g||jsonb_build_object('reason',reason,'resume',due);
   if due is not null and isfinite(due) then
    tick:=date_bin(interval '5 minutes',due,timestamptz '2000-01-01');
    if tick<due then tick:=tick+interval '5 minutes';end if;
   end if;
 end if;
 select jsonb_agg(x) into stats from (
  select e->>'role' task,e->>'model' model,count(*) sent,
   count(*) filter(where e->>'code' in ('valid','pass')) accepted,
   count(*) filter(where e->>'code'='quota') limited,
   count(*) filter(where e->>'code'='length') truncated,
   sum((e->>'tokens')::int) tokens,count(*) filter(where e->>'tokens' is null) unknown
  from (select e from lesson_private.script_events where e->>'sent'='true' order by id desc limit 100) z
  group by 1,2 order by max((e->>'attempt')::int) desc limit 16) x;
 return g||fc||jsonb_build_object('policy',161,'partial',partial_ok,'minimum',case when partial_ok then 2 else needed end,
 'tick',tick,'rows',st->'progress','task_stats',stats);
end $$;
revoke all on function lesson_private.admission16() from public,anon,authenticated;
