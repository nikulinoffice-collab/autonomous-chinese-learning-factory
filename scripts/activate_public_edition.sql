-- One-time owner-authorized cutover. Requires both storage clients and Render deployed first.
do $activate$
declare f lesson_private.factory; pub lesson_private.publisher; src text; r record; saved jsonb;
begin
 select * into strict f from lesson_private.factory where id for update;
 select * into strict pub from lesson_private.publisher where id for update;
 lock table lesson_private.outbox in share row exclusive mode;
 if f.owner is not null or f.draft is not null or f.pending is not null or f.correction is not null
 or f.stage<>'verified' or cardinality(f.previews)>0 or jsonb_array_length(f.history)<>2
 or exists(select from lesson_private.parts) or exists(select from lesson_private.script_work)
 or pub.lease is not null or pub.mode<>'off' or not pub.paused or pub.retention_enabled or pub.failure is not null
 or not coalesce(pub.checked>now()-interval '24 hours' and pub.report @> '{"upload":true,"edit":true}',false)
 or exists(select from lesson_private.telegram where paused)
 or exists(select from lesson_private.tg_events where sent is null and attempts<8)
 or public.mm18_edition()<>'pilot' then raise exception 'cutover preconditions'; end if;
 if exists(select from storage.objects where bucket_id='mandarin-private' and name like 'step18/%')
 or (select count(*) from storage.objects o join jsonb_array_elements(f.history) with ordinality h(entry,i)
 on o.name=lpad(i::text,2,'0')||'.zip' and o.version=h.entry->>'version' where bucket_id='mandarin-private')<>2
 or (select count(*) from lesson_private.outbox)<>1 or not exists(select from lesson_private.outbox where n=2
 and sha=f.history->1->>'sha' and state='archived' and backup is not null and video is null and slot is null
 and restore not in ('running','requested')) then raise exception 'pilot mismatch'; end if;
 for r in select * from (values
 ('lesson_private.mm12(jsonb)','83fabffdb5076253a16b85da367d56cc'),
 ('public.mm12_checked(jsonb)','a423e96162207a1fcde0c05a5736a352'),
 ('lesson_private.track()','aaf77e422cbf92ab4778e3a8a7c570ab'),
 ('public.mm_console(jsonb)','75d5590796c4a0894fb2e07daf8931cb')) v(sig,h) loop
 if (select md5(prosrc) from pg_proc where oid=r.sig::regprocedure) is distinct from r.h then raise exception 'unexpected %',r.sig;end if;
 src:=pg_get_functiondef(r.sig::regprocedure);
 if r.sig='lesson_private.track()' then
   src:=replace(src,'''release-''','''release-step18-''');
 elsif r.sig='public.mm_console(jsonb)' then
   src:=replace(src,'from lesson_private.script_events where','from lesson_private.script_events where id>(select last_event from lesson_private.pilot18) and');
 else
   src:=replace(src,'name=lpad(','name=''step18/''||lpad(');
   if r.sig='lesson_private.mm12(jsonb)' then
     src:=replace(src,'''day'',d,''sha''','''edition'',''step18'',''day'',d,''sha''');
     if position('''edition'',''step18''' in src)=0 then raise exception 'edition tag';end if;
   end if;
 end if;
 execute src;
 end loop;
 -- Transfer the entire archived queue record, including the approved script, atomically.
 with pilot as (delete from lesson_private.outbox where n=2 and state='archived' returning *)
 insert into lesson_private.pilot18(id,factory,publisher,releases,last_event)
 select true,to_jsonb(f),to_jsonb(pub),jsonb_agg(to_jsonb(pilot)),coalesce((select max(id) from lesson_private.script_events),0) from pilot
 returning releases into saved;
 if saved#>>'{0,sha}' is distinct from f.history->1->>'sha' or public.mm18_edition()<>'step18' then raise exception 'snapshot mismatch'; end if;
 update lesson_private.factory set history='[]',metrics='[]',stage='script/resume_queued',changed=now(),
    stats17='{}',failures17=0,retry17=null,pulse17=null where id;
 update lesson_private.publisher set mode='scheduled',paused=false,buffer=true where id;
end $activate$;
