-- Isolated rollback fixture only.
do $$
declare r jsonb; v uuid; report jsonb;
begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.telegram set paused=false;
 update lesson_private.factory set draft='{"approved":true}',stage='failed/timing_limit/ValueError',changed=now()-interval '1 hour';
 r:=public.mm12('{"op":"claim","protocol":17}');
 if r->>'timing18' is distinct from 'true' or r#>>'{draft,approved}' is distinct from 'true' then raise exception 'lost approval';end if;
 v:=(r->>'token')::uuid;
 perform public.mm12(jsonb_build_object('op','stage','token',v,'value','timing'));
 report:='{"total":6000,"lengths":[150,256,306,1135,707,607,706,607,607,507,256,156],"delta":[0,6,6,-65,7,7,6,7,7,7,6,6]}';
 begin
  perform public.mm12(jsonb_build_object('op','timing18','token',gen_random_uuid(),'value',report));
  raise exception 'accepted wrong lease';
 exception when others then if sqlerrm<>'timing lease' then raise;end if;end;
 perform public.mm12(jsonb_build_object('op','timing18','token',v,'value',report));
 if public.mm12('{"op":"status"}')#>>'{timing18,delta,3}' is distinct from '-65' then raise exception 'bad timing';end if;
 perform public.mm12(jsonb_build_object('op','release','token',v));
end $$;
select 1810 as success;
