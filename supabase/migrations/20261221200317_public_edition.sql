-- Private snapshots. Applying this migration alone does not publish or reset anything.
create table lesson_private.pilot18 (
 id boolean primary key check(id), saved_at timestamptz not null default now(),
 factory jsonb not null, publisher jsonb not null, releases jsonb not null,
 last_event bigint not null
);
alter table lesson_private.pilot18 enable row level security;
revoke all on lesson_private.pilot18 from public, anon, authenticated, service_role;
create function public.mm18_edition() returns text language sql stable security definer set search_path='' as $$
 select case when exists(select from lesson_private.pilot18) then 'step18' else 'pilot' end
$$;
revoke all on function public.mm18_edition() from public,anon,authenticated;
grant execute on function public.mm18_edition() to service_role;
create function lesson_private.release18_guard() returns trigger language plpgsql security definer set search_path='' as $$
declare t jsonb;
begin
 if public.mm18_edition()='pilot' then return new; end if;
 t:=(new.backup->>'teaching.json')::jsonb;
 if not coalesce(new.entry->>'edition'='step18' and new.sha=new.entry->>'sha'
    and (t->>'lesson')::int=new.n and (t->>'seconds')::int=600
    and (t->>'echo_pairs')::int=10+jsonb_array_length(t->'introduced')
    and (t#>>'{course,step}')::int=new.n-1 and t#>>'{course,reviewed}'='true'
    and new.backup ?& array['draft','checksum','lesson.srt','review.json','script.json','standard']
    and new.backup#>>'{draft,trace,-1}' like 'reviewed by %',false)
    or exists(select from lesson_private.pilot18 p cross join lateral jsonb_array_elements(p.factory->'history') h where h->>'sha'=new.sha)
    or (new.n>1 and not exists(select from lesson_private.outbox where n=new.n-1 and entry->>'edition'='step18'))
 then raise exception 'unverified edition or missing predecessor';end if;
 return new;
end $$;
revoke all on function lesson_private.release18_guard() from public,anon,authenticated;
create trigger release18_guard before insert on lesson_private.outbox for each row execute function lesson_private.release18_guard();
