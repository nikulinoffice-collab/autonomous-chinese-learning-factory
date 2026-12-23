-- A length edit of an approved lesson keeps the pauses its writer set in the other lines.
-- 不是，我的 is "no, mine", without the comma it says "not mine". The order with Render does not
-- matter: an old worker ignores the new field, a new worker also accepts a correction without it.
do $migration$
declare src text;
begin
 if md5((select prosrc from pg_proc where oid='public.mm12_before_youtube(jsonb)'::regprocedure)) is distinct from 'd398ac35c64b7d82c9901cbd55a97f8b'
 then raise exception 'unexpected predecessor'; end if;
 src:=pg_get_functiondef('public.mm12_before_youtube(jsonb)'::regprocedure);
 src:=replace(src,$a$'prior',draft->'body',$a$,$b$'prior',draft->'body','marks',draft->'marks',$b$);
 if strpos(src,$b$'marks',draft->'marks',$b$)=0 then raise exception 'marks insertion'; end if;
 execute src;
end $migration$;
