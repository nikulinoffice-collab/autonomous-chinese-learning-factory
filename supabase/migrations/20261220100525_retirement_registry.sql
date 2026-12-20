-- No deletion without a separate owner decision in the private configuration.
alter table lesson_private.publisher add column retention_enabled boolean not null default false;
alter table lesson_private.outbox add column removing_at timestamptz;
alter table lesson_private.outbox add column removed_at timestamptz;

create function public.mm14_retire() returns text language plpgsql security definer set search_path='' as $$
declare q lesson_private.outbox; f lesson_private.factory; path text;
begin
 if not exists(select from lesson_private.publisher where id and retention_enabled and mode='scheduled' and not paused and failure is null) then return null;end if;
 select * into strict f from lesson_private.factory where id for update;
 if f.expiry>now() or f.pending is not null then return null;end if;
 select * into q from lesson_private.outbox o where o.state='published' and o.removed_at is null
 and o.n>1 and o.published<now()-interval '7 days' and o.checked_public>now()-interval '5 minutes'
 and o.restore not in ('requested','running') and not(o.n=any(f.previews))
 and o.sha=f.history->(o.n-1)->>'sha' and o.backup ?& array['draft','selected','script.json','teaching.json','lesson.srt','standard','checksum']
 and exists(select from lesson_private.tg_events where kind='video' and n=o.n and sent is not null)
 and (o.removing_at is null or o.removing_at<now()-interval '10 minutes')
 order by o.n limit 1 for update;
 if not found then return null;end if;
 path:=lpad(q.n::text,greatest(2,length(q.n::text)),'0')||'.zip';
 if not exists(select from storage.objects where bucket_id='mandarin-private' and name=path and version=q.entry->>'version') then return null;end if;
 update lesson_private.outbox set removing_at=now() where n=q.n;
 return path;
end $$;
revoke all on function public.mm14_retire() from public,anon,authenticated;
grant execute on function public.mm14_retire() to service_role;

-- On the next claim, reconcile only a recorded deletion intent against actual absence.
do $migration$
declare src text:=pg_get_functiondef('public.mm12_checked(jsonb)'::regprocedure);
begin
 src:=replace(src,'if exists(select from jsonb_array_elements(f.history)', $sql$
   update lesson_private.outbox q set removed_at=now() where removing_at is not null and removed_at is null
    and not exists(select from storage.objects where bucket_id='mandarin-private'
      and name=lpad(q.n::text,greatest(2,length(q.n::text)),'0')||'.zip');
   if exists(select from lesson_private.outbox where removing_at>now()-interval '10 minutes' and removed_at is null)
     then return '{"busy":true}';end if;
   if exists(select from jsonb_array_elements(f.history)$sql$);
 src:=replace(src,'where o.id is null or o.version is distinct from h.entry->>''version''',
 $sql$where (o.id is null or o.version is distinct from h.entry->>'version')
 and not (o.id is null and exists(select from lesson_private.outbox q where q.n=i and q.removed_at is not null
 and q.sha=h.entry->>'sha' and q.state='published' and q.backup ? 'draft'))$sql$);
 src:=replace(src,'return answer;', $sql$
 if p->>'op'='claim' and answer ? 'token' then
   answer:=answer||jsonb_build_object('retired',coalesce((select jsonb_agg(n) from lesson_private.outbox where removed_at is not null),'[]'::jsonb));
 end if;
 return answer;$sql$);
 if position('q.sha=h.entry' in src)=0 or position('set removed_at' in src)=0 or position('retired' in src)=0 then raise exception 'guard drift'; end if;
 execute src;
end $migration$;
