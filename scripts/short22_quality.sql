-- Preserve the superseded private upload; only replace after remote cancellation is verified.
alter table lesson_private.short22_jobs add column replace_requested boolean not null default false;
create table lesson_private.short22_superseded(
 video text primary key check(video ~ '^[A-Za-z0-9_-]{11}$'), n int not null, source_sha text not null,
 original_plan jsonb not null, media_sha text, cancelled_at timestamptz not null default now()
);
alter table lesson_private.short22_superseded enable row level security;
revoke all on lesson_private.short22_superseded from public,anon,authenticated,service_role;
do $$ declare src text:=pg_get_functiondef('public.mm12(jsonb)'::regprocedure);
begin
 if position($a$'short22_save','short22_metric')$a$ in src)=0 or position($a$if a='short22_guard' then$a$ in src)=0 then
   raise exception 'short revision contract drift';end if;
 src:=replace(src,$a$'short22_save','short22_metric')$a$,$b$'short22_save','short22_metric','short22_replace')$b$);
 src:=replace(src,$a$if a='short22_guard' then$a$,$b$if a='short22_replace' then
   if not j.replace_requested or j.state<>'scheduled' or j.video is distinct from p->>'video'
      or p->>'remote_private' is distinct from 'true' or p->>'remote_unscheduled' is distinct from 'true'
      or j.video is null or j.plan is null then return '{"ok":false}'::jsonb;end if;
   insert into lesson_private.short22_superseded(video,n,source_sha,original_plan,media_sha)
     values(j.video,j.n,j.source_sha,j.plan,j.media_sha) on conflict(video) do nothing;
   update lesson_private.short22_jobs set replace_requested=false,state='queued',plan=null,media=null,media_sha=null,
     session=null,video=null,slot=null,at=null,attempts=0,error=null,retry=now(),changed=now() where n=j.n;
   update lesson_private.short22_control set last_error=null where id;
   return '{"ok":true}'::jsonb;
 end if;
 if a='short22_guard' then$b$);
 -- A failed cancellation must not be terminally held, since the original remote
 -- schedule may still be active. A normal worker cannot finalize a superseded job.
 src:=replace(src,$a$valid:=case j.state$a$,$b$if j.replace_requested then return '{"ok":false}'::jsonb;end if;
 valid:=case j.state$b$);
 execute src;
end $$;
