-- Optional bounded reserve. Factory row lock serializes admission.
alter table lesson_private.publisher add column buffer boolean not null default false;
create function lesson_private.can_buffer() returns boolean language sql stable security definer set search_path='' as $$
 select buffer and mode='scheduled' and not paused and failure is null and checked>now()-interval '26 hours'
 and (select count(*) from lesson_private.outbox where state not in ('published','removed','archived'))<3
 from lesson_private.publisher where id
$$;
revoke all on function lesson_private.can_buffer() from public,anon,authenticated;
do $$
declare src text;
begin
 src:=pg_get_functiondef('lesson_private.mm12(jsonb)'::regprocedure);
 if length(src)-length(replace(src,'lastday>=d',''))<>20 then raise exception 'daily guard drift'; end if;
 execute replace(src,'lastday>=d','(lastday>d or (lastday=d and not lesson_private.can_buffer()))');
 src:=pg_get_functiondef('lesson_private.daily()'::regprocedure);
 if position('cardinality(previews)>0' in src)=0 then raise exception 'dispatch drift';end if;
 execute replace(src,'cardinality(previews)>0','lesson_private.can_buffer() or cardinality(previews)>0');
end $$;
-- Preserve the approved draft and its exact review set even after ZIP removal.
alter function public.mm12(jsonb) rename to mm14_worker;
revoke all on function public.mm14_worker(jsonb) from public,anon,authenticated,service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare r jsonb; a text:=p->>'op'; f lesson_private.factory;
begin
 if a='verify' then
  select * into strict f from lesson_private.factory where id for update;
  if f.pending is not null and f.draft is not null and jsonb_typeof(p->'backup')='object' then
   p:=jsonb_set(p,'{backup,draft}',f.draft);
  end if;
 end if;
 if a='claim' and exists(select from lesson_private.publisher where buffer and mode='scheduled' and not paused)
 and (select count(*) from lesson_private.outbox where state not in ('published','removed','archived'))>=3
 and (select pending is null and cardinality(previews)=0 from lesson_private.factory where id)
 then return '{"busy":true,"buffer_full":true}';end if;
 r:=public.mm14_worker(p);
 if a='claim' and r ? 'token' then
  r:=r||jsonb_build_object('buffer',lesson_private.can_buffer());
 end if;
 return r;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
