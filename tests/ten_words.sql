-- Isolated rollback fixture only.
do $$
declare yesterday date:=(now() at time zone 'America/New_York')::date-1; n int; ok boolean;
begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.telegram set installed=now()-interval '3 days';
 foreach n in array array[5,6,8,9,10,11] loop
  delete from lesson_private.trial_results;
  update lesson_private.factory set history=jsonb_build_array(jsonb_build_object('day',yesterday,'record',jsonb_build_object(
   'topic','x','turns',25,'active','[]'::jsonb,'voices','["orpheus","luna","zm_yunxi"]'::jsonb,'course','{"kind":"learn","reviewed":true}'::jsonb,
   'introduced',(select jsonb_agg(jsonb_build_array(i,'x','x')) from generate_series(1,n) i))));
  perform lesson_private.capture_day();
  select (snapshot->>'qa')::boolean into ok from lesson_private.trial_results where day=yesterday;
  if ok is distinct from (n between 6 and 10) then raise exception '% words reported as %',n,ok;end if;
 end loop;
end $$;
select 2318 as success;
