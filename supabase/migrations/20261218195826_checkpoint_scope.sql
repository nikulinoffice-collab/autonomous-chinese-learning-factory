-- Only the active course owns the two checkpoint namespaces.
do $fix$
declare src text:=pg_get_functiondef('lesson_private.mm12(jsonb)'::regprocedure);
begin
 if position('delete from lesson_private.parts;' in src)=0 then
    raise exception 'unexpected checkpoint implementation';
 end if;
 execute replace(src,'delete from lesson_private.parts;',
   $sql$delete from lesson_private.parts where key ~ '^(pcm-[a-f0-9]{64}|zip-[0-9]{2})$';$sql$);
end
$fix$;
