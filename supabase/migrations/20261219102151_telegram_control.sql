create table lesson_private.tg_events(
 id bigint generated always as identity primary key,
 kind text not null, n int, created timestamptz not null default now(),
 attempts int default 0, due timestamptz default now(), sent timestamptz,
 uniq text unique, failure text, reserved uuid);
create table lesson_private.tg_commands(
 seq bigint primary key, cmd text not null, at timestamptz default now(),
 confirmation uuid, confirmed boolean default false);
create table lesson_private.tg_files(
 key text primary key, file_id text not null);
alter table lesson_private.tg_events enable row level security;
alter table lesson_private.tg_commands enable row level security;
alter table lesson_private.tg_files enable row level security;
revoke all on lesson_private.tg_events,lesson_private.tg_commands,lesson_private.tg_files from public,anon,authenticated;

create function lesson_private.track() returns trigger language plpgsql security definer set search_path='' as $$
declare n int:=jsonb_array_length(new.history);
begin
 if new.stage='verified' and n>jsonb_array_length(old.history) then
  insert into lesson_private.tg_events(kind,n,uniq) values('video',n,'release-'||n) on conflict do nothing;
  if n=30 then insert into lesson_private.tg_events(kind,n,uniq) values('complete',30,'complete') on conflict do nothing; end if;
 elsif new.stage like 'failed/%' and new.changed is distinct from old.changed then
  insert into lesson_private.tg_events(kind,n) values(new.stage,n+1);
 elsif new.stage='script' and new.changed is distinct from old.changed then
  insert into lesson_private.tg_events(kind,n,sent) values('run',n+1,now());
 end if;
 return new;
end $$;
create trigger telegram_track after update of history,stage on lesson_private.factory for each row execute function lesson_private.track();

create function lesson_private.daily() returns bigint language sql security definer set search_path='' as $$
 select net.http_post(
 url:=(select decrypted_secret from vault.decrypted_secrets where name='mandarin_url'),
 headers:=jsonb_build_object('Authorization','Bearer '||(select decrypted_secret from vault.decrypted_secrets where name='mandarin_secret')),
 body:='{}'::jsonb,timeout_milliseconds:=120000)
 from lesson_private.factory f cross join lesson_private.telegram t
 where not t.paused and coalesce(f.expiry<=now(),true) and (cardinality(previews)>0 or pending is not null or
 (jsonb_array_length(history)<30 and coalesce((history->-1->>'day')::date,date '1970-01-01') < (now() at time zone 'America/New_York')::date))
$$;
revoke all on function lesson_private.daily() from public,anon,authenticated;

create function public.mm_console(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare t lesson_private.telegram; f lesson_private.factory; a text:=p->>'op'; cmd text:=p->>'cmd';
 q lesson_private.tg_events; c lesson_private.tg_commands; hours int[]; m int; ticket bigint;
begin
 select * into strict t from lesson_private.telegram where id for update;
 if t.owner is null or t.owner is distinct from (p->>'uid')::bigint then raise exception 'owner';end if;
 select * into strict f from lesson_private.factory where id;
 if a='command' then
  insert into lesson_private.tg_commands(seq,cmd) values((p->>'seq')::bigint,left(cmd,90)) on conflict do nothing;
  if not found then return '{"duplicate":true}';end if;
  if cmd like 'confirm:%' then
   update lesson_private.tg_commands set confirmed=true where confirmation::text=substr(cmd,9) and not confirmed and at>now()-interval '3 minutes' returning * into c;
   if not found then return '{"result":"Подтверждение истекло"}';end if;
   if c.cmd in ('pause','resume') then
    update lesson_private.telegram set paused=c.cmd='pause' where id;
    return jsonb_build_object('result',case when c.cmd='pause' then 'Следующие запуски приостановлены. Активный выпуск продолжится.' else 'Расписание включено' end);
   elsif c.cmd='retry' then
    if f.stage not like 'failed/%' and f.pending is null and cardinality(f.previews)=0 then return '{"result":"Нет неудачного задания"}';end if;
    if exists(select from lesson_private.tg_commands where seq<>c.seq and cmd='retry' and confirmed and at>now()-interval '10 minutes') then return '{"result":"Повтор доступен через 10 минут"}';end if;
    ticket:=lesson_private.daily();
    return jsonb_build_object('result',case when ticket is null then 'Проверьте паузу, занятость и дневной лимит' else 'Запрос поставлен в очередь' end);
   elsif c.cmd like 'hours:%' then
    select array_agg(distinct h order by h) into hours from unnest(string_to_array(substr(c.cmd,7),',')::int[]) h;
    if cardinality(hours)<>3 or hours[1]<3 or hours[3]>23 then raise exception 'hours';end if;
    select array_agg(h-3 order by h) into hours from unnest(hours) h;
    perform cron.schedule('mandarin-daily','23 '||array_to_string(hours,',')||' * * *','select lesson_private.daily()');
    update lesson_private.telegram set hours=(select array_agg(h-3 order by h) from unnest(string_to_array(substr(c.cmd,7),',')::int[]) h) where id;
    return '{"result":"Расписание обновлено"}';
   end if;
  elsif cmd in ('pause','resume','retry') or cmd ~ '^hours:[0-9]{1,2},[0-9]{1,2},[0-9]{1,2}$' then
   update lesson_private.tg_commands set confirmation=gen_random_uuid() where seq=(p->>'seq')::bigint returning * into c;
   return jsonb_build_object('confirmation',c.confirmation);
  elsif cmd='toggle' then update lesson_private.telegram set notifications=not notifications where id returning * into t;
  elsif cmd='weekly' then update lesson_private.telegram set weekly=not weekly where id returning * into t;
  end if;
 elsif a='take' then
  update lesson_private.tg_events set attempts=attempts+1,due=now()+interval '5 minutes',reserved=gen_random_uuid()
   where id=(select id from lesson_private.tg_events where sent is null and due<=now() and attempts<8 and
    (kind not like 'failed/%' or t.notifications or kind like '%archive%') and (kind<>'weekly' or t.weekly) order by id limit 1 for update skip locked)
   returning * into q;
  if not found then return '{}'::jsonb;end if;
 elsif a='ack' then
  update lesson_private.tg_events set sent=case when p->>'failure' is null then now() end,
  due=now()+make_interval(mins=>least(360,2^attempts::int)::int),failure=left(p->>'failure',80),reserved=null
  where reserved=(p->>'reservation')::uuid and sent is null;
  return '{"ok":true}';
 elsif a='file' then
  insert into lesson_private.tg_files values(p->>'key',p->>'file') on conflict(key) do update set file_id=excluded.file_id;
  return '{"ok":true}';
 elsif a<>'status' then raise exception 'operation';end if;
 return public.mm12('{"op":"status"}')||jsonb_build_object('event',to_jsonb(q),'hours',t.hours,'weekly',t.weekly,'alerts',t.notifications,'paused',t.paused,
 'history',f.history,'files',(select jsonb_object_agg(key,file_id) from lesson_private.tg_files),
 'installed',t.installed,'started',(select max(created) from lesson_private.tg_events where kind='run'),
 'quota',(select jsonb_agg(jsonb_build_object('name',l.provider,'enabled',l.enabled,'calls',(select count(*) from lesson_private.requests r where r.provider=l.provider and reserved_at>now()-interval '24 hours'))) from lesson_private.limits l),
 'bytes',(select sum((metadata->>'size')::bigint) from storage.objects where bucket_id in ('mandarin-private','mandarin-previews')),
 'database',pg_database_size(current_database()),
 'events',(select jsonb_agg(x) from (select kind,n,created,sent,attempts,failure from lesson_private.tg_events order by id desc limit 100) x),
 'manual',(select count(*) from lesson_private.tg_commands where confirmed and at>=now()-interval '7 days'));
end $$;
revoke all on function public.mm_console(jsonb) from public,anon,authenticated;
grant execute on function public.mm_console(jsonb) to service_role;
