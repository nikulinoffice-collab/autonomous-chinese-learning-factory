-- From HSK 4 on a lesson brings four or five new words and more old ones (owner's decision, December 25).
-- A practice or assessment lesson still names six to eight words, but up to four of them may be new.
-- Only the daily acceptance report changes.
do $$
declare src text:=pg_get_functiondef('lesson_private.capture_day()'::regprocedure);
begin
 if position('else v.introduced between 6 and 12 end' in src)=0 or position('then v.introduced=0 and' in src)=0
  or position('->''active'') @>' in src)=0 then raise exception 'trial drift';end if;
 src:=replace(src,'else v.introduced between 6 and 12 end','else v.introduced between 4 and 12 end');
 src:=replace(src,'then v.introduced=0 and','then v.introduced between 0 and 4 and');
 -- A new word is recorded as introduced, not yet as repeated.
 src:=replace(src,'->''active'') @>','->''active'' || jsonb_path_query_array(f.history->(v.n::int-1),''$.record.introduced[*][0]'')) @>');
 execute src;
end $$;
