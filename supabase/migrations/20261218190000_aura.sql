-- Reserve the full deduplicated batch under the row lock in lesson_quota.
insert into lesson_private.limits(provider,enabled) values ('aura',true);
create function lesson_private.check_aura_budget() returns trigger
language plpgsql set search_path='' as $$
begin
 if new.provider='aura' and (select coalesce(sum(units),0) from lesson_private.requests
 where provider='aura' and reserved_at>=date_trunc('day',now(),'UTC')) + new.units > 3400 then
    raise exception 'daily voice budget';
 end if;
 return new;
end $$;
create trigger check_aura_budget before insert on lesson_private.requests
for each row execute function lesson_private.check_aura_budget();
