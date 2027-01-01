-- Owner preview and independent confirmed pause/resume; reuse the existing bot authentication.
create function public.mmshort22_media(uid bigint) returns jsonb language sql security definer set search_path='' as $$
 select jsonb_build_object('n',j.n,'state',j.state,'video',j.video,'sha',j.media_sha,
  'payload',case when j.media is not null then replace(encode(j.media,'base64'),chr(10),'') end,
  'duration',j.plan->'duration')
 from lesson_private.short22_jobs j
 where uid=(select owner from lesson_private.telegram where id and active)
 and j.state in ('verified','uploading','processing','scheduling','scheduled','published')
 order by j.n desc limit 1
$$;
revoke all on function public.mmshort22_media(bigint) from public,anon,authenticated;
grant execute on function public.mmshort22_media(bigint) to service_role;
do $$ declare src text:=pg_get_functiondef('public.mm_console_internal(jsonb)'::regprocedure);
begin
 if position($a$elsif c.cmd in ('pause_publish','resume_publish') then$a$ in src)=0
 or position($a$cmd in ('pause','resume','retry','pause_publish','resume_publish')$a$ in src)=0
 then raise exception 'console short command drift';end if;
 src:=replace(src,$a$elsif c.cmd in ('pause_publish','resume_publish') then$a$,
 $b$elsif c.cmd in ('pause_shorts','resume_shorts') then
   update lesson_private.short22_control set enabled=(c.cmd='resume_shorts') where id;
   return jsonb_build_object('result',case when c.cmd='pause_shorts' then
     'Очередь Shorts остановлена. Уже запланированные на YouTube выпуски не отменяются.'
     else 'Автономные Shorts включены. Основная фабрика не изменена.' end);
  elsif c.cmd in ('pause_publish','resume_publish') then$b$);
 src:=replace(src,$a$cmd in ('pause','resume','retry','pause_publish','resume_publish')$a$,
 $b$cmd in ('pause','resume','retry','pause_publish','resume_publish','pause_shorts','resume_shorts')$b$);
 execute src;
end $$;
create function lesson_private.short22_published_event() returns trigger language plpgsql security definer set search_path='' as $$
begin
 if new.state='published' and old.state is distinct from new.state and exists(select from lesson_private.telegram where id and active) then
  insert into lesson_private.tg_events(kind,n,uniq) values('short_published',new.n,'short22-published-'||new.n) on conflict(uniq) do nothing;
 end if;
 return new;
end $$;
revoke all on function lesson_private.short22_published_event() from public,anon,authenticated,service_role;
create trigger short22_public_notice after update of state on lesson_private.short22_jobs
 for each row execute function lesson_private.short22_published_event();
