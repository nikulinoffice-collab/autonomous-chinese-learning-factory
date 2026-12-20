-- One source of truth. A failed attempt or a restored preview cannot grant credit.
create view lesson_private.course_lessons with (security_invoker=true) as
select ord::integer n,h->>'day' as release_day,h->'record' r,h->'record'->'course' c
from lesson_private.factory cross join lateral jsonb_array_elements(history) with ordinality x(h,ord) where id;
create view lesson_private.course_reviews with (security_invoker=true) as
with words as (select z->>0 word,min(n) first_n from lesson_private.course_lessons
 cross join lateral jsonb_array_elements(r->'introduced') t(z) group by 1),
 attempts as (select z word,max(n) last_n,count(distinct n)::int tries from lesson_private.course_lessons
 cross join lateral jsonb_array_elements_text(r->'active') t(z) group by 1)
select word,first_n,last_n,coalesce(tries,0) attempts,
 coalesce(last_n,first_n)+(array[1,3,7,14,30,60,90,180])[least(8,coalesce(tries,0)+1)] due_n
 from words left join attempts using(word);
create view lesson_private.course_coverage with (security_invoker=true) as
select (c->>'level')::int stage,c->>'skill' skill,c->>'domain' domain,
 count(distinct c->>'goal') goals,count(distinct c->>'grammar') patterns,
 sum(jsonb_array_length(r->'introduced')) new_items,max(n) latest
from lesson_private.course_lessons where c->>'reviewed'='true' group by 1,2,3;
revoke all on lesson_private.course_lessons,lesson_private.course_reviews,lesson_private.course_coverage from public,anon,authenticated;
do $$
declare src text:=pg_get_functiondef('lesson_private.capture_day()'::regprocedure);
begin
 if position('v.introduced between 6 and 8' in src)=0 then raise exception 'trial drift';end if;
 execute replace(src,'v.introduced between 6 and 8',$gate$(case when f.history->(v.n::int-1)->'record'->'course'->>'kind' in ('practice','assessment')
 then v.introduced=0 and f.history->(v.n::int-1)->'record'->'course'->>'reviewed'='true'
 and jsonb_array_length(f.history->(v.n::int-1)->'record'->'course'->'focus') between 6 and 8
 and (f.history->(v.n::int-1)->'record'->'active') @> (f.history->(v.n::int-1)->'record'->'course'->'focus')
 else v.introduced between 6 and 8 end)$gate$);
end $$;
