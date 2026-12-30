-- Second owner-authorized restart, 30 December 2026. The course begins again from lesson 1 in step20/:
-- lessons 1 and 2 and the draft of lesson 3 were made from the texts before the lighter first week.
-- Archives stay in step19/, everything reset here is kept in lesson_private.edition19.
-- Pauses are not changed. Nothing is uploaded, published or removed from YouTube.
-- Deploy lesson-store and telegram-bot that know step20 first: they keep working with step19.
do $restart$
declare f lesson_private.factory; pub lesson_private.publisher; src text; r record; before text;
begin
 select * into strict f from lesson_private.factory where id for update;
 select * into strict pub from lesson_private.publisher where id for update;
 lock table lesson_private.outbox in share row exclusive mode;
 if not (select paused from lesson_private.telegram where id) or not pub.paused or pub.retention_enabled
 or f.owner is not null or pub.lease is not null or f.pending is not null or cardinality(f.previews)>0
 or jsonb_array_length(f.history)<>2 or public.mm18_edition()<>'step19'
 or exists(select from storage.objects where bucket_id='mandarin-private' and name like 'step20/%')
 or (select count(*) from lesson_private.outbox)<>2
 or exists(select from lesson_private.outbox where state not in ('queued','scheduled')
   or published is not null or restore<>'idle' or backup is null
   or sha is distinct from f.history->(n-1)->>'sha')
 then raise exception 'restart preconditions';end if;
 create table lesson_private.edition19(
  id boolean primary key default true check(id),saved_at timestamptz not null default now(),
  factory jsonb not null,publisher jsonb not null,releases jsonb not null,work jsonb not null,
  parts jsonb not null,last_event bigint not null);
 alter table lesson_private.edition19 enable row level security;
 revoke all on lesson_private.edition19 from public,anon,authenticated,service_role;
 insert into lesson_private.edition19(factory,publisher,releases,work,parts,last_event) values(to_jsonb(f),to_jsonb(pub),
  (select jsonb_agg(to_jsonb(o) order by n) from lesson_private.outbox o),
  (select coalesce(jsonb_agg(to_jsonb(w)),'[]') from lesson_private.script_work w),
  (select coalesce(jsonb_agg(to_jsonb(p)),'[]') from lesson_private.parts p),
  (select coalesce(max(id),0) from lesson_private.script_events));
 for r in select * from (values
 ('lesson_private.mm12(jsonb)','b0a7b6b553eae8a7b1147edf6ec2873e'),
 ('public.mm12_checked(jsonb)','2ac97bb0f11dee9a723488ff4d2e1809'),
 ('lesson_private.track()','bc57c3c7e812385edf903c991634b84b'),
 ('public.mm_console(jsonb)','489d21d314e05882472f6c438606e9d0'),
 ('public.mm14_retire()','91c0c66cc6e5d73bd34e97e6d9799e28'),
 ('public.mm18_edition()','cc40d30c20b7e653f931c25318954e30'),
 ('lesson_private.release18_guard()','21b5e77d475db7c34ce38757ef4ca49d')) v(sig,h) loop
  if (select md5(prosrc) from pg_proc where oid=r.sig::regprocedure) is distinct from r.h then raise exception 'unexpected %',r.sig;end if;
  src:=pg_get_functiondef(r.sig::regprocedure);
  before:=src;
  if r.sig='public.mm_console(jsonb)' then src:=replace(src,'lesson_private.edition18','lesson_private.edition19');
  elsif r.sig='public.mm18_edition()' then
   src:=replace(src,'select case when exists','select case when exists(select from lesson_private.edition19) then ''step20'' when exists');
  else src:=replace(src,'step19','step20');end if;
  -- Lessons of the closed editions must never return to the queue.
  if r.sig='lesson_private.release18_guard()' then
   src:=replace(src,'    or exists(select from lesson_private.edition18 p',
    '    or exists(select from lesson_private.edition19 p cross join lateral jsonb_array_elements(p.factory->''history'') h where h->>''sha''=new.sha)'
    ||chr(10)||'    or exists(select from lesson_private.edition18 p');
   if position('edition19 p' in src)=0 then raise exception 'guard';end if;
  end if;
  if src=before or position('step20' in src)=0 and r.sig<>'public.mm_console(jsonb)' then raise exception 'unchanged %',r.sig;end if;
  execute src;
 end loop;
 update lesson_private.tg_events set uniq='step19-'||uniq where uniq ~ '^recovered-[0-9]+$';
 delete from lesson_private.outbox;
 delete from lesson_private.script_work;
 delete from lesson_private.parts;
 update lesson_private.factory set history='[]',metrics='[]',draft=null,correction=null,timing18=null,
  stage='script/resume_queued',changed=now(),stats17='{}',failures17=0,retry17=null,pulse17=null where id;
 if (select jsonb_array_length(releases) from lesson_private.edition19)<>2 or public.mm18_edition()<>'step20'
 then raise exception 'snapshot';end if;
end $restart$;
