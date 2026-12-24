-- memory.withdraw(): an approval by a reviewer that proves nothing is taken back, and the same text is
-- reviewed and approved again under the same lease. No migration is needed for it.
do $$
declare r jsonb; t text; work jsonb;
begin
 if exists(select from storage.objects) or exists(select from vault.secrets) then raise exception 'test DB only';end if;
 update lesson_private.telegram set paused=false;
 work:=jsonb_build_object('hash',repeat('a',64),'data','{"stage":"CP08","verdict":"PASS","reviewer":"weak","version":"v","body":{"scene":"x"},
  "owners":{"words":["a"],"dialogs":["a"],"grammar":["a"]}}'::jsonb);
 update lesson_private.factory set stage='failed/aura/ValueError',changed=now()-interval '1 hour',correction=null,
  draft='{"version":"v","plan":{"policy":152},"body":{"scene":"x"},"trace":["reviewed by weak"]}';
 insert into lesson_private.script_work(n,latest) values(1,work) on conflict(n) do update set latest=excluded.latest,previous=null;
 r:=public.mm12('{"op":"claim","protocol":17}'); t:=r->>'token';
 if jsonb_array_length(r->'work152')<>1 then raise exception 'no working copy %',r->'work152';end if;
 begin
  perform public.mm12(jsonb_build_object('op','checkpoint152','token',t,'number',1,'value',work));
  raise exception 'a draft was open for changes';
 exception when others then if sqlerrm<>'invalid working copy' then raise;end if;end;
 perform public.mm12(jsonb_build_object('op','timing','token',t,'issue','section overflow 0 -1'));
 work:=jsonb_set(jsonb_set(work,'{data,reviewer}','"real"'),'{hash}',to_jsonb(repeat('b',64)));
 perform public.mm12(jsonb_build_object('op','checkpoint152','token',t,'number',1,'value',work));
 perform public.mm12(jsonb_build_object('op','approve','token',t,'value',
  '{"version":"v","plan":{"policy":152},"body":{"scene":"x"},"trace":["reviewed by real"]}'::jsonb));
 if (select f.draft#>>'{trace,0}' from lesson_private.factory f) is distinct from 'reviewed by real' then raise exception 'not approved again';end if;
end $$;
select 2316 as success;
