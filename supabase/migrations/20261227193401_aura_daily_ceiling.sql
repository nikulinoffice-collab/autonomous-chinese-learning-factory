-- Internal UTC reservation ceiling only. Requires Workers Free (hard provider stop).
-- Keep 3400 as the conservative per-lesson estimate and per-lesson validation.
do $$
declare fn regprocedure; src text; updated text;
begin
 foreach fn in array array['lesson_private.check_aura_budget()'::regprocedure,
 'lesson_private.admission16_base()'::regprocedure,'public.mm12(jsonb)'::regprocedure] loop
   src:=pg_get_functiondef(fn);
   updated:=replace(replace(replace(replace(src,
     'new.units > 3400','new.units > 20000'),
     'units>=3400','units>=20000'),
     ')<=3400,false)',')<=20000,false)'),
     'greatest(0,3400-coalesce(sum(units)','greatest(0,20000-coalesce(sum(units)');
   if updated=src or replace(updated,'::int,3400)','') like '%3400%' then
     raise exception 'Unexpected Aura definition %',fn;
   end if;
   execute updated;
 end loop;
end $$;
