do $$
declare id text;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 delete from lesson_private.requests;
 assert lesson_private.script_cap('google')=40 and lesson_private.script_cap('cloudflare')=4 and lesson_private.script_cap('openrouter')=45;
 assert public.lesson_quota('google',4001,null,null,null)='quota';
 id:=public.lesson_quota('google',3900,null,null,null);
 assert id ~ '^[0-9a-f-]{36}$', id;
 assert public.lesson_quota('google',null,id::uuid,200,0)='ok';
 -- A refused key stops the voice for a day, nobody knocks again and again.
 id:=public.lesson_quota('google',100,null,null,null);
 assert public.lesson_quota('google',null,id::uuid,403,0)='ok';
 assert public.lesson_quota('google',100,null,null,null)='quota';
 update lesson_private.limits set cooldown='-infinity';
 -- The month: 3 million is the end, long before the 4 million where Google starts to charge.
 delete from lesson_private.requests;
 insert into lesson_private.requests(provider,units,reserved_at)
  select 'google',4000,now()-interval '2 days' from generate_series(1,749);
 assert public.lesson_quota('google',4000,null,null,null) ~ '^[0-9a-f-]{36}$';
 begin
  perform public.lesson_quota('google',1,null,null,null);
  assert false, 'the month has no limit';
 exception when raise_exception then assert sqlerrm='monthly voice budget', sqlerrm; end;
 assert public.lesson_quota('openrouter',4000,null,null,null) ~ '^[0-9a-f-]{36}$', 'other providers have their own limits';
 update lesson_private.requests set reserved_at=now()-interval '31 days' where provider='google';
 assert public.lesson_quota('google',3900,null,null,null) ~ '^[0-9a-f-]{36}$', 'a new month is free again';
end $$;
