-- The worker must be live before enabling automatic retry of an old timing_limit.
do $migration$
declare src text;
begin
 if md5((select prosrc from pg_proc where oid='public.mm12(jsonb)'::regprocedure)) is distinct from 'ab80c35114e26b7302321b23e3298b0c'
 or md5((select prosrc from pg_proc where oid='lesson_private.retry_script()'::regprocedure)) is distinct from 'eb42f5c33f13f61c628ca18c85325524'
 then raise exception 'unexpected predecessor'; end if;
 alter table lesson_private.factory add column timing18 jsonb;
 src:=pg_get_functiondef('public.mm12(jsonb)'::regprocedure);
 src:=replace(src,' if a in (''heartbeat17'',''aura17'') then',$body$
 if a='timing18' then
   select * into strict f from lesson_private.factory where id for update;
   if f.owner is null or f.owner is distinct from (p->>'token')::uuid or f.expiry is null or f.expiry<=clock_timestamp()
      or f.draft is null or f.stage is distinct from 'timing' then raise exception 'timing lease'; end if;
   if length(v::text)>1024 or not coalesce(jsonb_typeof(v)='object' and (
      (v ? 'lengths' and v->>'total'='6000' and jsonb_array_length(v->'lengths')=12
       and jsonb_array_length(v->'delta')=12 and (select sum(x::int) from jsonb_array_elements_text(v->'lengths') x)=6000
       and (select sum(x::int) from jsonb_array_elements_text(v->'delta') x)=0)
      or (v ? 'section' and (v->>'section')::int between 0 and 11 and (v->>'delta')::int<>0)),false)
      then raise exception 'timing report'; end if;
   update lesson_private.factory set timing18=jsonb_build_object('lesson',jsonb_array_length(history)+1,
      'lengths',v->'lengths','delta',v->'delta','section',v->'section','total',v->'total') where id;
   return '{"ok":true}';
 end if;
 if a in ('heartbeat17','aura17') then$body$);
 src:=replace(src,$a$r:=r||'{"lease17":true}'$a$,$b$r:=r||'{"lease17":true,"timing18":true}'$b$);
 src:=replace(src,$a$'worker17',f.stats17$a$,$b$'timing18',f.timing18,'worker17',f.stats17$b$);
 if strpos(src,'timing report')=0 or strpos(src,'"timing18":true')=0 or strpos(src,'f.timing18')=0 then raise exception 'timing insertion';end if;
 execute src;
 src:=pg_get_functiondef('lesson_private.retry_script()'::regprocedure);
 src:=replace(src,'upload|timing|reconcile','upload|timing|timing_limit|reconcile');
 if strpos(src,'timing_limit')=0 then raise exception 'retry insertion'; end if;
 execute src;
end $migration$;
