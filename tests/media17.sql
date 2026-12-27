do $$
declare v uuid:=gen_random_uuid(); r jsonb;
begin
 if exists(select from lesson_private.factory where history<>'[]'::jsonb) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.factory set owner=v,expiry=now()+interval '1 minute',draft='{}',stage='yunxi' where id;
 r:=public.mm12(jsonb_build_object('op','heartbeat17','token',v,'done',2,'total',3,'memory',123));
 assert r->>'renewed'='true';
 assert (select expiry>now()+interval '2 minutes' and stats17->>'done'='2' from lesson_private.factory);
 r:=public.mm12(jsonb_build_object('op','aura17','token',v,'units',1700));
 assert r->>'available'='20000' and r->>'slots'='7';
 perform public.mm12(jsonb_build_object('op','stage','token',v,'value','failed/render/TimeoutError'));
 perform public.mm12(jsonb_build_object('op','release','token',v));
 assert lesson_private.admission16()->>'reason'='backoff';
 update lesson_private.factory set retry17=now()-interval '1 minute',changed=now()-interval '6 minutes';
 assert lesson_private.admission16()->>'reason'='ready';
 r:=public.mm12('{"op":"claim","protocol":17}');
 assert r->>'lease17'='true' and r->'draft'='{}'::jsonb;
 begin
  perform public.mm12(jsonb_build_object('op','heartbeat17','token',v,'done',0,'total',0));
  raise exception 'stale owner';
 exception when others then if sqlerrm<>'lease' then raise;end if;end;
 update lesson_private.factory set expiry=now()-interval '1 minute';
 begin
  perform public.mm12(jsonb_build_object('op','heartbeat17','token',r->>'token','done',0,'total',0));
  raise exception 'expired owner';
 exception when others then if sqlerrm<>'lease' then raise;end if;end;
end $$;
select 17 as success;
