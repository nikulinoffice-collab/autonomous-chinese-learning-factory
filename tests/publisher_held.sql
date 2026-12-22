-- A held lesson leaves the publishing queue and the buffer. The next one is claimed.
do $$
declare ch text:='UC'||repeat('a',22); c jsonb; l text; n0 int; e jsonb:='{"record":{"models":{}}}';
begin
 perform vault.create_secret('refresh-token-placeholder','mandarin_youtube_refresh',ch);
 delete from lesson_private.outbox;
 update lesson_private.publisher set mode='scheduled',paused=false,buffer=true,channel=null,lease=null,expiry=null,retry=null,failure=null,failures=0;
 insert into lesson_private.outbox(n,sha,entry) values(901,'a',e),(902,'b',e);
 c:=public.mm12(jsonb_build_object('op','yt_claim','channel',ch)); l:=c->>'lease';
 if (c#>>'{job,n}')::int is distinct from 901 then raise exception 'first claim %',c;end if;
 n0:=(lesson_private.admission16()->>'open')::int;
 perform public.mm12(jsonb_build_object('op','yt_save','lease',l,'n',901,'sha','a','data','{"state":"held","held":"processing_failed","video":"abcdefghijk"}'::jsonb));
 perform public.mm12(jsonb_build_object('op','yt_finish','lease',l,'n',901,'failure','held_901_processing_failed'));
 if (lesson_private.admission16()->>'open')::int<>n0-1 then raise exception 'held lesson fills the buffer';end if;
 if not exists(select from lesson_private.tg_events where kind='failed/youtube/held_901_processing_failed' and tg_events.n=901) then raise exception 'no alert';end if;
 update lesson_private.publisher set retry=null;
 c:=public.mm12(jsonb_build_object('op','yt_claim','channel',ch));
 if (c#>>'{job,n}')::int is distinct from 902 then raise exception 'queue blocked %',c;end if;
end $$;
