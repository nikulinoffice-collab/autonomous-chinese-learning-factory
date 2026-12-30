-- Five content-addressed, immutable Aura PCM clips, reused only in the new HSK 1 edition.
-- Run after the STEP 20 transition. No external calls; cache starts empty.
do $cache$
declare src text; old text;
begin
 if public.mm18_edition()<>'step20' then raise exception 'advert cache edition';end if;
 create table lesson_private.advert_audio20(
  key text primary key check(key in ('pcm-363ae38961616c8cbe000c29fe3af8b66ea28e559501ab903f102d33ed15feb5',
    'pcm-1f3139cbb127b9f8b695abb7ed782a523ba393c72f8b8bd914197ef565cb39f1',
    'pcm-16050d57225c6006e16d5d95702c780f1d4a65697ac02c34df06eb24842cb2f9',
    'pcm-caab50cdcc44fc8c66c1488ad04815c1574bd830dce399e444c92d415b649e2c',
    'pcm-0716e53167e6871a426091299bd3de62a0d346804c239b82ef05d8d44bdee120')),
  payload text not null check(length(payload) between 68 and 1152064),
  created_at timestamptz not null default now());
 alter table lesson_private.advert_audio20 enable row level security;
 revoke all on lesson_private.advert_audio20 from public,anon,authenticated,service_role;
 src:=pg_get_functiondef('public.mm12(jsonb)'::regprocedure);
 old:=src;
 src:=replace(src,$needle$begin
 if a in ('checkpoint152','approve','claim') then$needle$,$patch$begin
 if a in ('advert20_get','advert20_put') then
  select * into strict f from lesson_private.factory where id for update;
  if public.mm18_edition()<>'step20' or jsonb_array_length(f.history)>=105
   or f.owner is null or f.owner is distinct from (p->>'token')::uuid
   or f.expiry is null or f.expiry<=clock_timestamp() or f.stage<>'aura' or f.draft is null
   or (select paused from lesson_private.telegram where id)
  then raise exception 'advert cache lease';end if;
  if not coalesce(p->>'key' in ('pcm-363ae38961616c8cbe000c29fe3af8b66ea28e559501ab903f102d33ed15feb5',
    'pcm-1f3139cbb127b9f8b695abb7ed782a523ba393c72f8b8bd914197ef565cb39f1',
    'pcm-16050d57225c6006e16d5d95702c780f1d4a65697ac02c34df06eb24842cb2f9',
    'pcm-caab50cdcc44fc8c66c1488ad04815c1574bd830dce399e444c92d415b649e2c',
    'pcm-0716e53167e6871a426091299bd3de62a0d346804c239b82ef05d8d44bdee120'),false)
  then raise exception 'advert cache key';end if;
  if a='advert20_get' then
   select jsonb_build_object('data',payload) into r from lesson_private.advert_audio20 where key=p->>'key';
   return coalesce(r,'{"data":null}'::jsonb);
  end if;
  if not coalesce(length(p->>'data') between 68 and 1152064
    and substring(p->>'data',1,64) ~ '^[0-9a-f]{64}$',false)
  then raise exception 'advert cache payload';end if;
  if not coalesce(octet_length(decode(substring(p->>'data',65),'base64')) between 2 and 864000
    and octet_length(decode(substring(p->>'data',65),'base64'))%2=0
    and encode(sha256(decode(substring(p->>'data',65),'base64')),'hex')=substring(p->>'data',1,64),false)
  then raise exception 'advert cache checksum';end if;
  insert into lesson_private.advert_audio20(key,payload) values(p->>'key',p->>'data') on conflict(key) do nothing;
  return '{"ok":true}'::jsonb;
 end if;
 if a in ('checkpoint152','approve','claim') then$patch$);
 if src=old then raise exception 'unexpected mm12 cache insertion point';end if;
 old:=src;
 src:=replace(src,E'\n return r;\nend',$flag$
 if a='claim' and r ? 'token' and public.mm18_edition()='step20' and jsonb_array_length(f.history)<105 then
  r:=r||jsonb_build_object('advert20',jsonb_build_array('pcm-363ae38961616c8cbe000c29fe3af8b66ea28e559501ab903f102d33ed15feb5',
    'pcm-1f3139cbb127b9f8b695abb7ed782a523ba393c72f8b8bd914197ef565cb39f1',
    'pcm-16050d57225c6006e16d5d95702c780f1d4a65697ac02c34df06eb24842cb2f9',
    'pcm-caab50cdcc44fc8c66c1488ad04815c1574bd830dce399e444c92d415b649e2c',
    'pcm-0716e53167e6871a426091299bd3de62a0d346804c239b82ef05d8d44bdee120'));
 end if;
 return r;
end$flag$);
 if src=old then raise exception 'unexpected mm12 claim insertion point';end if;
 execute src;
end $cache$;
