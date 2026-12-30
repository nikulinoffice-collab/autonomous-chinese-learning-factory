-- As on 30 December: lesson 1 scheduled on YouTube, lesson 2 queued, lesson 3 half finished.
set local session_replication_role=replica;
delete from lesson_private.outbox;
insert into storage.objects(bucket_id,name,version,created_at) select 'mandarin-private','step19/0'||n||'.zip','old',now()
 from generate_series(1,2) n where not exists(select from storage.objects where name='step19/0'||n||'.zip');
insert into lesson_private.outbox(n,sha,entry,state,video,slot,backup) values
 (1,'n1','{"edition":"step19","sha":"n1"}','scheduled','v','2026-12-29','{}'),(2,'n2','{"edition":"step19","sha":"n2"}','queued',null,null,'{}');
insert into lesson_private.parts values('pcm-'||repeat('c',64),'old');
insert into lesson_private.script_work(n,latest) values(3,'{"data":{"stage":"CP08"}}') on conflict(n) do nothing;
insert into lesson_private.tg_events(kind,n,uniq,sent) values('recovered',1,'recovered-1',now()) on conflict do nothing;
update lesson_private.factory set owner=null,expiry=null,pending=null,previews='{}',draft='{"body":{}}',stage='failed/aura/quota',
 history='[{"edition":"step19","sha":"n1","version":"e","day":"2026-12-27"},{"edition":"step19","sha":"n2","version":"f","day":"2026-12-28"}]';
update lesson_private.publisher set paused=true,lease=null,mode='scheduled',retention_enabled=false;
update lesson_private.telegram set paused=true;
set local session_replication_role=origin;
create temp table state20 on commit drop as select
 (select jsonb_agg(to_jsonb(o) order by n) from lesson_private.outbox o) q,(select to_jsonb(f)-'changed' from lesson_private.factory f) f,
 (select jsonb_agg(to_jsonb(w)) from lesson_private.script_work w) w,(select jsonb_agg(to_jsonb(p)) from lesson_private.parts p) p,
 (select md5(string_agg(oid::regprocedure::text||prosrc,'' order by oid)) from pg_proc
   where pronamespace in ('public'::regnamespace,'lesson_private'::regnamespace)) fn;
