do $$
declare r jsonb; v uuid; k text:='pcm-363ae38961616c8cbe000c29fe3af8b66ea28e559501ab903f102d33ed15feb5'; payload text; raw bytea:=decode('01000200','hex');
begin
 assert not has_table_privilege('anon','lesson_private.advert_audio20','select');
 assert not has_table_privilege('service_role','lesson_private.advert_audio20','select');
 update lesson_private.telegram set paused=false;
 r:=public.mm12('{"op":"claim","protocol":17}');
 v:=(r->>'token')::uuid;
 assert v is not null and jsonb_array_length(r->'advert20')=5;
 update lesson_private.factory set stage='aura',draft='{"trace":["reviewed by stub"]}' where id;
 payload:=encode(sha256(raw),'hex')||encode(raw,'base64');
 r:=public.mm12(jsonb_build_object('op','advert20_get','token',v,'key',k));
 assert r->'data'='null'::jsonb;
 r:=public.mm12(jsonb_build_object('op','advert20_put','token',v,'key',k,'data',payload));
 assert r->>'ok'='true';
 r:=public.mm12(jsonb_build_object('op','advert20_get','token',v,'key',k));
 assert r->>'data'=payload;
 begin
  perform public.mm12(jsonb_build_object('op','advert20_put','token',v,'key',k,'data',repeat('0',64)||encode(raw,'base64')));
  raise exception 'bad payload accepted';
 exception when others then if sqlerrm<>'advert cache checksum' then raise;end if;end;
 begin
  perform public.mm12(jsonb_build_object('op','advert20_get','token',v,'key','pcm-invalid'));
  raise exception 'bad key accepted';
 exception when others then if sqlerrm<>'advert cache key' then raise;end if;end;
 update lesson_private.telegram set paused=true;
 begin
  perform public.mm12(jsonb_build_object('op','advert20_get','token',v,'key',k));
  raise exception 'paused cache accepted';
 exception when others then if sqlerrm<>'advert cache lease' then raise;end if;end;
end $$;
