-- Separate production from distribution. No existing release is opted in.
create table lesson_private.publisher(
 id boolean primary key default true check(id), mode text not null default 'off' check(mode in ('off','private','scheduled')),
 paused boolean not null default true, lease uuid, expiry timestamptz,
 report jsonb not null default '{}', checked timestamptz, channel text,
 failure text, retry timestamptz, failures int not null default 0);
insert into lesson_private.publisher default values;
create table lesson_private.outbox(
 n int primary key, sha text unique not null, entry jsonb not null,
 state text not null default 'queued', data jsonb not null default '{}',
 video text unique, slot date unique, published timestamptz, backup jsonb,
 changed timestamptz default now());
alter table lesson_private.publisher enable row level security;
alter table lesson_private.outbox enable row level security;
revoke all on lesson_private.publisher,lesson_private.outbox from public,anon,authenticated;
alter function public.mm12(jsonb) rename to mm12_link;
revoke all on function public.mm12_link(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare a text:=p->>'op'; r jsonb; s lesson_private.publisher; q lesson_private.outbox;
 v uuid; h jsonb; ch text:=p->>'channel'; x jsonb:=p->'data'; err text;
begin
 if a not in ('yt_claim','yt_save','yt_finish','yt_guard') then
  r:=public.mm12_link(p);
  if a='verify' and r->>'ok'='true' then
   select history into h from lesson_private.factory where id;
   if h->-1->'record' ? 'models' then
     insert into lesson_private.outbox(n,sha,entry,backup) values(jsonb_array_length(h),h->-1->>'sha',h->-1,p->'backup');
   end if;
  end if;
  return r;
 end if;
 select * into strict s from lesson_private.publisher where id for update;
 if a='yt_claim' then
  if s.expiry>now() or s.retry>now() then return '{"busy":true}'; end if;
  if not exists(select from vault.secrets where name='mandarin_youtube_refresh' and description=ch)
    or (s.channel is not null and s.channel<>ch) then raise exception 'channel mismatch';end if;
  v:=gen_random_uuid();
  update lesson_private.publisher set lease=v,expiry=now()+interval '12 minutes',channel=ch where id;
  select * into q from lesson_private.outbox where state not in ('published','removed','archived','private_done')
   and (state<>'scheduled' or slot<=(now() at time zone 'America/New_York')::date)
   order by (state='scheduled') desc,n limit 1;
  return jsonb_build_object('lease',v,'mode',case when s.paused then 'off' else s.mode end,
   'refresh',(select decrypted_secret from vault.decrypted_secrets where name='mandarin_youtube_refresh'),
   'job',to_jsonb(q)-'backup','last',(select max(slot) from lesson_private.outbox),
   'previous',(select video from lesson_private.outbox where n=q.n-1 and state='published'),
   'prior',(select jsonb_agg(data->'fingerprints') from lesson_private.outbox where n<q.n and data ? 'fingerprints'));
 end if;
 if s.lease is null or s.lease is distinct from (p->>'lease')::uuid or s.expiry<=now() then raise exception 'publisher lease'; end if;
 if a='yt_finish' then
  err:=left(p->>'failure',70);
  update lesson_private.publisher set lease=null,expiry=null,report=coalesce(p->'report',report),
    checked=now(),failure=err,failures=case when err is null then 0 else failures+1 end,
    retry=case when err is not null then now()+make_interval(mins=>least(360,15*(1<<least(failures,5)))) end where id;
  if err is not null and err is distinct from s.failure then
    insert into lesson_private.tg_events(kind,n) values('failed/youtube/'||err,(p->>'n')::int);
  end if;
  return '{"ok":true}';
 end if;
 if a='yt_guard' then
  return jsonb_build_object('ok',not s.paused and s.mode<>'off' and s.mode=p->>'mode');
 end if;
 select * into strict q from lesson_private.outbox where n=(p->>'n')::int for update;
 if q.sha is distinct from p->>'sha' or q.state in ('published','removed') or
   (q.video is not null and q.video is distinct from x->>'video') then raise exception 'job changed';end if;
 update lesson_private.outbox set data=x,state=x->>'state',video=x->>'video',slot=(x->>'slot')::date,
   published=case when x->>'state'='published' then now() end,changed=now() where n=q.n;
 if x->>'state'='published' then
   insert into lesson_private.tg_events(kind,n,uniq) values('published',q.n,'public-'||q.n) on conflict do nothing;
 end if;
 return '{"ok":true}';
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;

create function lesson_private.distribute() returns bigint language sql security definer set search_path='' as $$
 select net.http_post(url:=regexp_replace((select decrypted_secret from vault.decrypted_secrets where name='mandarin_url'),'/daily$','/distribution'),
 headers:=jsonb_build_object('Authorization','Bearer '||(select decrypted_secret from vault.decrypted_secrets where name='mandarin_secret')),
 body:='{}'::jsonb,timeout_milliseconds:=95000)
 from lesson_private.publisher where id and coalesce(expiry<now(),true) and coalesce(retry<=now(),true)
 and (checked is null or checked<now()-interval '24 hours' or (not paused and mode<>'off' and
 exists(select from lesson_private.outbox where state not in ('published','private_done','removed','archived'))))
$$;
revoke all on function lesson_private.distribute() from public,anon,authenticated;
select cron.schedule('mandarin-distribution','9,39 * * * *','select lesson_private.distribute()');

create function public.mm14_panel(uid bigint) returns jsonb language sql security definer set search_path='' as $$
 select jsonb_build_object('mode',mode,'paused',paused,'checked',checked,'failure',failure,'report',report,
 'bytes',(select coalesce(sum((metadata->>'size')::bigint),0) from storage.objects),
 'count',(select count(*) from lesson_private.outbox where state='published'),
 'queue',(select count(*) from lesson_private.outbox where state not in ('published','archived','removed')),
 'items',(select jsonb_agg(row_to_json(a)) from (select n,state,video,slot,published,backup is not null as backed from lesson_private.outbox order by n desc limit 20) a))
 from lesson_private.publisher where id and uid=(select owner from lesson_private.telegram where id)
$$;
revoke all on function public.mm14_panel(bigint) from public,anon,authenticated;
grant execute on function public.mm14_panel(bigint) to service_role;
do $$
declare src text:=pg_get_functiondef('public.mm_console_internal(jsonb)'::regprocedure);
begin
 src:=replace(src,$a$if c.cmd in ('pause','resume') then$a$,$b$if c.cmd in ('pause_publish','resume_publish') then
 update lesson_private.publisher set paused=(c.cmd='pause_publish') where id and mode<>'off';
 if not found then return '{"result":"Автопубликация не активирована"}'; end if;
 return '{"result":"Очередь обновлена. Уже назначенные на YouTube публикации сохраняются."}';
 elsif c.cmd in ('pause','resume') then$b$);
 src:=replace(src,$a$cmd in ('pause','resume','retry')$a$,$b$cmd in ('pause','resume','retry','pause_publish','resume_publish')$b$);
 if position('pause_publish' in src)=0 then raise exception 'console drift'; end if;
 execute src;
end $$;
