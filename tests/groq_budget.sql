create function pg_temp.answer(status int,age int,requests int default null,tokens int default 8000) returns int language plpgsql as $$
begin
 insert into lesson_private.script_events(n,e) values(1,jsonb_strip_nulls(jsonb_build_object('provider','groq','sent',true,
  'epoch',extract(epoch from now())::bigint-age,'http_status',status,'groq_limit_requests',requests,
  'groq_limit_tokens',case when requests is not null then tokens end)));
 return lesson_private.script_cap('groq');
end $$;
do $$
declare id uuid; before jsonb;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 delete from lesson_private.script_events;
 assert lesson_private.script_cap('openrouter')=45 and lesson_private.script_cap('cloudflare')=4 and lesson_private.script_cap('zai')=7;
 assert lesson_private.script_cap('groq')=7;
 assert pg_temp.answer(200,90000,100)=7, 'a measurement older than a day';
 assert pg_temp.answer(200,7300,1000)=60, 'never above 60';
 assert pg_temp.answer(200,7200,100)=60;
 assert pg_temp.answer(400,7100,100)=60, 'a malformed answer keeps the ceiling';
 assert pg_temp.answer(500,7000)=60, 'an outage has no headers';
 assert pg_temp.answer(429,60,100)=60, 'one busy model does not stop the others';
 assert pg_temp.answer(429,59)=60, 'a rate limit without headers';
 assert pg_temp.answer(200,30,20)=12, 'a smaller account';
 assert pg_temp.answer(200,29,100,6000)=7, 'an account with fewer tokens';
 assert pg_temp.answer(200,28,100)=60;
 assert pg_temp.answer(403,27)=60, 'the ledger waits after a refusal, the ceiling stays';
 delete from lesson_private.script_events;
 perform pg_temp.answer(200,10,100);

 -- The ledger itself stops at the ceiling and keeps the limit per minute.
 update lesson_private.limits set enabled=true,cooldown='-infinity' where provider='groq';
 delete from lesson_private.requests where provider='groq';
 insert into lesson_private.requests(provider,units,reserved_at) select 'groq',900,now()-interval '1 hour' from generate_series(1,59);
 assert public.lesson_quota('groq',900,null,null,null) not in ('quota','disabled');
 assert public.lesson_quota('groq',900,null,null,null)='quota';
 assert (lesson_private.resources()#>>'{groq,cap}')::int=60 and not (lesson_private.resources()#>>'{groq,ready}')::boolean;
 delete from lesson_private.requests where provider='groq';
 assert public.lesson_quota('groq',4000,null,null,null)<>'quota' and public.lesson_quota('groq',4000,null,null,null)<>'quota';
 assert public.lesson_quota('groq',1,null,null,null)='quota';
end $$;
select 'groq_budget' as success;
