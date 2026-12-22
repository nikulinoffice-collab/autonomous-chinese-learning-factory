-- Two unpublished lessons and a half finished third one, as on 22 December.
set local session_replication_role=replica;
delete from lesson_private.outbox;
insert into storage.objects(bucket_id,name,version,created_at) values('mandarin-private','step18/02.zip','d',now());
insert into lesson_private.outbox(n,sha,entry,state,video,backup) values(1,'s1','{}','processing','v','{}'),(2,'s2','{}','queued',null,'{}');
insert into lesson_private.parts values('pcm-'||repeat('a',64),'old');
insert into lesson_private.script_work(n,latest) values(3,'{"data":{"stage":"CP08"}}') on conflict(n) do nothing;
insert into lesson_private.tg_events(kind,n,uniq,sent) values('recovered',1,'recovered-1',now()) on conflict do nothing;
update lesson_private.factory set owner=null,expiry=null,pending=null,previews='{}',draft='{"body":{}}',stage='failed/aura/quota',
 history='[{"edition":"step18","sha":"s1","version":"c","day":"2026-12-22"},{"edition":"step18","sha":"s2","version":"d","day":"2026-12-22"}]';
update lesson_private.publisher set paused=true,lease=null,mode='scheduled',retention_enabled=false;
update lesson_private.telegram set paused=true;
set local session_replication_role=origin;
