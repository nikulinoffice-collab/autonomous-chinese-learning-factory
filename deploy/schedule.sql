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
  where exists(select from lesson_private.factory where cardinality(previews)>0
    or pending is not null or (jsonb_array_length(history)<30 and
      coalesce((history->-1->>'day')::date,date '1970-01-01') < (now() at time zone 'America/New_York')::date));
$job$);
