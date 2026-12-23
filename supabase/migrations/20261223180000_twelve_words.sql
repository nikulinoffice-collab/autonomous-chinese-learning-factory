-- A lesson may teach up to twelve new words (owner's decision, December 23). The writer is still asked for six to eight.
-- Only the daily acceptance report changes. Practice and assessment lessons still repeat six to eight old words.
do $$
declare src text:=pg_get_functiondef('lesson_private.capture_day()'::regprocedure);
begin
 if position('else v.introduced between 6 and 8 end' in src)=0 then raise exception 'trial drift';end if;
 execute replace(src,'else v.introduced between 6 and 8 end','else v.introduced between 6 and 12 end');
end $$;
