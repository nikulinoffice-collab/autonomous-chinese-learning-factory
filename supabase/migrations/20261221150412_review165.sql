-- Upgrade at a checkpoint boundary only. No lesson data is overwritten.
lock table lesson_private.factory in share row exclusive mode;
do $$
begin
 if exists(select from lesson_private.factory where expiry>now() or draft is not null or pending is not null)
 or exists(select from lesson_private.script_work where latest#>>'{data,stage}'='CP08')
 then raise exception 'wait for safe boundary';end if;
 if md5((select prosrc from pg_proc where oid='lesson_private.admission16()'::regprocedure)) is distinct from '3abfa6ae240210332a9b3ec4e0b281dc'
 then raise exception 'unexpected predecessor'; end if;
end $$;
create table lesson_private.step165_snapshot(
 n int primary key,saved_at timestamptz not null default now(),latest jsonb not null,previous jsonb);
alter table lesson_private.step165_snapshot enable row level security;
revoke all on lesson_private.step165_snapshot from public,anon,authenticated;
insert into lesson_private.step165_snapshot(n,latest,previous) select n,latest,previous from lesson_private.script_work;

create or replace function lesson_private.admission16() returns jsonb language plpgsql stable security definer set search_path='' as $$
declare burst int:=6; independent_groq boolean; g jsonb:=lesson_private.admission16_base(); st jsonb; fc jsonb;
 needed int:=(g->>'required')::int; reason text:=g->>'reason'; due timestamptz; ready_at timestamptz;
 partial_ok boolean; f lesson_private.factory; tick timestamptz; stats jsonb; res jsonb; reviewer_at timestamptz; later boolean:=false;
begin
 select * into strict f from lesson_private.factory where id;
 select latest->'data' into st from lesson_private.script_work where n=jsonb_array_length(f.history)+1;
 fc:=lesson_private.forecast161(needed);
 res:=lesson_private.resources();
 -- Metadata only grants eligibility, worker probes again before every run.
 select exists(
  select from (values ('qwen/qwen3.8-27b','qwen3827b'),('openai/gpt-oss-120b','gptoss120b')) as m(id,normalized)
  where (st#>'{preflight,groq,reviewers}') ? m.id
  and not exists(select from jsonb_each(coalesce(st->'owners','{}')) o where o.value ? m.normalized)
  and coalesce((st#>>array['profiles','review','holds',m.id])::bigint,0)<=extract(epoch from now())
 ) into independent_groq;
 if st->>'next'='review' and independent_groq and (res#>>'{groq,ready}')::boolean then burst:=8; end if;
 -- Fixed routes are only eligible when their model was not a contributor.
 -- OpenRouter eligibility is refined against its free catalogue by Python.
 select min(case when (v->>'ready')::boolean then now() else (v->>'retry')::timestamptz end)
 into reviewer_at from jsonb_each(res) t(k,v)
 where k in ('openrouter','cloudflare','zai','groq') and (v->>'enabled')::boolean
 and (k='openrouter' or (k='groq' and (independent_groq or st#>'{preflight,groq,reviewers}' is null)) or
   ((k<>'groq' or coalesce((st#>>'{preflight,groq,listed}')::boolean,true)) and not exists(
   select from jsonb_each(coalesce(st->'owners','{}')) o
   where o.value ? (case k when 'cloudflare' then 'gemma426ba4bit' when 'zai' then 'glm47flash' else 'gptoss20b' end))));
 later:=coalesce((res#>>'{openrouter,enabled}')::boolean and not (res#>>'{openrouter,ready}')::boolean
    and (res#>>'{openrouter,retry}')::timestamptz between now() and now()+interval '24 hours',false);
 partial_ok:=coalesce(st->>'next' in ('dialog1','dialog2','dialogs','grammar') and
     (fc->>'full_at')::timestamptz<=now()+interval '24 hours',false);
 ready_at:=(fc->>case when partial_ok then 'pair_at' else 'full_at' end)::timestamptz;
 if reason in ('reserve_review','interval','backoff','ready') and f.draft is null and not coalesce(st->>'verdict'='PASS',false) then
   if st->>'next'='review' then ready_at:=reviewer_at; end if;
   if later and partial_ok and (fc->>'remaining')::int>=1 then ready_at:=now();end if;
   select greatest(max(at)+interval '4 minutes',
     case when count(*) filter(where at>now()-interval '1 hour')>=burst then
      (array_agg(at order by at desc))[burst]+interval '1 hour' end)
   into due from lesson_private.tg_runs;
   due:=greatest(due,f.changed+interval '3 minutes',to_timestamp((st->>'retry_at')::bigint));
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
  select e->>'role' task,e->>'model' model,coalesce(e->>'provider','legacy') provider,count(*) sent,
   sum(coalesce((e->>'new_units')::int,0)) gained,
   count(*) filter(where e->>'useful'='1' and e->>'prompt_version'='163.1') useful,
   count(*) filter(where e->>'prompt_version'='163.1') measured,
   sum((e->>'tokens')::int) filter(where e->>'prompt_version'='163.1') measured_tokens,
   count(*) filter(where e->>'prompt_version'='163.1' and e->>'tokens' is null) gaps,
   (array_agg(e->>'rating' order by id desc))[1] rating,
   count(*) filter(where e->>'code' in ('valid','pass')) accepted,
   count(*) filter(where e->>'code'='quota') limited,
   count(*) filter(where e->>'code'='length') truncated,
   sum((e->>'tokens')::int) tokens,count(*) filter(where e->>'tokens' is null) unknown
  from (select e,id from lesson_private.script_events where e->>'sent'='true' order by id desc limit 100) z
  group by 1,2,3 order by max(id) desc limit 16) x;
 return g||fc||jsonb_build_object('policy',161,'partial',partial_ok,'minimum',case when later and partial_ok then 1 when partial_ok then 2 else needed end,
 'hourly_cap',burst,'later_review',later,'reviewer_at',reviewer_at,'units',st->'units','local_fixes',st->'local_fixes','tick',tick,'rows',st->'progress','task_stats',stats);
end $$;
revoke all on function lesson_private.admission16() from public,anon,authenticated;
