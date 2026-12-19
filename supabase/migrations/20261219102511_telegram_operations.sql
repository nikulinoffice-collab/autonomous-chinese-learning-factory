update lesson_private.telegram set bot='MandarinMinutesFactoryBot',active=true where id;
create table lesson_private.tg_runs(request_id bigint primary key,at timestamptz not null default now(),manual boolean not null default false);
alter table lesson_private.tg_runs enable row level security;
revoke all on lesson_private.tg_runs from public,anon,authenticated;

create or replace function lesson_private.daily() returns bigint language plpgsql security definer set search_path='' as $$
declare req bigint;
begin
 select net.http_post(
 url:=(select decrypted_secret from vault.decrypted_secrets where name='mandarin_url'),
 headers:=jsonb_build_object('Authorization','Bearer '||(select decrypted_secret from vault.decrypted_secrets where name='mandarin_secret')),
 body:='{}'::jsonb,timeout_milliseconds:=120000) into req
 from lesson_private.factory f cross join lesson_private.telegram t
 where not t.paused and coalesce(f.expiry<=now(),true) and (cardinality(previews)>0 or pending is not null or
 (jsonb_array_length(history)<30 and coalesce((history->-1->>'day')::date,date '1970-01-01') < (now() at time zone 'America/New_York')::date));
 if req is not null then
 insert into lesson_private.tg_runs values(req,now(),exists(select from lesson_private.tg_commands where confirmed and cmd='retry' and at>now()-interval '3 minutes'));
 end if;
 return req;
end $$;

create function lesson_private.bot_tick() returns void language plpgsql security definer set search_path='' as $$
declare t lesson_private.telegram; f lesson_private.factory; n int; d date:=(now() at time zone 'America/New_York')::date;
begin
 select * into t from lesson_private.telegram;
 select * into f from lesson_private.factory;
 n:=jsonb_array_length(f.history);
 if not t.active then return;end if;
 if extract(isodow from now() at time zone 'UTC')=7 and extract(hour from now() at time zone 'UTC')=19 and t.weekly and t.owner is not null then
 insert into lesson_private.tg_events(kind,uniq) values('weekly','week-'||d) on conflict do nothing;
 end if;
 if (select coalesce(sum(units),0) from lesson_private.requests where provider='aura' and reserved_at>=date_trunc('day',now(),'UTC'))>=3060 then
 insert into lesson_private.tg_events(kind,uniq) values('quota','quota-'||((now() at time zone 'UTC')::date)) on conflict do nothing;
 end if;
 insert into lesson_private.tg_events(kind,n,uniq)
 select 'offline',n+1,'net-'||r.request_id from lesson_private.tg_runs r left join net._http_response h on r.request_id=h.id
 where r.at between now()-interval '1 hour' and now()-interval '4 minutes' and coalesce(h.status_code,0) not in (202,409)
 on conflict do nothing;
 if not t.paused and n<30 and coalesce(f.expiry<=now(),true) and coalesce((f.history->-1->>'day')::date,date '1970-01-01')<d
 and now()>=date_trunc('day',now(),'UTC')+make_interval(hours=>t.hours[3],mins=>28)
 and exists(select from lesson_private.tg_runs where at>=date_trunc('day',now(),'UTC')+make_interval(hours=>t.hours[3]))
 then insert into lesson_private.tg_events(kind,n,uniq) values('exhausted',n+1,'exhausted-'||d) on conflict do nothing;end if;
 if f.stage='verified' and exists(select from lesson_private.tg_events where kind like 'failed/%' and tg_events.n=jsonb_array_length(f.history) and created<f.changed) then
 insert into lesson_private.tg_events(kind,n,uniq) values('recovered',n,'recovered-'||n) on conflict do nothing;end if;
 if t.owner is not null and exists(select from lesson_private.tg_events where sent is null and due<=now() and attempts<8 and (kind not like 'failed/%' or t.notifications or kind like '%archive%') and (kind<>'weekly' or t.weekly)) then
 perform net.http_post(url:='https://fsklfmkpsyuvwiavsdmy.supabase.co/functions/v1/telegram-bot/tick',
 headers:=jsonb_build_object('content-type','application/json','x-admin',t.admin),body:='{}'::jsonb,timeout_milliseconds:=100000);
 end if;
end $$;
revoke all on function lesson_private.bot_tick() from public,anon,authenticated;

create function lesson_private.resources() returns jsonb language sql security definer set search_path='' as $$
 select jsonb_object_agg(provider,jsonb_build_object('enabled',enabled,'used',ct,'retry',greatest(cooldown,case when ct>=7 then oldest+interval '24 hours' end),'ready',enabled and ct<7 and cooldown<=now())) from (
 select l.provider,enabled,cooldown,count(r.id) ct,min(reserved_at) oldest from lesson_private.limits l left join lesson_private.requests r on r.provider=l.provider and r.reserved_at>now()-interval '24 hours'
 group by 1,2,3) x
$$;
revoke all on function lesson_private.resources() from public,anon,authenticated;
alter function public.mm12(jsonb) rename to mm12_checked;
revoke all on function public.mm12_checked(jsonb) from service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare ans jsonb; t lesson_private.telegram;
begin
 select * into t from lesson_private.telegram;
 if p->>'op'='claim' and t.paused then return '{"busy":true,"paused":true}';end if;
 ans:=public.mm12_checked(p);
 if p->>'op' in ('claim','status') then
 ans:=ans||jsonb_build_object('resources',lesson_private.resources(),'linked',t.owner is not null,'paused',t.paused);
 end if;
 return ans;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
select cron.schedule('mandarin-daily','23 10,14,18 * * *','select lesson_private.daily()');
select cron.schedule('mandarin-telegram','*/5 * * * *','select lesson_private.bot_tick()');
