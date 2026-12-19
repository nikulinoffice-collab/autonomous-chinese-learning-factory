create or replace function public.mm_console(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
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
   update lesson_private.tg_commands set confirmed=true where confirmation::text=substr(p->>'cmd',9) and not confirmed and at>now()-interval '3 minutes' returning * into c;
   if not found then return '{"result":"Подтверждение истекло"}';end if;
   if c.cmd in ('pause','resume') then
    update lesson_private.telegram set paused=c.cmd='pause' where id;
    return jsonb_build_object('result',case when c.cmd='pause' then 'Следующие запуски приостановлены. Активный выпуск продолжится.' else 'Расписание включено' end);
   elsif c.cmd='retry' then
    if f.stage not like 'failed/%' and f.pending is null and cardinality(f.previews)=0 then return '{"result":"Нет неудачного задания"}';end if;
    if exists(select from lesson_private.tg_commands where seq<>c.seq and tg_commands.cmd='retry' and confirmed and at>now()-interval '10 minutes') then return '{"result":"Повтор доступен через 10 минут"}';end if;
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
