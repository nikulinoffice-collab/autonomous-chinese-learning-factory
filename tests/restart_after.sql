do $$
declare r jsonb; v uuid; data jsonb; sha text:=repeat('b',64);
begin
 if public.mm18_edition()<>'step19' or exists(select from lesson_private.outbox) or exists(select from lesson_private.parts)
 or exists(select from lesson_private.script_work) then raise exception 'not reset';end if;
 if not exists(select from lesson_private.edition18 where jsonb_array_length(factory->'history')=2 and factory->'draft' is not null
  and jsonb_array_length(releases)=2 and jsonb_array_length(work)=1 and jsonb_array_length(parts)=1) then raise exception 'not saved';end if;
 if (select count(*) from storage.objects where name like 'step18/%')<>2 then raise exception 'old archives';end if;
 if not (select paused from lesson_private.telegram) or not (select paused from lesson_private.publisher) then raise exception 'pause lost';end if;
 if has_table_privilege('anon','lesson_private.edition18','select') or has_table_privilege('service_role','lesson_private.edition18','select')
 then raise exception 'snapshot is readable';end if;
 if lesson_private.daily() is not null then raise exception 'started while paused';end if;

 -- Lesson 1 of the new course is stored and queued on its own path.
 update lesson_private.telegram set paused=false;
 r:=public.mm12('{"op":"claim","protocol":17}');
 v:=(r->>'token')::uuid;
 if v is null or r->'history'<>'[]'::jsonb or r->'draft'<>'null'::jsonb or r->'keys'<>'[]'::jsonb then raise exception 'claim %',r;end if;
 update lesson_private.factory set draft='{"trace":["reviewed by stub"]}',pending=sha where id;
 insert into storage.objects(bucket_id,name,version,created_at) values('mandarin-private','step19/01.zip','e',now());
 data:=jsonb_build_object('op','verify','token',v,'number',1,'sha',sha,'record','{"models":[]}'::jsonb,
 'backup',jsonb_build_object('checksum','stub','lesson.srt','','review.json','','script.json','','standard','','teaching.json',
 '{"lesson":1,"seconds":600,"course":{"step":0,"reviewed":true},"echo_pairs":16,"introduced":[1,2,3,4,5,6]}'));
 r:=public.mm12(data);
 if not exists(select from lesson_private.outbox where n=1 and state='queued' and entry->>'version'='e' and entry->>'edition'='step19')
  or not exists(select from lesson_private.tg_events where uniq='release-step19-1') then raise exception 'bad queue';end if;

 -- A lesson of the closed edition cannot come back.
 begin
  insert into lesson_private.outbox(n,sha,entry,backup) values(2,'s2','{"edition":"step19","sha":"s2"}',jsonb_build_object('draft','{"trace":["reviewed by stub"]}'::jsonb,
   'checksum','','lesson.srt','','review.json','','script.json','','standard','','teaching.json',
   '{"lesson":2,"seconds":600,"course":{"step":1,"reviewed":true},"echo_pairs":16,"introduced":[1,2,3,4,5,6]}'));
  raise exception 'old lesson accepted';
 exception when others then
  if sqlerrm<>'unverified edition or missing predecessor' then raise;end if;
 end;
end $$;
