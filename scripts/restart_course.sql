-- One-time owner-authorized restart. The course begins again from lesson 1 in step19/.
-- Archives of the earlier edition stay in step18/ and everything reset here is kept in
-- lesson_private.edition18. Pauses are not changed. Nothing is uploaded or published.
-- lesson-store and telegram-bot must know step19 before production resumes. Until then
-- lesson-store answers 503, so the worker cannot start a lesson.
do $restart$
declare f lesson_private.factory; pub lesson_private.publisher; src text; r record; before text; kept int;
begin
 select * into strict f from lesson_private.factory where id for update;
 select * into strict pub from lesson_private.publisher where id for update;
 lock table lesson_private.outbox in share row exclusive mode;
 if not (select paused from lesson_private.telegram where id) or not pub.paused or pub.retention_enabled
 or f.owner is not null or pub.lease is not null or f.pending is not null or cardinality(f.previews)>0
 or jsonb_array_length(f.history)<>2 or public.mm18_edition()<>'step18'
 or exists(select from storage.objects where bucket_id='mandarin-private' and name like 'step19/%')
 or (select count(*) from lesson_private.outbox)<>2
 or exists(select from lesson_private.outbox where state not in ('queued','processing') or slot is not null
   or published is not null or restore<>'idle' or backup is null
   or sha is distinct from f.history->(n-1)->>'sha')
 then raise exception 'restart preconditions';end if;
 create table lesson_private.edition18(
  id boolean primary key default true check(id),saved_at timestamptz not null default now(),
  factory jsonb not null,publisher jsonb not null,releases jsonb not null,work jsonb not null,
  parts jsonb not null,last_event bigint not null);
 alter table lesson_private.edition18 enable row level security;
 revoke all on lesson_private.edition18 from public,anon,authenticated,service_role;
 insert into lesson_private.edition18(factory,publisher,releases,work,parts,last_event) values(to_jsonb(f),to_jsonb(pub),
  (select jsonb_agg(to_jsonb(o) order by n) from lesson_private.outbox o),
  (select coalesce(jsonb_agg(to_jsonb(w)),'[]') from lesson_private.script_work w),
  (select coalesce(jsonb_agg(to_jsonb(p)),'[]') from lesson_private.parts p),
  (select coalesce(max(id),0) from lesson_private.script_events));
 for r in select * from (values
 ('lesson_private.mm12(jsonb)','2f49751e44615b2110de1c7c00f6eeb5'),
 ('public.mm12_checked(jsonb)','98564dce2321d5b663ccba663c8e088d'),
 ('lesson_private.track()','39f6722587127f04ab797b5662197fcd'),
 ('public.mm_console(jsonb)','08d21aff973bd2859bde8d13e57b641a'),
 ('public.mm14_retire()','55d088d957ce2615c17acfac469d5126'),
 ('public.mm18_edition()','5a204e3bc0b57a8d19993854aaea9661'),
 ('lesson_private.release18_guard()','7a89f196c481cc9053014f96f2f4d7ec')) v(sig,h) loop
  if (select md5(prosrc) from pg_proc where oid=r.sig::regprocedure) is distinct from r.h then raise exception 'unexpected %',r.sig;end if;
  src:=pg_get_functiondef(r.sig::regprocedure);
  before:=src;
  if r.sig='public.mm_console(jsonb)' then src:=replace(src,'lesson_private.pilot18','lesson_private.edition18');
  elsif r.sig='public.mm18_edition()' then
   src:=replace(src,'select case when exists','select case when exists(select from lesson_private.edition18) then ''step19'' when exists');
  else src:=replace(src,'step18','step19');end if;
  -- An old delivery notice about the same number must not count as delivery of a new lesson.
  if r.sig='public.mm14_retire()' then
   src:=replace(src,'kind=''video'' and n=o.n and','kind=''video'' and n=o.n and uniq=''release-step19-''||o.n and');
   if position('uniq=' in src)=0 then raise exception 'delivery check';end if;
  end if;
  -- Lessons of the closed editions must never return to the queue.
  if r.sig='lesson_private.release18_guard()' then
   src:=replace(src,'h->>''sha''=new.sha)','h->>''sha''=new.sha)'||chr(10)
    ||'    or exists(select from lesson_private.edition18 p cross join lateral jsonb_array_elements(p.factory->''history'') h where h->>''sha''=new.sha)');
   if position('edition18 p' in src)=0 then raise exception 'guard';end if;
  end if;
  if src=before or position('step19' in src)=0 and r.sig<>'public.mm_console(jsonb)' then raise exception 'unchanged %',r.sig;end if;
  execute src;
 end loop;
 update lesson_private.tg_events set uniq='step18-'||uniq where uniq ~ '^recovered-[0-9]+$';
 delete from lesson_private.outbox;
 delete from lesson_private.script_work;
 delete from lesson_private.parts;
 update lesson_private.factory set history='[]',metrics='[]',draft=null,correction=null,timing18=null,
  stage='script/resume_queued',changed=now(),stats17='{}',failures17=0,retry17=null,pulse17=null where id;
 select jsonb_array_length(releases) into kept from lesson_private.edition18;
 if kept<>2 or public.mm18_edition()<>'step19' then raise exception 'snapshot';end if;
end $restart$;
