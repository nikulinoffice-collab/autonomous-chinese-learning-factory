-- Only OpenRouter uses the zero-price router AND a zero-price provider filter.
create function lesson_private.script_cap(p text) returns integer
language sql immutable set search_path='' as $$select case when p='openrouter' then 12 else 7 end$$;
revoke all on function lesson_private.script_cap(text) from public,anon,authenticated;

do $migration$
declare core text:=pg_get_functiondef('lesson_private.mm12(jsonb)'::regprocedure);
 quota text:=pg_get_functiondef('public.lesson_quota(text,integer,uuid,integer,integer)'::regprocedure);
 pattern text:='^(pcm-[a-f0-9]{64}|zip-[0-9]{2})$';
begin
 if (length(core)-length(replace(core,pattern,'')))<>2*length(pattern)
 or position('count(*)>=7 or' in quota)=0
 or position('update lesson_private.factory set draft=p' in core)=0 then raise exception 'unexpected checkpoint policy';end if;
 core:=replace(core,pattern,'^(candidate-v1|pcm-[a-f0-9]{64}|zip-[0-9]{2})$');
 core:=replace(core,'update lesson_private.factory set draft=p',
  $change$delete from lesson_private.parts where key='candidate-v1';
  update lesson_private.factory set draft=p$change$);
 execute core;
 execute replace(quota,'count(*)>=7 or','count(*)>=lesson_private.script_cap(provider_name) or');
end $migration$;

create or replace function lesson_private.resources() returns jsonb language sql security definer set search_path='' as $$
 with totals as (
 select l.provider,enabled,cooldown,lesson_private.script_cap(l.provider) cap,
 count(r.id) ct,min(reserved_at) oldest,
 sum(units) filter(where reserved_at>now()-interval '60 seconds') recent,max(reserved_at) latest
 from lesson_private.limits l left join lesson_private.requests r on r.provider=l.provider
 and r.reserved_at>now()-interval '24 hours' group by 1,2,3
 ), slots as (
 select *,greatest(cooldown,case when ct>=cap then oldest+interval '24 hours' end,
 case when recent>4000 then latest+interval '60 seconds' end) retry from totals)
 select jsonb_object_agg(provider,jsonb_build_object('enabled',enabled,'used',ct,'cap',cap,
 'retry',retry,'ready',enabled and retry<=now())) from slots
$$;
-- Extra attempts only after a worker explicitly deferred for capacity.
-- Preserve pauses, daily limit, claim fencing, existing dispatch and preview rules.
create function lesson_private.retry_script() returns void language plpgsql security definer set search_path='' as $$
declare f lesson_private.factory; resources jsonb; available int; router int; issued bigint;
begin
 select * into strict f from lesson_private.factory where id for update;
 if f.stage<>'failed/script/wait_capacity/review capacity' or f.changed>now()-interval '5 minutes'
 or f.expiry>now() or f.pending is not null or f.draft is not null
 or exists(select from lesson_private.telegram where paused)
 or exists(select from lesson_private.tg_runs where at>now()-interval '10 minutes')
 or (select count(*) from lesson_private.tg_runs where at>now()-interval '24 hours')>=5
 then return;end if;
 resources:=lesson_private.resources();
 select count(*),coalesce(max((value->>'cap')::int-(value->>'used')::int) filter(where key='openrouter'),0)
 into available,router from jsonb_each(resources) where key in ('openrouter','groq','zai') and (value->>'ready')::boolean;
 if router<2 and available<2 then return;end if;
 issued:=lesson_private.daily();
 if issued is not null then update lesson_private.factory set stage='script/resume_queued',changed=now() where id;end if;
end $$;
revoke all on function lesson_private.retry_script() from public,anon,authenticated;
select cron.schedule('mandarin-script-recovery','*/5 * * * *','select lesson_private.retry_script()');
