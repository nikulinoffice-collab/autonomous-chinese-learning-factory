-- Undo of restart_course_20.sql, only before a new lesson 1 is made. Pauses are not changed.
do $undo$
declare e lesson_private.edition19; r record; src text;
begin
 select * into strict e from lesson_private.edition19;
 perform 1 from lesson_private.factory where id for update;
 if exists(select from lesson_private.outbox) or exists(select from storage.objects where name like 'step20/%')
 or not (select paused from lesson_private.telegram where id) or not (select paused from lesson_private.publisher where id)
 or (select owner is not null or pending is not null or history<>'[]' from lesson_private.factory where id)
 then raise exception 'undo preconditions';end if;
 for r in select unnest(array['lesson_private.mm12(jsonb)','public.mm12_checked(jsonb)','lesson_private.track()',
  'public.mm_console(jsonb)','public.mm14_retire()','public.mm18_edition()','lesson_private.release18_guard()']) sig loop
  src:=pg_get_functiondef(r.sig::regprocedure);
  if r.sig='public.mm_console(jsonb)' then src:=replace(src,'lesson_private.edition19','lesson_private.edition18');
  elsif r.sig='public.mm18_edition()' then src:=replace(src,'exists(select from lesson_private.edition19) then ''step20'' when exists','exists');
  elsif r.sig='lesson_private.release18_guard()' then
   src:=replace(src,'    or exists(select from lesson_private.edition19 p cross join lateral jsonb_array_elements(p.factory->''history'') h where h->>''sha''=new.sha)'||chr(10),'');
   src:=replace(src,'step20','step19');
  else src:=replace(src,'step20','step19');end if;
  execute src;
 end loop;
 delete from lesson_private.script_work;
 delete from lesson_private.parts;
 -- These rows were accepted once. The guard would compare them with an empty queue.
 alter table lesson_private.outbox disable trigger user;
 insert into lesson_private.outbox select (jsonb_populate_record(null::lesson_private.outbox,x)).* from jsonb_array_elements(e.releases) x;
 alter table lesson_private.outbox enable trigger user;
 alter table lesson_private.script_work disable trigger user;
 insert into lesson_private.script_work select (jsonb_populate_record(null::lesson_private.script_work,x)).* from jsonb_array_elements(e.work) x;
 alter table lesson_private.script_work enable trigger user;
 insert into lesson_private.parts select (jsonb_populate_record(null::lesson_private.parts,x)).* from jsonb_array_elements(e.parts) x;
 alter table lesson_private.factory disable trigger user;
 update lesson_private.factory f set history=o.history,metrics=o.metrics,draft=o.draft,correction=o.correction,timing18=o.timing18,
  stage=o.stage,changed=now(),stats17=o.stats17,failures17=o.failures17,retry17=o.retry17,pulse17=o.pulse17
  from jsonb_populate_record(null::lesson_private.factory,e.factory) o where f.id;
 alter table lesson_private.factory enable trigger user;
 update lesson_private.tg_events set uniq=substr(uniq,8) where uniq ~ '^step19-recovered-[0-9]+$';
 drop table lesson_private.edition19;
end $undo$;
