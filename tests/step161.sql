-- Mock database only, BEGIN/ROLLBACK in the runner.
do $$
declare g jsonb; r jsonb;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.limits set enabled=provider in ('openrouter','zai');
 insert into lesson_private.requests(provider,units,reserved_at) select 'openrouter',1000,now()-interval '23 hours' from generate_series(1,38);
 insert into lesson_private.requests(provider,units,reserved_at) select 'zai',1000,now()-interval '16 hours' from generate_series(1,7);
 insert into lesson_private.script_work(n,latest) values(1,'{"data":{"next":"dialog2","done":["dialog1"]}}');
 update lesson_private.factory set changed=now()-interval '1 hour',stage='failed/script/wait_capacity/review capacity';
 g:=lesson_private.admission16();
 assert g->>'reason'='ready' and g->>'remaining'='2' and g->>'minimum'='2';
 assert (g->>'full_at')::timestamptz=now()+interval '1 hour';
 r:=public.mm12('{"op":"claim"}');
 assert r#>>'{gate,policy}'='161';
 perform public.mm12(jsonb_build_object('op','release','token',r->>'token'));
 insert into lesson_private.requests(provider,units,reserved_at) values('openrouter',1000,now()-interval '1 hour');
 g:=lesson_private.admission16();
 assert g->>'reason'='reserve_review' and (g->>'resume')::timestamptz=now()+interval '1 hour';
 assert (g->>'tick')::timestamptz>=(g->>'resume')::timestamptz;
 update lesson_private.limits set cooldown=now()+interval '2 hours' where provider='openrouter';
 assert (lesson_private.forecast161(3)->>'full_at')::timestamptz=now()+interval '2 hours';
 update lesson_private.limits set enabled=false;
 assert lesson_private.admission16()->>'resume' is null;
end $$;
