create function public.mm_pair(uid bigint,code text) returns boolean language plpgsql security definer set search_path='' as $$
begin
 if uid<=0 or uid is null or length(code)<>48 then return false;end if;
 update lesson_private.telegram set owner=uid,pairing=null,expires=null
 where owner is null and expires>now() and pairing=extensions.digest(code,'sha256');
 return found;
end $$;
revoke all on function public.mm_pair(bigint,text) from public,anon,authenticated;
grant execute on function public.mm_pair(bigint,text) to service_role;
