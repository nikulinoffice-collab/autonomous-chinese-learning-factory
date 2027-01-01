-- STEP 22: isolated, bounded organic growth tasks. Disabled until application deploy is verified.
create table lesson_private.growth22_control(
 id boolean primary key default true check(id), enabled boolean not null default false,
 reach_due timestamptz not null default now(), reach_status text not null default 'pending',
 reach_checked timestamptz, reach_day date, task jsonb, task_lease uuid, last_error text
);
insert into lesson_private.growth22_control default values;
create table lesson_private.growth22_work(
 n int not null check(n between 1 and 1750), video text not null check(video ~ '^[A-Za-z0-9_-]{11}$'),
 nav_key text, nav_retry timestamptz not null default '-infinity', nav_checked timestamptz,
 milestone int not null default 0 check(milestone in (0,24,72,168,336,720)),
 metrics_retry timestamptz not null default '-infinity', metrics_checked timestamptz,
 primary key(n,video)
);
create table lesson_private.growth22_samples(
 n int not null, video text not null, milestone int not null check(milestone in (24,72,168,336,720)),
 observed timestamptz not null default now(), payload jsonb not null,
 primary key(n,video,milestone)
);
create table lesson_private.growth22_reach(
 day date not null, n int not null, video text not null,
 impressions bigint not null check(impressions>=0), ctr numeric check(ctr>=0 and ctr<=100),
 observed timestamptz not null default now(), primary key(day,n,video)
);
alter table lesson_private.growth22_control enable row level security;
alter table lesson_private.growth22_work enable row level security;
alter table lesson_private.growth22_samples enable row level security;
alter table lesson_private.growth22_reach enable row level security;
revoke all on lesson_private.growth22_control,lesson_private.growth22_work,lesson_private.growth22_samples,lesson_private.growth22_reach from public,anon,authenticated,service_role;

create function lesson_private.growth22_next() returns jsonb language sql stable set search_path='' as $$
 with published as (
 select o.n,o.video,o.published,
   (select video from lesson_private.outbox where n=o.n-1 and state='published') prev,
   (select video from lesson_private.outbox where n=o.n+1 and state='published') next,
   (select max(h) from unnest(array[24,72,168,336,720]) h where o.published+make_interval(hours=>h)<=now()) milestone
 from lesson_private.outbox o where o.state='published' and o.video is not null and o.published is not null
 ), work as (
 select p.*, w.nav_key,w.nav_retry,w.metrics_retry,w.milestone done,
   coalesce(p.prev,'')||':'||coalesce(p.next,'') as wanted
 from published p left join lesson_private.growth22_work w using(n,video)
 ), tasks as (
 select 1 priority,n,jsonb_build_object('kind','navigation','n',n,'video',video,'previous',prev,'next',next,'key',wanted) task
 from work where nav_key is distinct from wanted and coalesce(nav_retry<=now(),true)
 union all select 2,0,jsonb_build_object('kind','reach') from lesson_private.growth22_control where id and reach_due<=now()
 union all select 3,n,jsonb_build_object('kind','metrics','n',n,'video',video,'published',published,'milestone',milestone,
 'reach',(select jsonb_build_object('day',g.day,'impressions',g.impressions,'ctr',g.ctr)
 from lesson_private.growth22_reach g where g.n=work.n and g.video=work.video
 and g.day>=current_date-7 and g.observed>=now()-interval '29 days' order by g.day desc limit 1))
 from work where milestone>coalesce(done,0) and coalesce(metrics_retry<=now(),true)
 )
 select task from tasks order by priority,n limit 1
$$;
revoke all on function lesson_private.growth22_next() from public,anon,authenticated,service_role;

alter function public.mm12(jsonb) rename to mm22_parent;
revoke all on function public.mm22_parent(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare a text:=p->>'op'; r jsonb; s lesson_private.publisher; c lesson_private.growth22_control;
 t jsonb; v jsonb:=p->'result'; k text; lesson int; vid text; report_day date;
begin
 if a not in ('growth22_task','growth22_save') then
   r:=public.mm22_parent(p);
   if a='yt_claim' and r ? 'lease' and r->>'mode'='scheduled'
     and (select enabled from lesson_private.growth22_control where id)
   then r:=r||'{"growth22":true}'::jsonb;end if;
   return r;
 end if;
 select * into strict s from lesson_private.publisher where id for update;
 select * into strict c from lesson_private.growth22_control where id for update;
 if not c.enabled or s.paused or s.mode<>'scheduled' or s.lease is null
    or s.lease is distinct from (p->>'lease')::uuid or s.expiry is null or s.expiry<=clock_timestamp()
 then return '{"ok":false}'::jsonb;end if;
 if a='growth22_task' then
   if c.task_lease=s.lease or exists(select from lesson_private.factory where id and expiry>now())
   then return '{}'::jsonb;end if;
   t:=lesson_private.growth22_next();
   if t is null then return '{}'::jsonb;end if;
   k:=t->>'kind'; lesson:=(t->>'n')::int;vid:=t->>'video';
   if k='reach' then
     update lesson_private.growth22_control set reach_due=now()+interval '6 hours' where id;
   else
     insert into lesson_private.growth22_work(n,video) values(lesson,vid) on conflict do nothing;
     if k='navigation' then
       update lesson_private.growth22_work set nav_retry=now()+interval '1 hour' where n=lesson and video=vid;
     else
       update lesson_private.growth22_work set metrics_retry=now()+interval '6 hours' where n=lesson and video=vid;
     end if;
   end if;
   update lesson_private.growth22_control set task=t,task_lease=s.lease where id;
   return t;
 end if;
 if c.task_lease is distinct from s.lease or c.task is distinct from p->'task'
   or not coalesce(jsonb_typeof(v)='object' and length(v::text)<750000,false)
 then return '{"ok":false}'::jsonb;end if;
 t:=c.task; k:=t->>'kind';lesson:=(t->>'n')::int;vid:=t->>'video';
 if k<>'reach' and not exists(select from lesson_private.outbox where n=lesson and video=vid and state='published')
 then return '{"ok":false}'::jsonb;end if;
 if k='navigation' and v->>'complete'='true' then
   update lesson_private.growth22_work set nav_key=t->>'key',nav_checked=now() where n=lesson and video=vid;
 elsif k='metrics' and v->>'complete'='true' then
   insert into lesson_private.growth22_samples(n,video,milestone,payload)
   values(lesson,vid,(t->>'milestone')::int,v-'complete')
   on conflict(n,video,milestone) do update set observed=now(),payload=excluded.payload;
   update lesson_private.growth22_work set milestone=(t->>'milestone')::int,metrics_checked=now() where n=lesson and video=vid;
 elsif k='reach' then
   if v->>'status'='ready' and jsonb_typeof(v->'rows')='array' and jsonb_array_length(v->'rows')<=1750 then
     report_day:=(v->>'day')::date;
     if report_day<current_date-30 or report_day>current_date then raise exception 'reach date';end if;
     -- A complete daily replacement also corrects late/backfilled reports.
     delete from lesson_private.growth22_reach where growth22_reach.day=report_day;
     insert into lesson_private.growth22_reach(day,n,video,impressions,ctr)
       select report_day,o.n,o.video,(x->>'impressions')::bigint,(x->>'ctr')::numeric
       from jsonb_array_elements(v->'rows') x join lesson_private.outbox o on o.video=x->>'video'
       where o.state='published';
     update lesson_private.growth22_control set reach_day=report_day where id;
   end if;
   update lesson_private.growth22_control set reach_status=coalesce(left(v->>'status',40),'error'),reach_checked=now(),
    reach_due=now()+case when v->>'status'='ready' then interval '24 hours' else interval '6 hours' end where id;
 end if;
 update lesson_private.growth22_control set task=null,last_error=left(v->>'error',80) where id;
 return '{"ok":true}'::jsonb;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;

-- Extend the current scheduling predicate without modifying existing release or recovery gates.
do $$ declare src text:=pg_get_functiondef('lesson_private.distribute()'::regprocedure);
begin
 if position('checked is null or' in src)=0 then raise exception 'distribution predicate drift';end if;
 execute replace(src,'checked is null or','(not paused and mode=''scheduled'' and (select enabled from lesson_private.growth22_control where id) and lesson_private.growth22_next() is not null) or checked is null or');
end $$;

-- Existing owner-only panel: display only current authorized observations; no estimated/derived metrics.
alter function public.mm14_panel(bigint) rename to mm22_panel_parent;
revoke all on function public.mm22_panel_parent(bigint) from public,anon,authenticated,service_role;
create function public.mm14_panel(uid bigint) returns jsonb language sql security definer set search_path='' as $$
 select p||jsonb_build_object('growth22',jsonb_build_object(
 'enabled',c.enabled,'reach_status',c.reach_status,'reach_checked',c.reach_checked,'reach_day',c.reach_day,'error',c.last_error,
 'navigation',(select count(*) from lesson_private.growth22_work w join lesson_private.outbox o using(n,video) where o.state='published' and w.nav_checked is not null),
 'samples',(select coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb) from (select n,milestone,observed,payload from lesson_private.growth22_samples where observed>=now()-interval '30 days' order by observed desc limit 5) x),
 'reach',(select coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb) from (select n,day,impressions,ctr from lesson_private.growth22_reach where observed>=now()-interval '30 days' and day>=current_date-30 order by day desc,n desc limit 5) x)
 )) from (select public.mm22_panel_parent(uid) p) b cross join lesson_private.growth22_control c where c.id and p is not null
$$;
revoke all on function public.mm14_panel(bigint) from public,anon,authenticated;
grant execute on function public.mm14_panel(bigint) to service_role;

-- Bound stored native YouTube analytics to 30 days even if the worker goes offline.
select cron.schedule('mandarin-growth22-retention','17 4 * * *',
 $job$delete from lesson_private.growth22_samples where observed<now()-interval '29 days';
 delete from lesson_private.growth22_reach where observed<now()-interval '29 days' or day<current_date-29;$job$);
