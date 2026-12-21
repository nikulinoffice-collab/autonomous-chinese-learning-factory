-- Only fenced operations use the worker token. Never expose it in the console.
lock table lesson_private.factory in share row exclusive mode;
do $$
begin
 if exists(select from lesson_private.factory where expiry>now() and not coalesce(
  (stage='yunxi' and changed=timestamptz '2026-12-21 15:15:19.033512+00'
   and pending is null and md5(draft::text)='663d61ea3aa1bd5c317da02f98f966c6'),false))
 then raise exception 'active worker'; end if;
 if md5((select prosrc from pg_proc where oid='public.mm12(jsonb)'::regprocedure)) is distinct from 'dad94d8c404be2a12a2bc13294315488'
 or md5((select prosrc from pg_proc where oid='lesson_private.admission16()'::regprocedure)) is distinct from '50b731c405a5c0876ee522e17b81f5b2'
 or md5((select prosrc from pg_proc where oid='lesson_private.retry_script()'::regprocedure)) is distinct from 'b959ed7dd3cd6611db776e49ec6ef177'
 then raise exception 'unexpected predecessor'; end if;
end $$;
create table lesson_private.snapshot17(n integer primary key,draft jsonb,checkpoint jsonb,saved_at timestamptz default now());
alter table lesson_private.snapshot17 enable row level security;
revoke all on lesson_private.snapshot17 from public,anon,authenticated;
insert into lesson_private.snapshot17(n,draft,checkpoint)
 select jsonb_array_length(history)+1,draft,latest from lesson_private.factory
 left join lesson_private.script_work on n=jsonb_array_length(history)+1 where draft is not null;
alter table lesson_private.factory add column pulse17 timestamptz,
 add column stats17 jsonb not null default '{}',add column retry17 timestamptz,
 add column failures17 int not null default 0;

do $$
declare src text:=pg_get_functiondef('public.mm12(jsonb)'::regprocedure);
begin
 src:=replace(src,' r:=public.mm152_parent(p);',$new$
 if a in ('heartbeat17','aura17') then
  select * into strict f from lesson_private.factory where id for update;
  if f.owner is null or f.owner is distinct from (p->>'token')::uuid or f.expiry is null or f.expiry<=clock_timestamp()
  then raise exception 'lease';end if;
  if a='heartbeat17' then
    if not coalesce((p->>'done')::int between 0 and (p->>'total')::int and (p->>'total')::int between 0 and 10000,false)
    then raise exception 'progress';end if;
    update lesson_private.factory set expiry=clock_timestamp()+interval '3 minutes',pulse17=clock_timestamp(),
      stats17=jsonb_build_object('done',(p->>'done')::int,'total',(p->>'total')::int,'mib',(p->>'memory')::int,
       'peak',greatest((stats17->>'peak')::int,(p->>'memory')::int)) where id;
    return '{"renewed":true}';
  end if;
  select jsonb_build_object('slots',greatest(0,lesson_private.script_cap('aura')-count(*)),
    'available',greatest(0,3400-coalesce(sum(units) filter(where reserved_at>=date_trunc('day',now(),'UTC')),0)))
   into r from lesson_private.requests where provider='aura' and reserved_at>now()-interval '24 hours';
  if (p->>'units')::int>(r->>'available')::int then
   update lesson_private.factory set retry17=date_trunc('day',now(),'UTC')+interval '1 day' where id;
  end if;
  return r;
 end if;
 r:=public.mm152_parent(p);
 if a='claim' and r ? 'token' and p->>'protocol'='17' then
   update lesson_private.factory set expiry=clock_timestamp()+interval '3 minutes',pulse17=clock_timestamp(),
     stats17='{}',retry17=null,failures17=case when f.owner is not null and f.expiry<=now() then least(10,failures17+1) else failures17 end where id;
   r:=r||'{"lease17":true}'::jsonb;
 elsif a='stage' and p->>'value' like 'failed/%' then
   update lesson_private.factory set failures17=least(10,failures17+1),
     retry17=greatest(retry17,now()+make_interval(mins=>least(60,5*(1<<least(4,failures17)))))
     where id and (draft is not null or pending is not null);
 elsif a='verify' or (a='part' and p->>'key' like 'pcm-%') then
   update lesson_private.factory set failures17=0,retry17=null where id;
 elsif a='status' then
   select * into strict f from lesson_private.factory where id;
   r:=r||jsonb_build_object('worker17',f.stats17||jsonb_build_object('pulse',f.pulse17,'retry',f.retry17,'failures',f.failures17,
    'cached',(select count(*) from lesson_private.parts where key like 'pcm-%')));
 end if;
$new$);
 if strpos(src,'heartbeat17')=0 then raise exception 'worker guard';end if;
 execute src;
 src:=pg_get_functiondef('lesson_private.admission16()'::regprocedure);
 src:=replace(src,' fc:=lesson_private.forecast161(needed);',$new$
 if (f.draft is not null or f.pending is not null) and reason in ('ready','interval','pending','backoff','reserve_review') then
   due:=greatest(f.retry17,f.changed+interval '3 minutes',
    case when f.owner is not null and f.expiry<=now() and f.failures17>0 then f.expiry+make_interval(mins=>least(60,5*(1<<least(f.failures17,4)))) end);
   if due>now() then
    tick:=date_bin(interval '5 minutes',due,timestamptz '2000-01-01'); if tick<due then tick:=tick+interval '5 minutes';end if;
    g:=g||jsonb_build_object('reason','backoff','resume',due);
   else
    g:=g||jsonb_build_object('reason',case when f.pending is null then 'ready' else 'pending' end,'resume',null);
   end if;
 end if;
 fc:=lesson_private.forecast161(needed);
$new$);
 if strpos(src,'f.retry17')=0 then raise exception 'admission guard'; end if;
 execute src;
 src:=pg_get_functiondef('lesson_private.retry_script()'::regprocedure);
 src:=replace(src,$a$(f.stage like 'failed/aura/%' or f.stage like 'failed/yunxi/%')$a$,
 $b$f.stage ~ '^failed/(aura|yunxi|render|media_check|staging|upload|timing|reconcile|script)/'$b$);
 if strpos(src,'media_check')=0 then raise exception 'retry guard';end if;
 execute src;
end $$;
