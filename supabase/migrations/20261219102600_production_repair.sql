-- An acoustic mismatch may invalidate only the matching draft. Retain the old
-- approval for a constrained rewrite. Never change a staged release.
alter table lesson_private.factory add column correction jsonb;
alter function public.mm12(jsonb) rename to mm12_resources;
revoke all on function public.mm12_resources(jsonb) from service_role;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare ans jsonb; f lesson_private.factory; a text:=p->>'op';
begin
 if a='timing' then
 select * into strict f from lesson_private.factory where id for update;
 if f.owner is null or f.owner is distinct from (p->>'token')::uuid or f.expiry<=now()
 or f.pending is not null or f.draft is null or coalesce((f.correction->>'attempt')::int,0)>=2
 or not coalesce(p->>'issue' ~ '^section (overflow|underfill) (1[01]|[0-9]) -?[0-9]+$',false)
 then raise exception 'invalid timing repair'; end if;
 update lesson_private.factory set correction=jsonb_build_object('issue',p->>'issue','prior',draft->'body','attempt',coalesce((correction->>'attempt')::int,0)+1),draft=null where id;
 return '{"ok":true}';
 end if;
 ans:=public.mm12_resources(p);
 if a='claim' and ans ? 'token' then
   ans:=ans||jsonb_build_object('correction',(select correction from lesson_private.factory where id));
 elsif a='verify' then update lesson_private.factory set correction=null where id;
 end if;
 return ans;
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
create view lesson_private.trial_days with(security_invoker=true) as
 with days as (select ((now() at time zone 'America/New_York')::date-i) as d from generate_series(0,6) i),
 releases as (select (v->>'day')::date as d,idx as n,v->'record' as record
 from lesson_private.factory cross join lateral jsonb_array_elements(history) with ordinality h(v,idx))
 select d,n,record->>'topic' as topic,jsonb_array_length(record->'introduced') as introduced,
 jsonb_array_length(record->'active') as active,record->>'turns' as turns,
 (select count(*) from lesson_private.tg_events e where e.kind='run' and (e.created at time zone 'America/New_York')::date=d) as runs,
 (select count(*) from lesson_private.tg_events e where e.kind like 'failed/%' and (e.created at time zone 'America/New_York')::date=d) as failures,
 (select count(*) from lesson_private.tg_commands c where confirmed and (c.at at time zone 'America/New_York')::date=d) as interventions,
 exists(select from lesson_private.tg_events e where e.kind='video' and e.n=releases.n and e.sent is not null) as delivered
 from days left join releases using(d) order by d desc;
revoke all on lesson_private.trial_days from public,anon,authenticated;
