-- The private implementation keeps the lease and all writes in this transaction.
alter function public.mm12(jsonb) set schema lesson_private;
revoke all on function lesson_private.mm12(jsonb) from service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer
set search_path='' as $$
declare answer jsonb; f lesson_private.factory;
begin
 if p->>'op'='claim' then
   select * into strict f from lesson_private.factory where id for update;
   if exists(select from jsonb_array_elements(f.history) with ordinality h(entry,i)
      left join storage.objects o on o.bucket_id='mandarin-private' and o.name=lpad(i::text,2,'0')||'.zip'
      where o.id is null or o.version is distinct from h.entry->>'version') then
     update lesson_private.factory set stage='failed/archive_changed',changed=now() where id;
     return '{"busy":true,"hold":true}';
   end if;
 end if;
 answer:=lesson_private.mm12(p);
 if p->>'op'='stage' and p->>'value'='staging' and
   (select pending is null from lesson_private.factory where id) then
    delete from lesson_private.parts where key like 'zip-%';
 end if;
 return answer;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
