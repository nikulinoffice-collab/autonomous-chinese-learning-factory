do $$
declare id text;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 delete from lesson_private.requests; delete from lesson_private.script_events;
 update lesson_private.limits set enabled=true,cooldown='-infinity';
 assert lesson_private.admission16()->>'room'='7500' and lesson_private.admission16()->>'policy'='161';
 -- Only Groq gets more, and never more than 7500.
 assert public.lesson_quota('openrouter',4001,null,null,null)='quota';
 assert public.lesson_quota('zai',7500,null,null,null)='quota';
 assert public.lesson_quota('groq',7501,null,null,null)='quota';
 assert public.lesson_quota('groq',0,null,null,null)='quota';
 id:=public.lesson_quota('groq',7500,null,null,null);
 assert id ~ '^[0-9a-f-]{36}$', id;
 assert (select units from lesson_private.requests where provider='groq')=7500;
 -- The limit of a minute stays: 500 units are left, not one more.
 assert public.lesson_quota('groq',501,null,null,null)='quota';
 assert public.lesson_quota('groq',500,null,null,null) ~ '^[0-9a-f-]{36}$';
 assert public.lesson_quota('groq',1,null,null,null)='quota';
 assert public.lesson_quota('groq',null,id::uuid,200,0)='ok';
 assert public.lesson_quota('openrouter',4000,null,null,null) ~ '^[0-9a-f-]{36}$';
 begin
  insert into lesson_private.requests(provider,units) values('openrouter',4001);
  assert false, 'the table lets a long request of another provider in';
 exception when check_violation then null; end;
 assert not has_function_privilege('anon','public.lesson_quota(text,integer,uuid,integer,integer)','execute')
  and has_function_privilege('service_role','public.lesson_quota(text,integer,uuid,integer,integer)','execute');
end $$;
