-- Single-use isolated database only. Requires mocked Vault, Storage and net.http_post.
do $$
declare r jsonb; ticket bigint;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 insert into lesson_private.outbox(n,sha,entry) select x,x::text,'{}'::jsonb from generate_series(1,5) x;
 assert (select count(*)=5 from lesson_private.outbox where state='archived');
 update lesson_private.outbox set state='queued';
 r:=public.mm12('{"op":"claim"}');
 assert r ? 'token' and r->>'step16'='true';
 perform public.mm12(jsonb_build_object('op','release','token',r->>'token'));
 update lesson_private.publisher set mode='scheduled',paused=false,checked=now();
 assert public.mm12('{"op":"claim"}')->>'buffer_full'='true';
 update lesson_private.outbox set state='private_done';
 assert lesson_private.can_buffer();
 r:=public.mm12('{"op":"claim"}');
 assert r ? 'token';
 perform public.mm12(jsonb_build_object('op','release','token',r->>'token'));
 update lesson_private.factory set storage_budget=32000000;
 insert into storage.objects(bucket_id,name,metadata) values('mandarin-private','marker','{"size":1}');
 assert lesson_private.admission16()->>'reason'='storage';
 update lesson_private.factory set pending=repeat('a',64);
 assert lesson_private.admission16()->>'reason'='pending';
 update lesson_private.factory set storage_budget=900000000,pending=null,
 changed=now()-interval '30 minutes',stage='failed/script/wait_capacity/review capacity';
 insert into lesson_private.tg_runs(request_id,at) select x,now()-interval '1 hour' from generate_series(11,20) x;
 perform lesson_private.retry_script();
 assert (select count(*)=11 from lesson_private.tg_runs);
 perform lesson_private.retry_script();
 assert (select count(*)=11 from lesson_private.tg_runs);
 assert public.mm12('{"op":"status"}')#>>'{production,gate,reason}'='interval';
end $$;
