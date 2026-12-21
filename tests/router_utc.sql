-- Only in a synthetic database. Roll back the entire harness.
do $$
declare
 t timestamptz:=timestamptz '2026-03-30 00:00:00Z'; n timestamptz:=now();
 r jsonb; ticket text;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 set local timezone='America/New_York';
 update lesson_private.limits set enabled=provider in ('openrouter','aura');
 insert into lesson_private.requests(provider,units,reserved_at,status)
 select 'openrouter',10,t-interval '1 second',200 from generate_series(1,45);
 assert lesson_private.router164(t-interval '1 second')->>'available'='0';
 assert (lesson_private.router164(t-interval '1 second')->>'reset_at')::timestamptz=t;
 assert lesson_private.router164(t)->>'available'='45';
 insert into lesson_private.requests(provider,units,reserved_at,status)
 select 'openrouter',10,t,200 from generate_series(1,7);
 insert into lesson_private.requests(provider,units,reserved_at,status)
 select 'openrouter',10,t,429 from generate_series(1,11);
 assert lesson_private.router164(t)->>'available'='38';
 insert into lesson_private.requests(provider,units,reserved_at) values ('openrouter',10,t);
 assert lesson_private.router164(t)->>'available'='37';
 insert into lesson_private.router_sample164(observed,spent,total) values (t+interval '2 seconds',44,50);
 assert lesson_private.router164(t+interval '3 seconds')->>'available'='1';
 assert lesson_private.router164(t+interval '24 hours')->>'available'='45';
 insert into lesson_private.script_work(n,latest) values(1,jsonb_build_object('data',jsonb_build_object('preflight',jsonb_build_object('openrouter',
 jsonb_build_object('sample_ms',floor(extract(epoch from n)*1000)::bigint,'status',200,'limit',50,'used',44,'remaining',6)))));
 assert lesson_private.resources()#>>'{openrouter,available}'='1';
 assert lesson_private.forecast161(1)->>'remaining'='1';
 ticket:=public.lesson_quota('openrouter',100,null,null,0);
 assert length(ticket)=36;
 assert public.lesson_quota('openrouter',100,null,null,0)='quota';
 assert public.lesson_quota('openrouter',null,ticket::uuid,429,60)='ok';
 assert lesson_private.router164(clock_timestamp())->>'available'='0';
 assert lesson_private.script_cap('aura')=7;
 assert lesson_private.script_cap('cloudflare')=4;
end $$;
select 164 as success;
