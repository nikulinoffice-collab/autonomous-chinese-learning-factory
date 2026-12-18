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
select cron.schedule('mandarin-daily','23 10,14,18 * * *',$job$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name='mandarin_url'),
    headers := jsonb_build_object('Authorization','Bearer '||
      (select decrypted_secret from vault.decrypted_secrets where name='mandarin_secret')),
    body := '{}'::jsonb, timeout_milliseconds := 120000)
  where (select count(*) from storage.objects where bucket_id='mandarin-private') < 30
    and not exists (select from storage.objects where bucket_id='mandarin-private'
        and (created_at at time zone 'America/New_York')::date >=
            (now() at time zone 'America/New_York')::date);
$job$);
