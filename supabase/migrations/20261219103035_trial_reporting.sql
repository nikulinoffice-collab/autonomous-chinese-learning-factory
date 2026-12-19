-- First complete New York week after rollout. Keep evidence separate from content.
create table lesson_private.trial_results(
 day date primary key, snapshot jsonb not null, measured timestamptz not null default now());
alter table lesson_private.trial_results enable row level security;
revoke all on lesson_private.trial_results from public,anon,authenticated;
create function lesson_private.capture_day() returns void language plpgsql security definer set search_path='' as $$
declare yesterday date:=(now() at time zone 'America/New_York')::date-1; firstday date;
begin
 select (installed at time zone 'America/New_York')::date+1 into firstday from lesson_private.telegram;
 insert into lesson_private.trial_results(day,snapshot)
 select d,to_jsonb(v)||jsonb_build_object(
   'qa',coalesce(v.turns::int>=20 and v.introduced between 6 and 8 and
    (f.history->(v.n::int-1)->'record'->'voices')='["orpheus","luna","zm_yunxi"]'::jsonb,false),
   'archive_bytes',(select sum((metadata->>'size')::bigint) from storage.objects where bucket_id='mandarin-private'),
   'reservations',(select count(*) from lesson_private.requests where (reserved_at at time zone 'America/New_York')::date=d))
 from lesson_private.trial_days v cross join lesson_private.factory f where d between firstday and yesterday
 on conflict(day) do nothing;
 if yesterday>=firstday+6 and (yesterday-firstday)%7=6 then
 insert into lesson_private.tg_events(kind,uniq) values('trial','trial-'||yesterday) on conflict do nothing;
 end if;
end $$;
revoke all on function lesson_private.capture_day() from public,anon,authenticated;
-- The view includes today and six previous days. Run daily to freeze each completed day.
select cron.schedule('mandarin-acceptance','12 6 * * *','select lesson_private.capture_day()');
alter function public.mm_console(jsonb) rename to mm_console_internal;
revoke all on function public.mm_console_internal(jsonb) from service_role;
create function public.mm_console(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare result jsonb;
begin
 result:=public.mm_console_internal(p);
 if p->>'op'='command' and p->>'cmd' like 'cancel:%' and not result ? 'duplicate' then
 update lesson_private.tg_commands set confirmation=null where not confirmed and confirmation::text=substr(p->>'cmd',8);
 return '{"result":"Отменено"}';
 end if;
 if result ? 'history' then
 result:=result||jsonb_build_object('trial',(select jsonb_agg(snapshot order by day) from
 (select day,snapshot from lesson_private.trial_results order by day desc limit 7) d));
 end if;
 return result;
end $$;
revoke all on function public.mm_console(jsonb) from public,anon,authenticated;
grant execute on function public.mm_console(jsonb) to service_role;
