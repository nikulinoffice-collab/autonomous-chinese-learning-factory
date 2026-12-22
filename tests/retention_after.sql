-- Runs after edition_after.sql, inside the same rolled back transaction.
set local session_replication_role=replica;
delete from lesson_private.outbox;
delete from storage.objects where name like 'step18/%';
insert into storage.objects(bucket_id,name,version,created_at)
 select 'mandarin-private','step18/0'||i||'.zip','v'||i,now()-interval '9 days' from generate_series(1,4) i;
update lesson_private.factory set owner=null,expiry=null,pending=null,draft=null,previews='{}',stage='verified',
 history=(select jsonb_agg(jsonb_build_object('edition','step18','sha','s'||i,'version','v'||i,'day','2026-12-0'||i) order by i) from generate_series(1,4) i);
insert into lesson_private.outbox(n,sha,entry,state,video,published,checked_public,backup)
 select i,'s'||i,h,'published','video-'||i,now()-interval '8 days',now(),
 '{"draft":{},"selected":[],"script.json":"","teaching.json":"","lesson.srt":"","standard":"","checksum":""}'::jsonb
 from lesson_private.factory f cross join jsonb_array_elements(f.history) with ordinality x(h,i);
delete from lesson_private.tg_events;
insert into lesson_private.tg_events(kind,n,sent) select 'video',i,now() from generate_series(1,4) i;
set local session_replication_role=origin;
do $$
declare r jsonb; path text; ch text:='UC'||repeat('a',22); seen int[]:='{}';
begin
 if public.mm14_retire() is not null then raise exception 'disabled retention selected a file';end if;
 update lesson_private.publisher set retention_enabled=true,mode='scheduled',paused=false,failure=null,lease=null,expiry=null,retry=null;

 -- Neither an incomplete backup nor an unexpected version may be deleted.
 update lesson_private.outbox set backup=backup-'draft' where n=2;
 update storage.objects set version='changed' where name='step18/03.zip';
 path:=public.mm14_retire();
 if path is not null then raise exception 'unsafe file %',path;end if;
 update storage.objects set version='v3' where name='step18/03.zip';
 path:=public.mm14_retire();
 if path is distinct from 'step18/03.zip' then raise exception 'path %',path;end if;
 if not exists(select from storage.objects where name='02.zip') then raise exception 'pilot original';end if;

 -- Production waits for the deletion, then accepts exactly the recorded absence.
 r:=public.mm12('{"op":"claim","protocol":17}');
 if r->>'busy' is distinct from 'true' or r ? 'hold' then raise exception 'no wait %',r;end if;
 delete from storage.objects where name='step18/03.zip';
 r:=public.mm12('{"op":"claim","protocol":17}');
 if r->>'token' is null or r->'retired'<>'[3]'::jsonb then raise exception 'reconcile %',r;end if;
 perform public.mm12(jsonb_build_object('op','release','token',r->>'token'));
 update lesson_private.outbox set backup=backup||'{"draft":{}}' where n=2;

 -- No audit succeeds here. Every release must still get its turn, then none repeats the same day.
 update lesson_private.outbox set checked_public=null;
 perform vault.create_secret('refresh-token-placeholder','mandarin_youtube_refresh',ch);
 for i in 1..5 loop
  update lesson_private.publisher set lease=null,expiry=null,retry=null,channel=null;
  r:=public.mm12(jsonb_build_object('op','yt_claim','channel',ch));
  seen:=seen||(r#>>'{audit,n}')::int;
 end loop;
 if seen<>array[1,2,3,4,null]::int[] then raise exception 'audit order %',seen;end if;
end $$;
