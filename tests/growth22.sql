do $test$
declare l uuid:=gen_random_uuid(); a jsonb; result jsonb;
begin
 if has_table_privilege('anon','lesson_private.growth22_samples','select')
 or has_function_privilege('authenticated','public.mm12(jsonb)','execute')
 or has_function_privilege('service_role','public.mm22_parent(jsonb)','execute') then raise exception 'growth ACL';end if;
 if public.mm12(jsonb_build_object('op','growth22_task','lease',l))<>'{"ok":false}'::jsonb then raise exception 'disabled gate';end if;
 update lesson_private.growth22_control set enabled=true,task=null,task_lease=null,reach_due=now()-interval '1 minute' where id;
 update lesson_private.publisher set paused=false,mode='scheduled',lease=l,expiry=now()+interval '5 minutes' where id;
 a:=public.mm12(jsonb_build_object('op','growth22_task','lease',l));
 if a->>'kind' not in ('navigation','metrics','reach') or a->>'kind' is null then raise exception 'missing task';end if;
 if public.mm12(jsonb_build_object('op','growth22_task','lease',l))<>'{}'::jsonb then raise exception 'same lease replay';end if;
 result:=public.mm12(jsonb_build_object('op','growth22_save','lease',l,'task',a||'{"extra":true}'::jsonb,'result','{"complete":true}'::jsonb));
 if result<>'{"ok":false}'::jsonb then raise exception 'bad receipt';end if;
 result:=public.mm12(jsonb_build_object('op','growth22_save','lease',l,'task',a,'result','{"error":"test","status":"error","complete":false}'::jsonb));
 if result<>'{"ok":true}'::jsonb then raise exception 'missing receipt';end if;
 if not exists(select from lesson_private.growth22_control where id and task is null and last_error='test') then raise exception 'missing state';end if;
end $test$;
