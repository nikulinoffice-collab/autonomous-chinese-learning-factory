-- Isolated blank DB only.
do $$
declare g jsonb;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 assert lesson_private.script_cap('cloudflare')=4 and lesson_private.script_cap('aura')=7;
 assert lesson_private.script_cap('openrouter')=40 and lesson_private.script_cap('zai')=7;
 update lesson_private.limits set enabled=provider in ('cloudflare','openrouter','aura');
 insert into lesson_private.requests(provider,units,reserved_at,status) select 'openrouter',1000,now()-interval '3 hours',429 from generate_series(1,39);
 g:=lesson_private.admission16();
 assert g->>'remaining'='5' and g->>'reason'='ready';
 insert into lesson_private.requests(provider,units,reserved_at,status) select 'cloudflare',1000,now()-interval '1 hour',x from unnest(array[200,429,400,null]) x;
 assert lesson_private.admission16()->>'remaining'='1';
 assert (select rejected=2 and reservations=4 and uncertain=1 and responses=1 from lesson_private.route_audit162 where provider='cloudflare');
 assert public.lesson_quota('cloudflare',1000,null,null,0)='quota';
 assert (lesson_private.resources()#>>'{aura,ready}')::boolean;
end $$;
select 162 as success;
