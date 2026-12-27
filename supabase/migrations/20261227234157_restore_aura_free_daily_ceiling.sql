-- Restore the conservative Aura-2 UTC reservation ceiling for Workers Free.
-- 3400 chars ~= 9273 neurons; other Workers AI models share the remaining quota.
-- Preserve the separate 3400-character lesson limit and rolling reservation slots.
do $$
declare fn regprocedure; src text; updated text; expected int; actual int;
begin
 foreach fn in array array['lesson_private.check_aura_budget()'::regprocedure,
 'lesson_private.admission16_base()'::regprocedure,'public.mm12(jsonb)'::regprocedure] loop
   src:=pg_get_functiondef(fn);
   updated:=replace(replace(replace(replace(src,
     'new.units > 20000','new.units > 3400'),
     'units>=20000','units>=3400'),
     ')<=20000,false)',')<=3400,false)'),
     'greatest(0,20000-coalesce(sum(units)','greatest(0,3400-coalesce(sum(units)');
   expected:=case when fn='lesson_private.admission16_base()'::regprocedure then 3 else 1 end;
   actual:=(length(src)-length(updated));
   if actual<>expected or updated ~ '(^|[^0-9])20000([^0-9]|$)' then
     raise exception 'Unexpected Aura definition %',fn;
   end if;
   execute updated;
 end loop;
end $$;
