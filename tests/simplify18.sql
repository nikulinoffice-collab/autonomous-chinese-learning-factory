do $$
declare s jsonb;
begin
 if to_regprocedure('public.mm14_reserve(jsonb)') is not null or to_regprocedure('public.mm12_resources(jsonb)') is not null then raise exception 'old wrappers';end if;
 update lesson_private.telegram set paused=true where id;
 s:=public.mm12_before_youtube('{"op":"claim"}');
 if s is distinct from '{"busy":true,"paused":true}'::jsonb then raise exception 'pause'; end if;
 s:=public.mm12_before_youtube('{"op":"status"}');
 if not s ?& array['resources','paused','linked'] then raise exception 'missing status';end if;
 if has_function_privilege('anon','public.mm_console(jsonb)','execute') then raise exception 'permissions';end if;
end $$;
select 18 as success;
