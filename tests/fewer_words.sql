-- Isolated rollback fixture only.
do $$
declare yesterday date:=(now() at time zone 'America/New_York')::date-1; n int; ok boolean; gap boolean;
begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.telegram set installed=now()-interval '3 days';
 foreach n in array array[3,4,5,6,12,13] loop
  delete from lesson_private.trial_results;
  update lesson_private.factory set history=jsonb_build_array(jsonb_build_object('day',yesterday,'record',jsonb_build_object(
   'topic','x','turns',25,'active','[]'::jsonb,'voices','["orpheus","luna","zm_yunxi"]'::jsonb,'course','{"kind":"learn","reviewed":true}'::jsonb,
   'introduced',(select jsonb_agg(jsonb_build_array(i,'x','x')) from generate_series(1,n) i))));
  perform lesson_private.capture_day();
  select (snapshot->>'qa')::boolean into ok from lesson_private.trial_results where day=yesterday;
  if ok is distinct from (n between 4 and 12) then raise exception '% words reported as %',n,ok;end if;
 end loop;
 -- A repetition: six words, up to four of them new. Every word is either repeated or new.
 foreach n in array array[0,2,4,5] loop
  foreach gap in array array[false,true] loop
   delete from lesson_private.trial_results;
   update lesson_private.factory set history=jsonb_build_array(jsonb_build_object('day',yesterday,'record',jsonb_build_object(
    'topic','x','turns',25,'voices','["orpheus","luna","zm_yunxi"]'::jsonb,
    'active',(select coalesce(jsonb_agg('w'||i),'[]') from generate_series(n+1+gap::int,6) i),
    'course',jsonb_build_object('kind','practice','reviewed',true,'focus',(select jsonb_agg('w'||i) from generate_series(1,6) i)),
    'introduced',(select coalesce(jsonb_agg(jsonb_build_array('w'||i,'x','x')),'[]') from generate_series(1,n) i))));
   perform lesson_private.capture_day();
   select (snapshot->>'qa')::boolean into ok from lesson_private.trial_results where day=yesterday;
   if ok is distinct from (n<=4 and not gap) then raise exception 'repetition with % new words, gap %, reported as %',n,gap,ok;end if;
  end loop;
 end loop;
end $$;
select 2325 as success;
