-- Isolated rollback fixture only.
do $$
declare v uuid; bad jsonb;
 good jsonb:='{"total":6240,"lengths":[101,164,233,1515,753,640,582,630,679,516,293,134],"delta":[-49,-86,-67,315,53,40,-118,30,79,16,43,-16]}';
begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.telegram set paused=false;
 update lesson_private.factory set draft='{"approved":true}',stage='failed/timing_limit/ValueError',changed=now()-interval '1 hour';
 v:=(public.mm12('{"op":"claim","protocol":17}')->>'token')::uuid;
 perform public.mm12(jsonb_build_object('op','stage','token',v,'value','timing'));
 perform public.mm12(jsonb_build_object('op','timing18','token',v,'value',good));
 if public.mm12('{"op":"status"}')#>>'{timing18,total}' is distinct from '6240' then raise exception 'bad timing';end if;
 -- Ten minutes stay valid, a wrong sum or a runaway length does not.
 perform public.mm12(jsonb_build_object('op','timing18','token',v,'value',
  '{"total":6000,"lengths":[150,256,306,1135,707,607,706,607,607,507,256,156],"delta":[0,6,6,-65,7,7,6,7,7,7,6,6]}'::jsonb));
 foreach bad in array array[good||'{"total":6250}',good||'{"total":9900}',good||'{"total":300}'] loop
  begin
   perform public.mm12(jsonb_build_object('op','timing18','token',v,'value',bad));
   raise exception 'accepted a wrong length';
  exception when others then if sqlerrm<>'timing report' then raise;end if;end;
 end loop;
 if position('between 480 and 900' in pg_get_functiondef('lesson_private.release18_guard()'::regprocedure))=0 then raise exception 'guard';end if;
 perform public.mm12(jsonb_build_object('op','release','token',v));
end $$;
select 1840 as success;
