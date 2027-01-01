do $test$
begin
 if exists(select from lesson_private.short22_control where enabled) then raise exception 'default disabled';end if;
 if has_table_privilege('anon','lesson_private.short22_jobs','select') or has_function_privilege('authenticated','public.mm12(jsonb)','execute')
 or has_function_privilege('service_role','public.mmshort22_parent(jsonb)','execute') then raise exception 'short ACL';end if;
 if public.mm12(jsonb_build_object('op','short22_claim','lease',gen_random_uuid()))<>'{"ok":false}'::jsonb then raise exception 'short lease';end if;
 if public.mm14_panel(-1) is not null then raise exception 'panel owner';end if;
end $test$;
