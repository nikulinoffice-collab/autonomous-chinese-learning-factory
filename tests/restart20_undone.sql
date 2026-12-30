do $$
declare s state20;
begin
 select * into strict s from state20;
 if s.q is distinct from (select jsonb_agg(to_jsonb(o) order by n) from lesson_private.outbox o)
 or s.f is distinct from (select to_jsonb(f)-'changed' from lesson_private.factory f)
 or s.w is distinct from (select jsonb_agg(to_jsonb(w)) from lesson_private.script_work w)
 or s.p is distinct from (select jsonb_agg(to_jsonb(p)) from lesson_private.parts p)
 or s.fn is distinct from (select md5(string_agg(oid::regprocedure::text||prosrc,'' order by oid)) from pg_proc
   where pronamespace in ('public'::regnamespace,'lesson_private'::regnamespace))
 or public.mm18_edition()<>'step19' then raise exception 'not undone';end if;
end $$;
