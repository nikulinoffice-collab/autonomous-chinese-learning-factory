-- Only the authenticated worker proxy calls this RPC. A single course has one lease.
create table lesson_private.factory (
 id boolean primary key default true check(id), owner uuid, expiry timestamptz,
 stage text not null default 'ready', changed timestamptz default now(),
 history jsonb not null default '[]', draft jsonb, pending text,
 previews int[] not null default '{}', metrics jsonb not null default '[]'
);
insert into lesson_private.factory default values;
create table lesson_private.parts (key text primary key, payload text not null);
revoke all on lesson_private.factory,lesson_private.parts from public,anon,authenticated;
create function public.mm12(p jsonb) returns jsonb language plpgsql security definer
set search_path='' as $$
declare
 f lesson_private.factory; a text:=p->>'op'; k text:=p->>'key'; n int;
 d date:=(now() at time zone 'America/New_York')::date;
 obj storage.objects; v uuid; lastday date;
begin
 select * into strict f from lesson_private.factory where id for update;
 n:=jsonb_array_length(f.history)+1;
 lastday:=(f.history->-1->>'day')::date;
 if a='status' then
 return jsonb_build_object('verified',n-1,'stage',f.stage,'updated',f.changed,
 'busy',coalesce(f.expiry>now(),false),'lease_until',f.expiry,'preview_queue',f.previews,
 'script_saved',f.draft is not null,'upload_pending',f.pending is not null,
 'recent_calls',f.metrics,'aura_reserved_today',(select coalesce(sum(units),0) from lesson_private.requests where provider='aura' and reserved_at>=date_trunc('day',now(),'UTC')));
 end if;
 if a='claim' then
   if f.expiry>now() then return '{"busy":true}'; end if;
   v:=gen_random_uuid();
   update lesson_private.factory set owner=v,expiry=now()+interval '80 minutes' where id;
   return jsonb_build_object('token',v,'history',f.history,'draft',f.draft,'pending',f.pending,
     'previews',f.previews,'day',d,'keys',array(select key from lesson_private.parts));
 end if;
 if f.owner is null or f.owner is distinct from (p->>'token')::uuid or f.expiry<=now() then raise exception 'lease'; end if;
 if a='release' then
   update lesson_private.factory set owner=null,expiry=null where id;
 elsif a='stage' then
   update lesson_private.factory set stage=left(p->>'value',70),changed=now() where id;
 elsif a='usage' then
   update lesson_private.factory set metrics=(case when jsonb_array_length(metrics)>=120 then metrics-0 else metrics end)
    || jsonb_build_array((p->'value')||jsonb_build_object('lesson',n,'at',now())) where id;
 elsif a='preview' then
   update lesson_private.factory set previews=array_remove(previews,(p->>'number')::int) where id;
 elsif a='get' then
   return jsonb_build_object('data',(select payload from lesson_private.parts where key=k));
 elsif a='part' and k ~ '^(pcm-[a-f0-9]{64}|zip-[0-9]{2})$' and length(p->>'data')<=1500000 and f.pending is null then
   insert into lesson_private.parts values(k,p->>'data') on conflict(key) do update set payload=excluded.payload;
 elsif a='approve' and f.draft is null and f.pending is null and n<=30 and length(p->>'value')<64000 then
   update lesson_private.factory set draft=p->'value' where id;
 elsif a='pending' and f.draft is not null and f.pending is null and p->>'sha' ~ '^[0-9a-f]{64}$' then
   update lesson_private.factory set pending=p->>'sha',stage='upload_pending',changed=now() where id;
 elsif a in ('authorize','verify') and n<=30 and n=(p->>'number')::int then
   if a='authorize' then
     if f.pending is null or f.pending is distinct from p->>'sha' or lastday>=d or
       (now() at time zone 'America/New_York')::time >= time '23:55' then raise exception 'upload'; end if;
   else
     select * into strict obj from storage.objects where bucket_id='mandarin-private' and name=lpad(n::text,2,'0')||'.zip';
     d:=(obj.created_at at time zone 'America/New_York')::date;
     if lastday>=d or (f.pending is null and not(n=1 and obj.version='fee3c92b-5d28-4d30-919a-a5a8282a2b28'))
       or (f.pending is not null and f.pending is distinct from p->>'sha') then raise exception 'integrity'; end if;
     update lesson_private.factory set history=history||jsonb_build_array(jsonb_build_object(
        'day',d,'sha',p->>'sha','record',p->'record','version',obj.version)),
        previews=case when pending is null then previews else array_append(previews,n) end,
        stage='verified',changed=now(),draft=null,pending=null where id;
     delete from lesson_private.parts;
   end if;
 else raise exception 'invalid operation'; end if;
 return '{"ok":true}';
end $$;
revoke all on function public.mm12(jsonb) from public,anon,authenticated;
grant execute on function public.mm12(jsonb) to service_role;
alter table lesson_private.factory enable row level security; alter table lesson_private.parts enable row level security;
