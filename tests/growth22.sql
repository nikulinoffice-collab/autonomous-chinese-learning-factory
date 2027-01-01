do $test$
declare l uuid:=gen_random_uuid(); a jsonb; k text;
begin
 if has_table_privilege('anon','lesson_private.growth22_tasks','select') or has_function_privilege('authenticated','lesson_private.growth22(jsonb)','execute') then raise exception 'growth ACL';end if;
 begin
   perform public.mm12(jsonb_build_object('op','growth22_plan','lease',l));
   raise exception 'unexpected success';
 exception when others then if sqlerrm<>'growth lease' then raise;end if;
 end;
 update lesson_private.publisher set paused=false,mode='scheduled',lease=l,expiry=now()+interval '5 minutes' where id;
 a:=public.mm12(jsonb_build_object('op','growth22_plan','lease',l));
 k:=a#>>'{task,key}';
 if k is null then raise exception 'missing task';end if;
 if public.mm12(jsonb_build_object('op','growth22_plan','lease',l))<>'{}'::jsonb then raise exception 'growth throttle';end if;
 perform public.mm12(jsonb_build_object('op','growth22_save','lease',l,'key',k,'ok',false,'value',jsonb_build_object('error','test')));
 if not exists(select from lesson_private.growth22_tasks where key=k and lease is null and value->>'last_error'='test' and next_at>now()) then raise exception 'missing receipt';end if;
 if lesson_private.growth22_level(105)<>1 or lesson_private.growth22_level(106)<>2 or lesson_private.growth22_level(1750)<>6 then raise exception 'level';end if;
end $test$;
