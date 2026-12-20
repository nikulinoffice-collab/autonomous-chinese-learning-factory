-- One policy for initial dispatch, admission, refill and retry.
-- Budget for ALL Storage objects. Administrative ceiling, not a provider quota.
alter table lesson_private.factory add column storage_budget bigint not null default 900000000 check(storage_budget>=32000000);
create table lesson_private.step16_snapshot(
 n int primary key, saved_at timestamptz not null default now(), latest jsonb not null, previous jsonb);
alter table lesson_private.step16_snapshot enable row level security;
revoke all on lesson_private.step16_snapshot from public,anon,authenticated;
lock table lesson_private.factory in share row exclusive mode;
do $$
begin
 if exists(select from lesson_private.factory where expiry>now() or draft is not null or pending is not null)
 then raise exception 'wait for safe boundary';end if;
end $$;
insert into lesson_private.step16_snapshot(n,latest,previous)
select n,latest,previous from lesson_private.script_work;
create function lesson_private.open_release(s text) returns boolean language sql immutable set search_path='' as $$
 select s in ('queued','uploading','processing','ready','scheduling','scheduled')
$$;
create function lesson_private.admission16() returns jsonb language plpgsql stable security definer set search_path='' as $$
declare f lesson_private.factory; pub lesson_private.publisher; t lesson_private.telegram;
 used_bytes bigint; open_count int; cap int; reason text; refill boolean; can_start boolean;
 state jsonb; res jsonb; remain int; required int; wait_until timestamptz; due_at timestamptz;
 today date:=(now() at time zone 'America/New_York')::date; units int; has_review boolean;
begin
 select * into strict f from lesson_private.factory where id;
 select * into strict pub from lesson_private.publisher where id;
 select * into strict t from lesson_private.telegram where id;
 select latest->'data' into state from lesson_private.script_work where n=jsonb_array_length(f.history)+1;
 select count(*) into open_count from lesson_private.outbox o where lesson_private.open_release(o.state);
 select coalesce(sum(coalesce((metadata->>'size')::bigint,16000000)),0) into used_bytes from storage.objects;
 select coalesce(sum(requests.units),0) into units from lesson_private.requests where provider='aura' and reserved_at>=date_trunc('day',now(),'UTC');
 cap:=case when pub.mode='off' then null when pub.mode='scheduled' and pub.buffer then 3 else 5 end;
 can_start:=used_bytes+32000000<=f.storage_budget and (cap is null or open_count<cap);
 refill:=coalesce(can_start and pub.buffer and pub.mode='scheduled' and not pub.paused and pub.failure is null
    and pub.checked>now()-interval '26 hours' and units+coalesce((f.history->-1->'record'->>'english_characters')::int,3400)<=3400,false);
 res:=lesson_private.resources();
 required:=case state->>'next' when 'review' then 1 when 'grammar' then 2 when 'dialog2' then 3
  when 'dialog1' then case when state->>'dialogue_ok'='1' then 3 else 4 end when 'dialogs' then 4 else 5 end;
 select coalesce(sum((value->>'cap')::int-(value->>'used')::int) filter(where (value->>'ready')::boolean),0),
 min((value->>'retry')::timestamptz) filter(where (value->>'retry')::timestamptz>now())
 into remain,wait_until from jsonb_each(res) where key in ('openrouter','groq','zai') and (value->>'enabled')::boolean;
 select greatest(max(at)+interval '10 minutes',
   case when count(*) filter(where at>now()-interval '1 hour')>=3 then
     min(at) filter(where at>now()-interval '1 hour')+interval '1 hour' end)
   into due_at from lesson_private.tg_runs;
 due_at:=greatest(due_at,f.changed+interval '5 minutes',to_timestamp((state->>'retry_at')::bigint));
 has_review:=coalesce(state->>'stage'='CP08' and state->>'verdict'='PASS',false);
 if t.paused then reason:='paused';
 elsif f.expiry>now() then reason:='busy';
 elsif f.pending is not null then reason:='pending';
 elsif cardinality(f.previews)>0 then reason:='preview';
 elsif used_bytes+32000000>f.storage_budget then reason:='storage';
 elsif not can_start then reason:='buffer_full';
 elsif (f.history->-1->>'day')::date>=today and not refill then reason:='daily_done';
 elsif f.draft is not null and f.stage like 'failed/aura/%' and
   (units>=3400 or not (res#>>'{aura,ready}')::boolean) then
   reason:='aura';due_at:=greatest(due_at,(res#>>'{aura,retry}')::timestamptz,
    case when units>=3400 then date_trunc('day',now(),'UTC')+interval '1 day' end);
 elsif f.draft is null and not has_review and remain<required then
   reason:='reserve_review';due_at:=greatest(due_at,wait_until);
 elsif to_timestamp((state->>'retry_at')::bigint)>now() then reason:='backoff';
 elsif due_at>now() then reason:='interval';
 else reason:='ready';end if;
 return jsonb_build_object('reason',reason,'capacity',can_start,'refill',refill,'open',open_count,'cap',cap,
 'bytes',used_bytes,'storage_budget',f.storage_budget,'remaining',remain,'required',required,
 'last_wait',state->>'wait_reason','next',state->>'next','cost',state->'cost',
 'resume',case when due_at>now() and reason not in ('paused','storage','buffer_full','daily_done','busy') then due_at end);
end $$;
revoke all on function lesson_private.open_release(text),lesson_private.admission16() from public,anon,authenticated;
create or replace function lesson_private.can_buffer() returns boolean language sql stable security definer set search_path='' as $$
 select (lesson_private.admission16()->>'refill')::boolean
$$;
-- Off-mode releases retain backup/restore metadata but never enter the publishing queue.
create function lesson_private.private_release16() returns trigger language plpgsql security definer set search_path='' as $$
begin
 if new.state='queued' and (select mode='off' from lesson_private.publisher where id) then new.state:='archived'; end if;
 return new;
end $$;
revoke all on function lesson_private.private_release16() from public,anon,authenticated;
create trigger archive_only16 before insert on lesson_private.outbox for each row execute function lesson_private.private_release16();
-- Replace only known predecessor functions. No broadening of grants or caller privileges.
do $$
declare src text; r record; original text;
begin
 for r in select * from (values
 ('public.mm14_reserve(jsonb)','a3063d7b38e5243e7fd8a23179b1ee3d'),
 ('public.mm12(jsonb)','4fdc8bec3a1ad878777abc6ee941f72b'),
 ('public.mm14_worker(jsonb)','d2dfcf52432b7088f48f26d6c1e48749'),
 ('public.mm14_panel(bigint)','390069ce16f60fa0a314d08af2e4bcaf'),
 ('lesson_private.distribute()','')
 ) as p(sig,expected) loop
 select pg_get_functiondef(oid),md5(prosrc) into src,original from pg_proc where oid=r.sig::regprocedure;
 if r.expected<>'' and r.expected<>original then raise exception 'unexpected predecessor %',r.sig;end if;
 if r.sig='public.mm14_reserve(jsonb)' then
   src:=overlay(src placing '' from strpos(src,' if a=''claim'' and exists') for strpos(src,' r:=public.mm14_worker')-strpos(src,' if a=''claim'' and exists'));
 elsif r.sig='public.mm12(jsonb)' then
   src:=replace(src,$a$(select count(*) from lesson_private.outbox where state not in ('published','removed','archived','private_done'))>=5$a$,
   $b$not (lesson_private.admission16()->>'capacity')::boolean$b$);
   src:=replace(src,$a$return '{"busy":true,"buffer_full":true}';$a$,$b$return jsonb_build_object('busy',true,'buffer_full',true,'gate',lesson_private.admission16());$b$);
   src:=replace(src,$a$'work152',case$a$,$b$'step16',true,'gate',lesson_private.admission16(),'work152',case$b$);
   src:=replace(src,'lesson_private.production_status()','(lesson_private.production_status() || jsonb_build_object(''gate'',lesson_private.admission16()))');
 else
   src:=replace(src,$a$state not in ('published','removed','archived','private_done')$a$,'lesson_private.open_release(state)');
   src:=replace(src,$a$state not in ('published','private_done','removed','archived')$a$,'lesson_private.open_release(state)');
   src:=replace(src,$a$state not in ('published','archived','removed')$a$,'lesson_private.open_release(state)');
 end if;
 if src=pg_get_functiondef(r.sig::regprocedure) then raise exception 'no match %',r.sig;end if;
 execute src;
 end loop;
end $$;
create or replace function lesson_private.daily() returns bigint language plpgsql security definer set search_path='' as $$
declare g jsonb; req bigint;
begin
 perform 1 from lesson_private.factory where id for update;
 g:=lesson_private.admission16();
 if g->>'reason' not in ('ready','interval','pending','preview') then return null;end if;
 select net.http_post(url:=(select decrypted_secret from vault.decrypted_secrets where name='mandarin_url'),
 headers:=jsonb_build_object('Authorization','Bearer '||(select decrypted_secret from vault.decrypted_secrets where name='mandarin_secret')),
 body:='{}'::jsonb,timeout_milliseconds:=120000) into req;
 if req is not null then
 insert into lesson_private.tg_runs values(req,now(),exists(select from lesson_private.tg_commands where confirmed and cmd='retry' and at>now()-interval '3 minutes'));
 end if;
 return req;
end $$;
create or replace function lesson_private.retry_script() returns void language plpgsql security definer set search_path='' as $$
declare f lesson_private.factory; g jsonb; issued bigint;
begin
 select * into strict f from lesson_private.factory where id for update;
 g:=lesson_private.admission16();
 if g->>'reason' not in ('ready','pending','preview') or (g->>'resume')::timestamptz>now() then return;end if;
 if not coalesce((f.stage='verified' and (g->>'refill')::boolean)
 or f.pending is not null or cardinality(f.previews)>0
 or (f.draft is not null and (f.stage like 'failed/aura/%' or f.stage like 'failed/yunxi/%'))
 or f.stage='failed/script/wait_capacity/review capacity'
 or (f.stage like 'failed/timing/%' and f.correction is not null and f.draft is null)
 or (f.owner is not null and f.expiry<=now()) or f.stage='script/resume_queued',false) then return;end if;
 issued:=lesson_private.daily();
 if issued is not null then update lesson_private.factory set stage='script/resume_queued',changed=now() where id;end if;
end $$;
