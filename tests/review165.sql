do $$
declare g jsonb;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.limits set enabled=provider in ('groq','openrouter','aura');
 assert lesson_private.script_cap('groq')=7;
 insert into lesson_private.script_events(n,e) values(1,jsonb_build_object('provider','groq','sent',true,'epoch',extract(epoch from now())::bigint,'groq_limit_requests',100,'groq_limit_tokens',8000,'groq_remaining_tokens',5000,'groq_remaining_requests',99,'http_status',200));
 assert lesson_private.script_cap('groq')=20;
 update lesson_private.limits set cooldown=now()+interval '30 minutes' where provider='openrouter';
 insert into lesson_private.script_work(n,latest) values (1,'{"data":{"next":"grammar","owners":{"grammar":["gptoss20b"]}}}');
 g:=lesson_private.admission16();
 assert g->>'later_review'='true' and g->>'minimum'='1' and g->>'reason'='ready';
 update lesson_private.script_work set latest=jsonb_set(latest,'{data,next}','"review"');
 assert lesson_private.admission16()->>'reason'='ready';
 update lesson_private.script_work set latest=jsonb_set(latest,'{data,preflight}','{"groq":{"listed":true,"reviewers":[]}}');
 assert lesson_private.admission16()->>'reason'='reserve_review';
 update lesson_private.script_work set latest=jsonb_set(latest,'{data,preflight,groq,reviewers}','["qwen/qwen3.8-27b"]');
 assert lesson_private.admission16()->>'reason'='ready';
 insert into lesson_private.tg_runs select i,now()-interval '6 minutes'*i,false from generate_series(1,8) i;
 assert lesson_private.admission16()->>'reason'='interval';
 assert lesson_private.admission16()->>'hourly_cap'='8';
 update lesson_private.script_work set latest=jsonb_set(latest,'{data,owners,words}','["qwen3827b"]');
 assert lesson_private.admission16()->>'reason'='reserve_review';
end $$;
select 165 as success;
