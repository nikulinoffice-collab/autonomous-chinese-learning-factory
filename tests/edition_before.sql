-- Only for disposable PostgreSQL with stub Storage. Always run inside rollback.
do $$ begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test only';end if;
 update lesson_private.telegram set paused=false;
 update lesson_private.publisher set mode='off',paused=true,checked=now(),report='{"upload":true,"edit":true}';
 update lesson_private.factory set history='[{"sha":"one","version":"a"},{"sha":"two","version":"b"}]',stage='verified';
 update lesson_private.tg_events set sent=now();
 insert into storage.objects(id,bucket_id,name,version,created_at) values
 (gen_random_uuid(),'mandarin-private','01.zip','a',now()),(gen_random_uuid(),'mandarin-private','02.zip','b',now());
 insert into lesson_private.outbox(n,sha,entry,backup,state) values(2,'two','{}','{}','archived');
end $$;
