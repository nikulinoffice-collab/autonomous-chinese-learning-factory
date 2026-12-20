-- Rolling 24h factory budget only. Preserve reservations, throttling and zero-price routing.
create or replace function lesson_private.script_cap(p text)
returns integer language sql immutable set search_path = ''
as $$ select case when p = 'openrouter' then 40 else 7 end $$;

do $$
begin
  if lesson_private.script_cap('openrouter') <> 40
     or lesson_private.script_cap('zai') <> 7
     or lesson_private.script_cap('aura') <> 7 then
    raise exception 'Unexpected factory quota';
  end if;
end $$;
