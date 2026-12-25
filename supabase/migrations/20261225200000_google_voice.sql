-- The Chinese voice of written lessons comes from Google Cloud (owner's decision, December 25).
-- WaveNet is free up to 4 million characters a month, tags included. A lesson takes about 3 thousand.
-- The factory stops itself at 3 million in 30 days: rows older than that are deleted by lesson_quota,
-- and one more day (40 reservations of 4000) still fits below the free limit of a month with 31 days.
do $$
declare src text:=pg_get_functiondef('lesson_private.script_cap(text)'::regprocedure);
begin
 if position('when ''cloudflare'' then 4 ' in src)=0 or position('''google''' in src)>0 then raise exception 'cap drift';end if;
 execute replace(src,'when ''cloudflare'' then 4 ','when ''cloudflare'' then 4 when ''google'' then 40 ');
end $$;
insert into lesson_private.limits(provider,enabled) values ('google',true);
create function lesson_private.check_google_budget() returns trigger
language plpgsql set search_path='' as $$
begin
 if new.provider='google' and (select coalesce(sum(units),0) from lesson_private.requests
  where provider='google' and reserved_at>now()-interval '30 days') + new.units > 3000000 then
    raise exception 'monthly voice budget';
 end if;
 return new;
end $$;
revoke all on function lesson_private.check_google_budget() from public,anon,authenticated;
create trigger check_google_budget before insert on lesson_private.requests
for each row execute function lesson_private.check_google_budget();
