-- Retention stays disabled. Only the object path and the choice of the next audit change.
alter table lesson_private.outbox add column audited_at timestamptz;
do $migration$
declare src text;
begin
 if md5((select prosrc from pg_proc where oid='public.mm14_retire()'::regprocedure)) is distinct from '0b6da688cc2fa28799604883d16bde4a'
 or md5((select prosrc from pg_proc where oid='public.mm152_parent(jsonb)'::regprocedure)) is distinct from '0aceedde416787f01bd20c9a4acb6154'
 then raise exception 'unexpected predecessor'; end if;

 -- Step18 archives live in their own folder. The pilot originals in the root are never selected for it.
 src:=pg_get_functiondef('public.mm14_retire()'::regprocedure);
 src:=replace(src,' path:=lpad(',' path:=case when q.entry->>''edition''=''step18'' then ''step18/'' else '''' end||lpad(');
 if strpos(src,'''step18/''')=0 then raise exception 'retention path'; end if;
 execute src;

 -- A deleted video never passes its audit. Rotate, so it cannot hide every later release.
 src:=pg_get_functiondef('public.mm152_parent(jsonb)'::regprocedure);
 src:=replace(src,'coalesce(checked_public<now()-interval ''7 days'',true) order by checked_public nulls first,n limit 1;',
 'coalesce(checked_public<now()-interval ''7 days'',true) and coalesce(audited_at<now()-interval ''1 day'',true)
    order by audited_at nulls first,n limit 1;');
 src:=replace(src,'if found then r:=r||jsonb_build_object(''audit''',
 'if found then update lesson_private.outbox set audited_at=now() where n=q.n;
    r:=r||jsonb_build_object(''audit''');
 if strpos(src,'order by audited_at')=0 or strpos(src,'set audited_at')=0 then raise exception 'audit rotation'; end if;
 execute src;
end $migration$;
