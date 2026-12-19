create table lesson_private.telegram(
 id boolean primary key default true check(id),
 admin text not null default encode(extensions.gen_random_bytes(32),'hex'),
 hook text not null default encode(extensions.gen_random_bytes(32),'hex'),
 owner bigint, pairing bytea, expires timestamptz, paused boolean default false,
 notifications boolean default true, weekly boolean default true,
 hours int[] default '{10,14,18}', minute int default 23,
 installed timestamptz default now(), bot text, active boolean default false
);
insert into lesson_private.telegram default values;
alter table lesson_private.telegram enable row level security;
revoke all on lesson_private.telegram from public,anon,authenticated;
create function public.mm_bot_auth(k text, worker boolean) returns jsonb language sql security definer set search_path='' as $$
 select jsonb_build_object('owner',owner,'hook',case when worker then hook end,'bot',bot,'active',active)
 from lesson_private.telegram where (case when worker then admin else hook end)=k
$$;
revoke all on function public.mm_bot_auth(text,boolean) from public,anon,authenticated;
grant execute on function public.mm_bot_auth(text,boolean) to service_role;
