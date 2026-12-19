-- Preserve existing lease checks, daily fences, grants and archive checks.
-- Abort atomically on unexpected upstream changes.
do $migration$
declare patch record; src text;
begin
 for patch in select * from (values
 ('lesson_private.daily()', 'jsonb_array_length(history)<30 and ', '', 1),
 ('lesson_private.bot_tick()', 'and n<30 and ', 'and ', 1),
 ('lesson_private.track()', 'if n=30 then', 'if n>0 and n%30=0 then', 1),
 ('lesson_private.track()', $q$values('complete',30,'complete')$q$, $q$values('complete',n,'cycle-'||n)$q$, 1),
 ('lesson_private.mm12(jsonb)', 'n<=30 and ', 'n>0 and ', 2),
 ('lesson_private.mm12(jsonb)', $q$lpad(n::text,2,'0')$q$, $q$lpad(n::text,greatest(2,length(n::text)),'0')$q$, 1),
 ('public.mm12_checked(jsonb)', $q$lpad(i::text,2,'0')$q$, $q$lpad(i::text,greatest(2,length(i::text)),'0')$q$, 1),
 ('public.lesson_preview(text,text,text)', '[0-9]{2}-', '(0[1-9]|[1-9][0-9]+)-', 1)
 ) t(signature,needle,substitute,expected)
 loop
   src:=pg_get_functiondef(patch.signature::regprocedure);
   if length(src)-length(replace(src,patch.needle,'')) <> patch.expected*length(patch.needle) then
     raise exception 'Unexpected definition for %',patch.signature;
   end if;
   execute replace(src,patch.needle,patch.substitute);
 end loop;
end $migration$;

alter table lesson_private.previews drop constraint previews_path_check,
 add constraint previews_path_check check(path ~ '^(test|daily)/(0[1-9]|[1-9][0-9]+)-[a-f0-9]{64}\.mp4$');
