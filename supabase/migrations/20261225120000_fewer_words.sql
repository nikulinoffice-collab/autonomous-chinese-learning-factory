-- From HSK 4 on a lesson brings four or five new words and more old ones (owner's decision, December 25).
-- Only the daily acceptance report changes. Practice and assessment lessons still repeat six to eight old words.
do $$
declare src text:=pg_get_functiondef('lesson_private.capture_day()'::regprocedure);
begin
 if position('else v.introduced between 6 and 12 end' in src)=0 then raise exception 'trial drift';end if;
 execute replace(src,'else v.introduced between 6 and 12 end','else v.introduced between 4 and 12 end');
end $$;
