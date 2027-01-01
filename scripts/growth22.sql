-- STEP 22: private, bounded growth work using the existing publisher fence.
create table if not exists lesson_private.growth22_tasks(
 key text primary key, kind text not null check(kind in ('playlist','organize','observe','reach')),
 n int, attempted timestamptz not null default now(), next_at timestamptz not null default now(),
 lease uuid, saved timestamptz, value jsonb not null default '{}'::jsonb
);
create table if not exists lesson_private.growth22_reach(
 video text not null, day date not null, impressions bigint not null check(impressions>=0),
 ctr double precision check(ctr between 0 and 100), report_id text not null,
 primary key(video,day)
);
alter table lesson_private.growth22_tasks enable row level security;
alter table lesson_private.growth22_reach enable row level security;
revoke all on lesson_private.growth22_tasks,lesson_private.growth22_reach from public,anon,authenticated,service_role;

create or replace function lesson_private.growth22_level(n int) returns int
language sql immutable set search_path='' as $$
 select case when n between 1 and 105 then 1 when n between 106 and 182 then 2
 when n between 183 and 322 then 3 when n between 323 and 623 then 4
 when n between 624 and 1148 then 5 when n between 1149 and 1750 then 6 end
$$;
revoke all on function lesson_private.growth22_level(int) from public,anon,authenticated,service_role;

create or replace function lesson_private.growth22(p jsonb) returns jsonb
language plpgsql set search_path='' as $$
declare s lesson_private.publisher; task jsonb; k text; v jsonb; ok boolean; current_task lesson_private.growth22_tasks;
begin
 select * into strict s from lesson_private.publisher where id for update;
 if s.lease is null or s.lease is distinct from (p->>'lease')::uuid or s.expiry<=clock_timestamp()
 or s.paused or s.mode<>'scheduled' then raise exception 'growth lease';end if;
 if p->>'op'='growth22_plan' then
   -- Keep optional writes at most once in 20 minutes and data bounded. Primary production is independent.
   if exists(select from lesson_private.growth22_tasks where attempted>now()-interval '20 minutes') then return '{}';end if;
   delete from lesson_private.growth22_reach where day<current_date-30;
   -- Authorized observations are short-lived. Keep only completion receipts after 30 days.
   update lesson_private.growth22_tasks set value=jsonb_build_object('expired',true)
     where kind='observe' and saved<now()-interval '30 days' and not (value ? 'expired');
   with pubs as (
      select n,video,published,lesson_private.growth22_level(n) as level
      from lesson_private.outbox where state='published' and video ~ '^[A-Za-z0-9_-]{11}$'
      and published is not null and n between 1 and 1750
   ), candidates as (
      select 'playlist:'||l as key,'playlist'::text as kind,null::int as n,
        jsonb_build_object('level',l) as args,case when exists(select from pubs where level=l) then 0 else 4 end as priority
      from generate_series(1,6) l
      union all
      select 'organize:'||o.n||':'||coalesce(prev.video,'-')||':'||coalesce(nxt.video,'-'),'organize',o.n,
        jsonb_build_object('video',o.video,'playlist_id',t.value->>'playlist_id','previous',prev.video,'following',nxt.video),1
      from pubs o join lesson_private.growth22_tasks t on t.key='playlist:'||o.level and t.value ? 'playlist_id'
      left join pubs prev on prev.n=o.n-1 left join pubs nxt on nxt.n=o.n+1
      union all
      select 'reach','reach',null,jsonb_build_object('processed',coalesce(
        (select value->'processed' from lesson_private.growth22_tasks where key='reach'),'[]'::jsonb)),2
      union all
      select 'observe:'||o.n||':'||h,'observe',o.n,jsonb_build_object('video',o.video,'published',o.published,'hours',h,
        'reach',(select jsonb_build_object('day',g.day,'impressions',g.impressions,'ctr',g.ctr) from lesson_private.growth22_reach g
                 where g.video=o.video order by g.day desc limit 1)),3
      from pubs o cross join unnest(array[24,72,168,336,720]) h
      where o.published+make_interval(hours=>h)<=now()
   )
   select c.args||jsonb_build_object('key',c.key,'kind',c.kind,'n',c.n) into task
   from candidates c left join lesson_private.growth22_tasks t on t.key=c.key
   where t.key is null or t.next_at<=now() order by c.priority,c.n nulls last,c.key limit 1;
   if task is null then return '{}';end if;
   insert into lesson_private.growth22_tasks(key,kind,n,attempted,next_at,lease)
     values(task->>'key',task->>'kind',(task->>'n')::int,now(),now()+interval '2 hours',s.lease)
     on conflict(key) do update set attempted=excluded.attempted,next_at=excluded.next_at,lease=excluded.lease;
   return jsonb_build_object('task',task);
 elsif p->>'op'='growth22_save' then
   k:=p->>'key'; v:=p->'value'; ok:=coalesce((p->>'ok')::boolean,false);
   select * into strict current_task from lesson_private.growth22_tasks where key=k for update;
   if current_task.lease is distinct from s.lease or jsonb_typeof(v) is distinct from 'object' or length(v::text)>900000 then
    raise exception 'growth receipt';end if;
   if ok and current_task.kind='reach' and v->>'status'='report_ingested' then
     if jsonb_typeof(v->'rows') is distinct from 'array' or jsonb_array_length(v->'rows')>5000 or length(v->>'report_id')>200 then raise exception 'reach rows';end if;
     insert into lesson_private.growth22_reach(video,day,impressions,ctr,report_id)
     select x.video,x.day,x.impressions,x.ctr,v->>'report_id'
     from jsonb_to_recordset(v->'rows') x(video text,day date,impressions bigint,ctr double precision)
     join lesson_private.outbox o on o.video=x.video and o.state='published'
     where x.day between current_date-30 and current_date
     on conflict(video,day) do update set impressions=excluded.impressions,ctr=excluded.ctr,report_id=excluded.report_id;
   end if;
   update lesson_private.growth22_tasks set lease=null,
     value=case when ok then v-'rows' else value||jsonb_build_object('last_error',v->>'error') end,
     saved=case when ok then now() else saved end,
     next_at=case when not ok then now()+interval '6 hours'
                  when kind='reach' and v->>'status'='report_ingested' then now()+interval '30 minutes'
                  when kind='reach' then now()+interval '6 hours'
                  else 'infinity'::timestamptz end where key=k;
   return '{"ok":true}'::jsonb;
 end if;
 raise exception 'growth op';
end $$;
revoke all on function lesson_private.growth22(jsonb) from public,anon,authenticated,service_role;

-- Preserve the existing dispatcher verbatim except for the two fenced operations and opt-in flag.
do $patch$
declare src text; marker text:=' if a in (''advert20_get'',''advert20_put'') then';
begin
 src:=pg_get_functiondef('public.mm12(jsonb)'::regprocedure);
 if position('growth22_plan' in src)=0 then
   if position(marker in src)=0 or (length(src)-length(replace(src,' return r;','')))/length(' return r;')<>1 then
     raise exception 'unexpected dispatcher';
   end if;
   src:=replace(src,marker,' if a in (''growth22_plan'',''growth22_save'') then return lesson_private.growth22(p);end if;'||chr(10)||marker);
   src:=replace(src,' return r;',' if a=''yt_claim'' and r ? ''lease'' then r:=r||''{"growth22":true}''::jsonb;end if;'||chr(10)||' return r;');
   execute src;
 end if;
end $patch$;
