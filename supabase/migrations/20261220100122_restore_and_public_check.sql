-- Restore uses a separate test preview, never mutates course history.
alter table lesson_private.outbox add column restore text default 'idle';
alter table lesson_private.outbox add column restore_at timestamptz;
alter table lesson_private.outbox add column checked_public timestamptz;
create function public.mm14_restore(uid bigint, lesson int) returns jsonb language plpgsql security definer set search_path='' as $$
declare obj text;
begin
 if uid is null or uid is distinct from (select owner from lesson_private.telegram where id) then raise exception 'owner'; end if;
 select signed_path into obj from lesson_private.previews where path like 'test/'||lpad(lesson::text,greatest(length(lesson::text),2),'0')||'-%' and expires_at>now()
 and created_at>=(select restore_at from lesson_private.outbox where n=lesson and restore='ready')
 order by created_at desc limit 1;
 return jsonb_build_object('path',obj,'state',(select restore from lesson_private.outbox where n=lesson));
end $$;
revoke all on function public.mm14_restore(bigint,int) from public,anon,authenticated;
grant execute on function public.mm14_restore(bigint,int) to service_role;

do $$
declare src text:=pg_get_functiondef('public.mm_console_internal(jsonb)'::regprocedure);
begin
 src:=replace(src,$a$if c.cmd in ('pause_publish','resume_publish') then$a$,$b$if c.cmd ~ '^rebuild:[1-9][0-9]{0,7}$' then
 update lesson_private.outbox set restore='requested',restore_at=now() where n=split_part(c.cmd,':',2)::int and backup ? 'draft'
 and not exists(select from lesson_private.outbox where restore in ('requested','running'));
 if not found then return '{"result":"Нет резервных данных или уже есть запрос"}';end if;
 return '{"result":"Восстановление поставлено в очередь. Проверяйте /restore с номером."}';
 elsif c.cmd in ('pause_publish','resume_publish') then$b$);
 src:=replace(src,$a$elsif cmd in ('pause','resume','retry','pause_publish'$a$,$b$elsif cmd ~ '^rebuild:[1-9][0-9]{0,7}$' or cmd in ('pause','resume','retry','pause_publish'$b$);
 if position('rebuild:' in src)=0 then raise exception 'console';end if;
 execute src;
end $$;

alter function public.mm12(jsonb) rename to mm14_reserve;
revoke all on function public.mm14_reserve(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare r jsonb; q lesson_private.outbox; s lesson_private.publisher; a text:=p->>'op';
begin
 if a in ('restore_start','restore_finish','public_check') then
  select * into strict s from lesson_private.publisher where id for update;
  if s.lease is null or s.lease is distinct from (p->>'lease')::uuid or s.expiry<=now() then raise exception 'lease';end if;
  if a='restore_start' then
   update lesson_private.outbox set restore='running' where restore='requested' returning * into q;
   if not found then return '{}'; end if;
   update lesson_private.publisher set expiry=now()+interval '80 minutes' where id;
   return jsonb_build_object('n',q.n,'backup',q.backup);
  elsif a='restore_finish' then
   update lesson_private.outbox set restore=case when p->>'success'='true' then 'ready' else 'failed' end
     where n=(p->>'n')::int and restore='running';
  else
   update lesson_private.outbox set checked_public=now() where n=(p->>'n')::int and video=p->>'video'
    and state='published' and published<now()-interval '7 days' and backup ? 'draft';
  end if;
  return '{"ok":true}';
 end if;
 r:=public.mm14_reserve(p);
 if a='yt_claim' and r ? 'lease' then
   update lesson_private.outbox set restore='failed' where restore='running';
   select * into q from lesson_private.outbox where state='published' and published<now()-interval '7 days'
    and backup ? 'draft' and coalesce(checked_public<now()-interval '7 days',true) order by checked_public nulls first,n limit 1;
   if found then r:=r||jsonb_build_object('audit',jsonb_build_object('n',q.n,'video',q.video,'backup',q.backup)); end if;
 end if;
 return r;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
do $$
declare src text:=pg_get_functiondef('lesson_private.distribute()'::regprocedure);
begin
 execute replace(src,'checked is null or','exists(select from lesson_private.outbox where restore in (''requested'',''running'')) or checked is null or');
end $$;
