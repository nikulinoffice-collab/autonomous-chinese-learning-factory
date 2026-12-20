-- Atomic private progress under the existing worker lease. Only the latest two
-- versions are needed. The last approved state also supplies timing provenance.
create table lesson_private.script_work(
 n integer primary key, latest jsonb not null, previous jsonb, updated timestamptz not null default now());
create table lesson_private.script_events(
 id bigint generated always as identity primary key,n integer not null, at timestamptz not null default now(), e jsonb not null);
alter table lesson_private.script_work enable row level security;
alter table lesson_private.script_events enable row level security;
revoke all on lesson_private.script_work,lesson_private.script_events from public,anon,authenticated;
create function lesson_private.production_status() returns jsonb language sql stable security definer set search_path='' as $$
 with f as (select jsonb_array_length(history)+1 n from lesson_private.factory where id),
 latest as (select latest->'data' d from lesson_private.script_work join f using(n)),
 recent as (select id,e,n from lesson_private.script_events order by id desc limit 100),
 scores as (select e->>'model' model,e->>'role' role,round(avg((e->>'rating')::numeric),1) rating,count(*) calls
 from recent group by 1,2 order by calls desc limit 12)
 select jsonb_build_object(
 'step',(select d->>'stage' from latest),'attempt',(select d->'attempt' from latest),
 'sections',(select d->'done' from latest),'issues',(select (select count(*) from jsonb_object_keys(d->'fix')) from latest),
 'recent',(select jsonb_agg(e order by id desc) from (select e,id from recent join f using(n) order by id desc limit 8) r),
 'scores',(select jsonb_agg(to_jsonb(s)) from scores s),
 'buffer',(select count(*) from lesson_private.outbox where state in ('queued','uploading','processing','ready','scheduling','scheduled')),
 'scheduled',(select count(*) from lesson_private.outbox where state='scheduled'),
 'published',(select count(*) from lesson_private.outbox where state='published'),
 'active',(select mode='scheduled' and not paused from lesson_private.publisher where id),
 'resume',(select max(at)+interval '10 minutes' from lesson_private.tg_runs))
$$;
revoke all on function lesson_private.production_status() from public,anon,authenticated;
alter function public.mm12(jsonb) rename to mm152_parent;
revoke all on function public.mm152_parent(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare a text:=p->>'op'; r jsonb; f lesson_private.factory; pos int; w lesson_private.script_work;
 v jsonb:=p->'value'; ev jsonb:=p->'event';
begin
 if a in ('checkpoint152','approve','claim') then
  select * into strict f from lesson_private.factory where id for update;
  pos:=jsonb_array_length(f.history)+1;
  select * into w from lesson_private.script_work where n=pos;
  if a='claim' and f.pending is null and cardinality(f.previews)=0 and
   (select count(*) from lesson_private.outbox where state not in ('published','removed','archived','private_done'))>=5
  then return '{"busy":true,"buffer_full":true}';end if;
  if a='checkpoint152' then
   if f.owner is null or f.owner is distinct from (p->>'token')::uuid or f.expiry is null or f.expiry<=now()
    or f.draft is not null or f.pending is not null or pos is distinct from (p->>'number')::int
    or coalesce(jsonb_typeof(v->'data')<>'object' or length(v::text)>80000 or v->>'hash' !~ '^[a-f0-9]{64}$',true)
   then raise exception 'invalid working copy';end if;
   insert into lesson_private.script_work(n,latest) values(pos,v) on conflict(n) do update
   set previous=script_work.latest,latest=excluded.latest,updated=now();
   if jsonb_typeof(ev)='object' and length(ev::text)<4000 then
    insert into lesson_private.script_events(n,e) values(pos,ev);
    delete from lesson_private.script_events where id<(select max(id)-2000 from lesson_private.script_events);
   end if;
   return '{"saved":true}';
  end if;
  if a='approve' and (v->'plan'->>'policy'='152' or w.n is not null) and not coalesce(
    w.latest#>>'{data,stage}'='CP08' and w.latest#>>'{data,verdict}'='PASS'
    and w.latest#>'{data,body}'=v->'body' and w.latest#>>'{data,version}'=v->>'version'
    and w.latest#>>'{data,reviewer}'<>'' and w.latest#>'{data,owners}' ?& array['words','dialogs','grammar'] and not exists(
      select from jsonb_each(w.latest#>'{data,owners}') pair cross join lateral jsonb_array_elements_text(pair.value) u(model)
      where u.model=w.latest#>>'{data,reviewer}'),false)
   then raise exception 'missing independent review';end if;
 end if;
 r:=public.mm152_parent(p);
 if a='claim' and r ? 'token' then
   r:=r||jsonb_build_object('work152',case when f.correction is not null and w.latest#>>'{data,stage}'='CP08'
     then '[]'::jsonb else (select coalesce(jsonb_agg(x),'[]') from unnest(array[w.latest,w.previous]) x where x is not null) end,
    'previous_owners',w.latest#>'{data,owners}',
    'performance',(select coalesce(jsonb_agg(e order by id),'[]') from
     (select id,e from lesson_private.script_events order by id desc limit 80) q));
 elsif a='status' then r:=r||jsonb_build_object('production',lesson_private.production_status());
 elsif a='verify' then delete from lesson_private.script_work where n=(p->>'number')::int
 and n<=(select jsonb_array_length(history) from lesson_private.factory where id);
 end if;
 return r;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;

-- Reserve replenishment never opts a channel into publishing.
update lesson_private.publisher set buffer=true where id;
create or replace function lesson_private.can_buffer() returns boolean language sql stable security definer set search_path='' as $$
 select buffer and mode='scheduled' and not paused and failure is null and checked>now()-interval '26 hours'
 and (select count(*) from lesson_private.outbox where state not in ('published','removed','archived','private_done'))<3
 and (select coalesce(sum(units),0) from lesson_private.requests where provider='aura' and reserved_at>=date_trunc('day',now(),'UTC'))<=
  3400-coalesce((select (history->-1->'record'->>'english_characters')::int from lesson_private.factory where id),3400)
 from lesson_private.publisher where id
$$;

-- Poll only a deferred worker, interrupted run or a genuine replenishment.
create or replace function lesson_private.retry_script() returns void language plpgsql security definer set search_path='' as $$
declare f lesson_private.factory; t lesson_private.telegram; resources jsonb; slots int; router int; issued bigint;
 audio boolean; refill boolean; current_n int; runs int;
begin
 select * into strict f from lesson_private.factory where id for update;
 select * into strict t from lesson_private.telegram where id;
 current_n:=jsonb_array_length(f.history)+1;
 if t.paused or f.expiry>now() or f.changed>now()-interval '5 minutes'
 or exists(select from lesson_private.tg_runs where at>now()-interval '10 minutes') then return;end if;
 select count(*) into runs from lesson_private.tg_runs where at>now()-interval '24 hours';
 if runs>=10 then return;end if;
 if (select count(*) from lesson_private.outbox where state not in ('published','removed','archived','private_done'))>=5 then return;end if;
 refill:=f.stage='verified' and lesson_private.can_buffer();
 audio:=f.draft is not null and (f.stage like 'failed/aura/%' or f.stage like 'failed/yunxi/%');
 if not coalesce(refill or audio or f.stage='failed/script/wait_capacity/review capacity'
  or (f.stage like 'failed/timing/%' and f.correction is not null and f.draft is null)
  or (f.owner is not null and f.expiry<=now()) or f.stage='script/resume_queued',false) then return;end if;
 resources:=lesson_private.resources();
 if audio then
   if not (resources#>>'{aura,ready}')::boolean or (select coalesce(sum(units),0) from lesson_private.requests
    where provider='aura' and reserved_at>=date_trunc('day',now(),'UTC'))>=3400 then return;end if;
 elsif f.draft is null and f.pending is null then
   select count(*),coalesce(max((value->>'cap')::int-(value->>'used')::int) filter(where key='openrouter'),0)
    into slots,router from jsonb_each(resources) where key in ('openrouter','groq','zai') and (value->>'ready')::boolean;
   if router<2 and slots<2 and not (slots=1 and exists(select from lesson_private.script_work
      where n=current_n and latest#>>'{data,next}'='review')) then return;end if;
 end if;
 issued:=lesson_private.daily();
 if issued is not null then update lesson_private.factory set stage='script/resume_queued',changed=now() where id;end if;
end $$;
-- Coalesce routine capacity notifications without hiding the status or last-window alarm.
create function lesson_private.quiet_retry() returns trigger language plpgsql set search_path='' as $$
begin
 if new.kind='failed/script/wait_capacity/review capacity' and exists(select from lesson_private.tg_events
   where kind=new.kind and n=new.n and created>now()-interval '4 hours') then return null;end if;
 return new;
end $$;
revoke all on function lesson_private.quiet_retry() from public,anon,authenticated;
create trigger reduce_retry_noise before insert on lesson_private.tg_events for each row execute function lesson_private.quiet_retry();
