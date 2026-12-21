do $$
declare r jsonb; v uuid; data jsonb; sha text:=repeat('a',64);
begin
 if public.mm18_edition()<>'step18' or not exists(select from lesson_private.pilot18 where releases#>>'{0,sha}'='two' and jsonb_array_length(factory->'history')=2)
 or exists(select from lesson_private.outbox) then raise exception 'bad edition';end if;
 r:=public.mm12('{"op":"claim","protocol":17}');
 v:=(r->>'token')::uuid;
 if v is null or r->'history'<>'[]'::jsonb then raise exception 'bad claim';end if;
 update lesson_private.factory set draft='{"trace":["reviewed by stub"]}',pending=sha where id;
 insert into storage.objects(id,bucket_id,name,version,created_at) values(gen_random_uuid(),'mandarin-private','step18/01.zip','c',now());
 data:=jsonb_build_object('op','verify','token',v,'number',1,'sha',sha,'record','{"models":[]}'::jsonb,
 'backup',jsonb_build_object('checksum','stub','lesson.srt','','review.json','','script.json','','standard','','teaching.json','{}'));
 begin
  perform public.mm12(data);
  raise exception 'unexpected acceptance';
 exception when others then
  if sqlerrm<>'unverified edition or missing predecessor' then raise;end if;
 end;
 r:=public.mm12(jsonb_set(data,'{backup,teaching.json}',to_jsonb('{"lesson":1,"seconds":600,"course":{"step":0,"reviewed":true},"echo_pairs":16,"introduced":[1,2,3,4,5,6]}'::text)));
 if not exists(select from lesson_private.outbox where n=1 and state='queued' and entry->>'version'='c' and entry->>'edition'='step18') then raise exception 'bad queue';end if;
 perform public.mm12(jsonb_build_object('op','release','token',v));
 r:=public.mm12('{"op":"claim","protocol":17}');
 if r->>'token' is null or jsonb_array_length(r->'history')<>1 then raise exception 'second claim';end if;
end $$;
select 181 as success;
