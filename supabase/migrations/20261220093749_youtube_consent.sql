-- Worker-only, write-only token storage. No token in status, archives or replies.
alter function public.mm12(jsonb) rename to mm12_before_youtube;
revoke all on function public.mm12_before_youtube(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare sid uuid; label text := 'mandarin_youtube_refresh';
begin
 if p->>'op'='youtube_link' then
   if coalesce(p->>'channel','') !~ '^UC[A-Za-z0-9_-]{22}$'
     or coalesce(length(p->>'refresh'),0) not between 16 and 8192 then
     raise exception 'invalid link';
   end if;
   select id into sid from vault.secrets where name=label;
   if sid is null then
     perform vault.create_secret(p->>'refresh',label,p->>'channel');
   else
     perform vault.update_secret(sid,p->>'refresh',label,p->>'channel');
   end if;
   return '{"ok":true}';
 end if;
 return public.mm12_before_youtube(p);
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
