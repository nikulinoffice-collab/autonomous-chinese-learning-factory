-- STEP 22.12/13: independent, fail-closed Shorts queue. No speech or AI quota operations.
create table lesson_private.short22_control(
 id boolean primary key default true check(id), enabled boolean not null default false,
 task_lease uuid, last_upload_day date, last_error text
);
insert into lesson_private.short22_control default values;
create table lesson_private.short22_jobs(
 n int primary key check(n between 1 and 1750), source_sha text not null check(source_sha ~ '^[0-9a-f]{64}$'),
 source_video text not null check(source_video ~ '^[A-Za-z0-9_-]{11}$'),
 state text not null default 'queued' check(state in ('queued','verified','uploading','processing','scheduling','scheduled','published','skipped','held')),
 plan jsonb, media bytea, media_sha text, session text, video text unique check(video ~ '^[A-Za-z0-9_-]{11}$'),
 slot date unique, at timestamptz, retry timestamptz not null default now(), changed timestamptz not null default now(),
 attempts int not null default 0, error text, published timestamptz,
 check(video is null or video<>source_video),
 check(media is null or octet_length(media) between 1 and 1000000)
);
create unique index short22_one_pending on lesson_private.short22_jobs ((true))
 where state in ('queued','verified','uploading','processing','scheduling','scheduled');
create table lesson_private.short22_metrics(
 n int not null references lesson_private.short22_jobs(n), milestone int not null check(milestone in (24,72,168,336,720)),
 observed timestamptz not null default now(), payload jsonb not null, primary key(n,milestone)
);
alter table lesson_private.short22_control enable row level security;
alter table lesson_private.short22_jobs enable row level security;
alter table lesson_private.short22_metrics enable row level security;
revoke all on lesson_private.short22_control,lesson_private.short22_jobs,lesson_private.short22_metrics from public,anon,authenticated,service_role;

create function lesson_private.short22_due() returns boolean language sql stable set search_path='' as $$
 select exists(select from lesson_private.short22_control where id and enabled)
 and (
 exists(select from lesson_private.short22_jobs where state in ('queued','verified','uploading','processing','scheduling','scheduled') and retry<=now())
 or (not exists(select from lesson_private.short22_jobs where state in ('queued','verified','uploading','processing','scheduling','scheduled'))
 and exists(select from lesson_private.outbox o where o.state='published' and o.published>=now()-interval '72 hours' and o.video is not null
 and not exists(select from lesson_private.short22_jobs j where j.n=o.n)
 and exists(select from storage.objects where bucket_id='mandarin-private' and name=public.mm18_edition()||'/'||lpad(o.n::text,greatest(2,length(o.n::text)),'0')||'.zip')))
 or exists(select from lesson_private.short22_jobs j where j.state='published' and j.retry<=now()
 and exists(select from unnest(array[24,72,168,336,720]) h where j.published+make_interval(hours=>h)<=now()
 and j.published+make_interval(hours=>h)>now()-interval '48 hours'
 and not exists(select from lesson_private.short22_metrics m where m.n=j.n and m.milestone=h)))
 )
$$;
revoke all on function lesson_private.short22_due() from public,anon,authenticated,service_role;

alter function public.mm12(jsonb) rename to mmshort22_parent;
revoke all on function public.mmshort22_parent(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare a text:=p->>'op'; r jsonb; s lesson_private.publisher; c lesson_private.short22_control;
 j lesson_private.short22_jobs; o lesson_private.outbox; v jsonb:=p->'value'; m bytea; target text; h int; valid boolean;
begin
 if a not in ('short22_claim','short22_guard','short22_reserve','short22_save','short22_metric') then
   r:=public.mmshort22_parent(p);
   if a='yt_claim' and r ? 'lease' and r->>'mode'='scheduled' and lesson_private.short22_due()
   then r:=r||'{"short22":true}'::jsonb;end if;
   return r;
 end if;
 select * into strict s from lesson_private.publisher where id for update;
 select * into strict c from lesson_private.short22_control where id for update;
 if not c.enabled or s.paused or s.mode<>'scheduled' or s.lease is null
 or s.lease is distinct from (p->>'lease')::uuid or s.expiry is null or s.expiry<=clock_timestamp()
 or exists(select from lesson_private.factory where id and expiry>now())
 then return '{"ok":false}'::jsonb; end if;
 if a='short22_claim' then
   if c.task_lease=s.lease then return '{}'::jsonb;end if;
   -- Skip the ten minutes before normal production windows (UTC). Existing publisher
   -- and Render locks also prevent concurrent work; this task has bounded time.
   if extract(minute from now() at time zone 'UTC') between 13 and 23
      and extract(hour from now() at time zone 'UTC') in (10,14,18) then return '{}'::jsonb;end if;
   select * into j from lesson_private.short22_jobs where state in ('queued','verified','uploading','processing','scheduling','scheduled') limit 1 for update;
   if found and j.retry>now() then return '{}'::jsonb;end if;
   if j.n is null then
     select * into o from lesson_private.outbox o1 where o1.state='published' and o1.published>=now()-interval '72 hours'
       and o1.video is not null and not exists(select from lesson_private.short22_jobs j1 where j1.n=o1.n)
       and exists(select from storage.objects where bucket_id='mandarin-private' and name=public.mm18_edition()||'/'||lpad(o1.n::text,greatest(2,length(o1.n::text)),'0')||'.zip')
       order by o1.n desc limit 1;
     if found then
       insert into lesson_private.short22_jobs(n,source_sha,source_video) values(o.n,o.sha,o.video) returning * into j;
     else
       select j1.* into j from lesson_private.short22_jobs j1 where j1.state='published' and j1.retry<=now()
         and exists(select from unnest(array[24,72,168,336,720]) hours where j1.published+make_interval(hours=>hours)<=now()
           and j1.published+make_interval(hours=>hours)>now()-interval '48 hours'
           and not exists(select from lesson_private.short22_metrics m1 where m1.n=j1.n and m1.milestone=hours))
         order by j1.n limit 1;
       if j.n is null then return '{}'::jsonb; end if;
       select max(hours) into h from unnest(array[24,72,168,336,720]) hours
        where j.published+make_interval(hours=>hours)<=now() and j.published+make_interval(hours=>hours)>now()-interval '48 hours'
        and not exists(select from lesson_private.short22_metrics m1 where m1.n=j.n and m1.milestone=hours);
     end if;
   end if;
   update lesson_private.short22_control set task_lease=s.lease where id;
   update lesson_private.short22_jobs set retry=now()+interval '30 minutes' where n=j.n;
   return (to_jsonb(j)-'media')||jsonb_build_object('kind',case when h is not null then 'metrics' else 'work' end,
      'milestone',h,'payload',case when j.state in ('verified','uploading') then replace(encode(j.media,'base64'),chr(10),'') end,
      'last_slot',(select max(slot) from lesson_private.short22_jobs),
      'recent',(select coalesce(jsonb_agg(x),'[]'::jsonb) from (select plan->>'fingerprint' as fingerprint from lesson_private.short22_jobs where plan is not null order by n desc limit 40) x),
      'observations',(select coalesce(jsonb_agg(x),'[]'::jsonb) from (select q.plan->>'format' as format,m1.payload->'analytics'->'averageViewPercentage' as retention
       from lesson_private.short22_metrics m1 join lesson_private.short22_jobs q using(n) where m1.observed>=now()-interval '29 days' and m1.milestone=168
       order by m1.observed desc limit 80) x));
 end if;
 if c.task_lease is distinct from s.lease then return '{"ok":false}'::jsonb;end if;
 select * into strict j from lesson_private.short22_jobs where n=(p->>'n')::int for update;
 if j.source_sha is distinct from p->>'source_sha' or not exists(select from lesson_private.outbox where n=j.n and sha=j.source_sha and video=j.source_video and state='published')
 then return '{"ok":false}'::jsonb;end if;
 if a='short22_guard' then return jsonb_build_object('ok',j.state not in ('held','skipped'));end if;
 if a='short22_reserve' then
   if j.state<>'verified' or j.session is not null or c.last_upload_day=(now() at time zone 'UTC')::date then return '{"ok":false}'::jsonb;end if;
   update lesson_private.short22_control set last_upload_day=(now() at time zone 'UTC')::date where id;
   return '{"ok":true}'::jsonb;
 end if;
 if a='short22_metric' then
   h:=(p->>'milestone')::int;
   if j.state<>'published' or h not in (24,72,168,336,720) or j.published+make_interval(hours=>h)>now()
     or not coalesce(jsonb_typeof(v)='object' and length(v::text)<40000,false) then return '{"ok":false}'::jsonb;end if;
   insert into lesson_private.short22_metrics(n,milestone,payload) values(j.n,h,v) on conflict(n,milestone) do nothing;
   return '{"ok":true}'::jsonb;
 end if;
 if not coalesce(jsonb_typeof(v)='object' and length(v::text)<1450000,false) then return '{"ok":false}'::jsonb;end if;
 target:=v->>'state';
 if target='defer' then
   update lesson_private.short22_jobs set retry=now()+interval '1 hour',attempts=least(attempts+1,100),error=left(v->>'error',60) where n=j.n;
   update lesson_private.short22_control set last_error=left(v->>'error',60) where id;
   return '{"ok":true}'::jsonb;
 end if;
 valid:=case j.state
 when 'queued' then target in ('verified','skipped','held')
 when 'verified' then target in ('uploading','held')
 when 'uploading' then target in ('processing','held')
 when 'processing' then target in ('scheduling','held')
 when 'scheduling' then target in ('scheduled','held')
 when 'scheduled' then target in ('published','held') else false end;
 if not coalesce(valid,false) then return '{"ok":false}'::jsonb;end if;
 if target='verified' then
   if not coalesce(jsonb_typeof(v->'plan')='object' and length((v->'plan')::text)<16000 and v->'plan'->>'source_sha'=j.source_sha
      and (v->'plan'->>'duration')::numeric between 20 and 45 and v->'plan'->>'fingerprint' ~ '^[0-9a-f]{64}$'
      and (v->'plan'->>'llm_tokens')::int=0 and (v->'plan'->>'tts_chars')::int=0 and v->>'sha' ~ '^[0-9a-f]{64}$',false)
      then return '{"ok":false}'::jsonb;end if;
   if exists(select from lesson_private.short22_jobs where plan->>'fingerprint'=v->'plan'->>'fingerprint' and n<>j.n) then return '{"ok":false}'::jsonb;end if;
   m:=decode(v->>'payload','base64');
   if not coalesce(octet_length(m) between 1 and 1000000 and encode(sha256(m),'hex')=v->>'sha',false) then return '{"ok":false}'::jsonb;end if;
   update lesson_private.short22_jobs set plan=v->'plan',media=m,media_sha=v->>'sha' where n=j.n;
 elsif target='uploading' then
   if not coalesce(v->>'session' ~ '^https://(www\.googleapis\.com|youtube\.googleapis\.com)/upload/' and length(v->>'session')<2000,false)
    then return '{"ok":false}'::jsonb;end if;
   update lesson_private.short22_jobs set session=v->>'session' where n=j.n;
 elsif target='processing' then
   if not coalesce(v->>'video' ~ '^[A-Za-z0-9_-]{11}$' and v->>'video'<>j.source_video,false)
      or exists(select from lesson_private.outbox where video=v->>'video') then return '{"ok":false}'::jsonb;end if;
   update lesson_private.short22_jobs set video=v->>'video',session=null where n=j.n;
 elsif target='scheduling' then
   if not coalesce((v->>'at')::timestamptz>now()+interval '10 minutes'
      and (v->>'at')::timestamptz<now()+interval '7 days'
      and ((v->>'at')::timestamptz at time zone 'America/New_York')::time='12:00'::time
      and not exists(select from lesson_private.short22_jobs where slot=((v->>'at')::timestamptz at time zone 'America/New_York')::date),false)
   then return '{"ok":false}'::jsonb;end if;
   update lesson_private.short22_jobs set at=(v->>'at')::timestamptz,slot=((v->>'at')::timestamptz at time zone 'America/New_York')::date where n=j.n;
 elsif target='published' then
   update lesson_private.short22_jobs set published=now(),media=null where n=j.n;
 elsif target in ('held','skipped') then
   update lesson_private.short22_jobs set media=null where n=j.n;
 end if;
 update lesson_private.short22_jobs set state=target,changed=now(),attempts=0,error=left(v->>'error',60),
    retry=case when target='scheduled' then greatest(now()+interval '30 minutes',coalesce(at,now())+interval '2 minutes') else now() end where n=j.n;
 update lesson_private.short22_control set last_error=left(v->>'error',60) where id;
 return '{"ok":true}'::jsonb;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
do $$ declare src text:=pg_get_functiondef('lesson_private.distribute()'::regprocedure);
begin
 if position('checked is null or' in src)=0 then raise exception 'distribution predicate drift';end if;
 execute replace(src,'checked is null or','(not paused and mode=''scheduled'' and lesson_private.short22_due()) or checked is null or');
end $$;
alter function public.mm14_panel(bigint) rename to mmshort22_panel_parent;
revoke all on function public.mmshort22_panel_parent(bigint) from public,anon,authenticated,service_role;
create function public.mm14_panel(uid bigint) returns jsonb language sql security definer set search_path='' as $$
 select p||jsonb_build_object('short22',jsonb_build_object('enabled',c.enabled,'error',c.last_error,
 'published',(select count(*) from lesson_private.short22_jobs where state='published'),
 'items',(select coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb) from (select n,state,video,slot,error,plan->>'format' as format,plan->>'duration' as duration from lesson_private.short22_jobs order by n desc limit 10) x),
 'metrics',(select coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb) from (select n,milestone,observed,payload from lesson_private.short22_metrics where observed>=now()-interval '29 days' order by observed desc limit 5) x)
 )) from (select public.mmshort22_panel_parent(uid) p) q cross join lesson_private.short22_control c where c.id and p is not null
$$;
revoke all on function public.mm14_panel(bigint) from public,anon,authenticated;
grant execute on function public.mm14_panel(bigint) to service_role;
select cron.schedule('mandarin-short22-retention','21 4 * * *',
 $job$delete from lesson_private.short22_metrics where observed<now()-interval '29 days';$job$);

