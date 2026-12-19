-- Dedicated Supabase Free project. First enable Vault, pg_cron and pg_net.
-- Save mandarin_secret and mandarin_url in Vault before scheduling.
do $$
begin
  if not exists (select from vault.decrypted_secrets where name='mandarin_secret'
                 and length(decrypted_secret)>=32)
     or not exists (select from vault.decrypted_secrets where name='mandarin_url'
                 and decrypted_secret ~ '^https://[a-z0-9-]+[.]onrender[.]com/daily$') then
    raise exception 'missing or invalid vault settings';
  end if;
  if exists (select from storage.buckets where id='mandarin-private' and public) then
    raise exception 'private bucket required';
  end if;
end $$;
insert into storage.buckets (id,name,public,file_size_limit)
values ('mandarin-private','mandarin-private',false,16000000)
on conflict (id) do nothing;
-- Use the current owner-selected schedule. Reapplying must not bypass pause.
select cron.schedule('mandarin-daily','23 '||array_to_string(hours,',')||' * * *','select lesson_private.daily()')
from lesson_private.telegram where id;
