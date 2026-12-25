-- A lesson lasts as long as its material needs: from 8 to 15 minutes (owner's decision, December 25).
-- The report of the chapters must still add up, and a lesson of exactly ten minutes stays valid.
do $$
declare src text:=pg_get_functiondef('public.mm12(jsonb)'::regprocedure);
begin
 if position('v->>''total''=''6000''' in src)=0 or position('jsonb_array_elements_text(v->''lengths'') x)=6000' in src)=0
  or position('jsonb_array_elements_text(v->''delta'') x)=0' in src)=0 then raise exception 'timing drift';end if;
 src:=replace(src,'v->>''total''=''6000''','(v->>''total'')::int between 4800 and 9000');
 src:=replace(src,'jsonb_array_elements_text(v->''lengths'') x)=6000','jsonb_array_elements_text(v->''lengths'') x)=(v->>''total'')::int');
 src:=replace(src,'jsonb_array_elements_text(v->''delta'') x)=0','jsonb_array_elements_text(v->''delta'') x)=(v->>''total'')::int-6000');
 execute src;
 src:=pg_get_functiondef('lesson_private.release18_guard()'::regprocedure);
 if position('(t->>''seconds'')::int=600' in src)=0 then raise exception 'guard drift';end if;
 src:=replace(src,'(t->>''seconds'')::int=600','(t->>''seconds'')::numeric between 480 and 900');
 execute src;
end $$;
