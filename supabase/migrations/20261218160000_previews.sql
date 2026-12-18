-- Only the isolated preview bucket is subject to pruning.
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values ('mandarin-previews','mandarin-previews',false,16000000,array['video/mp4']);
create table lesson_private.previews (
 path text primary key check(path ~ '^(test|daily)/[0-9]{2}-[a-f0-9]{64}\.mp4$'),
 created_at timestamptz not null default now(), signed_path text not null,
 expires_at timestamptz not null default now()+interval '7 days'
);
alter table lesson_private.previews enable row level security;
revoke all on lesson_private.previews from public,anon,authenticated;
create function public.lesson_preview(action text, object_name text default null, signed_path text default null)
returns jsonb language plpgsql security definer set search_path='' as $$
begin
 if action='register' then
   if not exists(select 1 from storage.objects where bucket_id='mandarin-previews' and name=object_name)
      or not starts_with(signed_path,'/object/sign/mandarin-previews/'||object_name||'?token=')
      then raise exception 'unverified preview'; end if;
   insert into lesson_private.previews(path,signed_path) values(object_name,signed_path)
   on conflict (path) do update set signed_path=excluded.signed_path,expires_at=excluded.expires_at;
   return 'true'::jsonb;
 elsif action='prune' then
   delete from lesson_private.previews p where not exists(
     select 1 from storage.objects o where o.bucket_id='mandarin-previews' and o.name=p.path);
   return (select coalesce(jsonb_agg(name),'[]'::jsonb) from (
     select o.name,o.created_at,p.path,row_number() over(partition by split_part(o.name,'/',1),p.path is null order by o.created_at desc,o.name) as version
     from storage.objects o left join lesson_private.previews p on p.path=o.name
     where bucket_id='mandarin-previews' and o.name ~ '^(test|daily)/[0-9]{2}-[a-f0-9]{64}\.mp4$'
   ) files where (path is not null and version>3)
      or (path is null and created_at<now()-interval '1 day')
      or (name like 'test/%' and created_at<now()-interval '7 days'));
 end if;
 raise exception 'unknown operation';
end $$;
revoke execute on function public.lesson_preview(text,text,text) from public,anon,authenticated;
grant execute on function public.lesson_preview(text,text,text) to service_role;
do $$
begin
 perform vault.create_secret(encode(extensions.gen_random_bytes(32),'hex'),'mandarin_preview_cleanup');
 perform cron.schedule('mandarin-preview-retention','18 3 * * *',$job$
 select net.http_post(url:='https://PROJECT_REF.supabase.co/functions/v1/lesson-preview/prune',
 headers:=jsonb_build_object('Authorization','Bearer '||(select decrypted_secret from vault.decrypted_secrets where name='mandarin_preview_cleanup')),
 body:='{}'::jsonb,timeout_milliseconds:=30000);
 $job$);
end $$;
