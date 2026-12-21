-- Inline two private forwarding layers. Keep the public worker and its leases.
do $migration$
declare
 item record;
 src text;
begin
 for item in select * from (values
 ('public.mm12_before_youtube(jsonb)','452d257277ea1ecc132410bf8010b865'),
 ('public.mm12_resources(jsonb)','5d57d7e7b1561f3003f2add7b5c63d86'),
 ('public.mm14_reserve(jsonb)','1550b8c83da46ca43ffa6fdfdb173312'),
 ('public.mm152_parent(jsonb)','ab6414bae10e6bb1fcf137c0cefd17f0'),
 ('lesson_private.admission16()','0b8c9e58ca17f2f88787320e2e642f93'),
 ('public.mm_console(jsonb)','9f628748555903f9ae5d9d38f644facf'),
 ('lesson_private.bot_tick()','f4a7ac5ff9df7976a5baf2e6223864c3')
 ) x(sig,digest) loop
 if (select md5(prosrc) from pg_proc where oid=item.sig::regprocedure) is distinct from item.digest then
 raise exception 'unexpected definition %',item.sig;
 end if;
 end loop;
 src:=pg_get_functiondef('public.mm12_before_youtube(jsonb)'::regprocedure);
 execute replace(src,'ans:=public.mm12_resources(p);',$part$
 declare t lesson_private.telegram;
 begin
  select * into t from lesson_private.telegram;
  if a='claim' and t.paused then return '{"busy":true,"paused":true}';end if;
  ans:=public.mm12_checked(p);
  if a in ('claim','status') then
   ans:=ans||jsonb_build_object('resources',lesson_private.resources(),'linked',t.owner is not null,'paused',t.paused);
  end if;
 end;$part$);
 src:=pg_get_functiondef('public.mm152_parent(jsonb)'::regprocedure);
 execute replace(src,'r:=public.mm14_reserve(p);',$part$
 declare f lesson_private.factory;
 begin
  if a='verify' then
   select * into strict f from lesson_private.factory where id for update;
   if f.pending is not null and f.draft is not null and jsonb_typeof(p->'backup')='object' then
    p:=jsonb_set(p,'{backup,draft}',f.draft);
   end if;
  end if;
  r:=public.mm14_worker(p);
  if a='claim' and r ? 'token' then
   r:=r||jsonb_build_object('buffer',lesson_private.can_buffer());
  end if;
 end;$part$);
 if exists(select from pg_proc where pronamespace in ('public'::regnamespace,'lesson_private'::regnamespace)
 and prosrc ~* '(mm14_reserve|mm12_resources)') then raise exception 'remaining caller';end if;
 drop function public.mm12_resources(jsonb);
 drop function public.mm14_reserve(jsonb);
 src:=pg_get_functiondef('lesson_private.bot_tick()'::regprocedure);
 execute replace(src,'''net-''||r.request_id','''net-day-''||(r.at at time zone ''America/New_York'')::date');
 src:=pg_get_functiondef('lesson_private.admission16()'::regprocedure);
 execute replace(src,$match$e->>'prompt_version'='163.1'$match$,$replace$e->>'prompt_version' in ('163.1','18.0')$replace$);
 src:=pg_get_functiondef('public.mm_console(jsonb)'::regprocedure);
 execute replace(src,'if result ? ''history'' then',$part$
 if result ? 'history' then
  if p->>'cmd' in ('budget','tokens','efficiency') then
   result:=result||jsonb_build_object('usage18',(
    select jsonb_build_object('lesson',n,'sent',count(*),'measured',count(tokens),'tokens',coalesce(sum(tokens),0),
      'cut',coalesce(sum(tokens) filter(where code='length'),0))
    from (select n,e->>'code' code,case when jsonb_typeof(e->'tokens')='number' then (e->>'tokens')::numeric end tokens
          from lesson_private.script_events where e->>'sent'='true') calls
    group by n order by n desc limit 1));
  end if;$part$);
end
$migration$;
