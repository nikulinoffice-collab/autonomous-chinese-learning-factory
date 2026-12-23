-- Isolated rollback fixture only.
do $$
declare r jsonb; c jsonb;
begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.telegram set paused=false;
 update lesson_private.factory set stage='failed/timing_limit/ValueError',changed=now()-interval '1 hour',correction=null,
  draft='{"approved":true,"body":{"scene":"x"},"marks":{"不是我的":"不是，我的"}}';
 r:=public.mm12('{"op":"claim","protocol":17}');
 perform public.mm12(jsonb_build_object('op','stage','token',r->>'token','value','timing'));
 perform public.mm12(jsonb_build_object('op','timing','token',r->>'token','issue','section overflow 4 -20'));
 select correction into c from lesson_private.factory;
 if c->'marks' is distinct from '{"不是我的":"不是，我的"}'::jsonb or c#>>'{prior,scene}' is distinct from 'x'
  or c->>'attempt' is distinct from '1' or c->>'issue' is distinct from 'section overflow 4 -20' then raise exception 'lost pauses %',c;end if;
 if exists(select from lesson_private.factory where draft is not null) then raise exception 'draft kept';end if;
 perform public.mm12(jsonb_build_object('op','release','token',r->>'token'));
 -- The next run gets them back.
 update lesson_private.factory set changed=now()-interval '1 hour',stage='failed/timing/ValueError';
 r:=public.mm12('{"op":"claim","protocol":17}');
 if r#>'{correction,marks}' is distinct from c->'marks' then raise exception 'claim without pauses %',r->'correction';end if;
 -- A lesson approved before the pauses were kept.
 update lesson_private.factory set draft='{"approved":true,"body":{"scene":"x"}}';
 perform public.mm12(jsonb_build_object('op','timing','token',r->>'token','issue','section overflow 4 -20'));
 if (select correction#>>'{marks}' from lesson_private.factory) is not null then raise exception 'invented pauses';end if;
end $$;
select 2315 as success;
