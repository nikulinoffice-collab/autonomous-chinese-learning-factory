-- A whole talk written by GPT-OSS on Groq may take up to 7500 units (request and answer together) instead of 4000.
-- Measured on December 23: with time to think it wrote a good talk 14 times out of 24, with the short limit 10 of 26.
-- Groq itself allows 8000 tokens a minute for a model, and the check of 8000 units a minute stays as it is.
-- Every other provider keeps 4000. The order with Render does not matter: an old worker never asks for more,
-- and a new worker asks for more only after gate.room says so.
do $migration$
declare src text;
begin
 if md5((select prosrc from pg_proc where oid='public.lesson_quota(text,integer,uuid,integer,integer)'::regprocedure)) is distinct from '6b45d69b7a8ede63720169021a1e7bf9'
  or md5((select prosrc from pg_proc where oid='lesson_private.admission16()'::regprocedure)) is distinct from 'da18efc2c60e6c5b933e38be23bd25fc'
 then raise exception 'unexpected predecessor'; end if;

 alter table lesson_private.requests drop constraint requests_units_check;
 alter table lesson_private.requests add constraint requests_units_check
  check (units between 1 and case when provider='groq' then 7500 else 4000 end);

 src:=pg_get_functiondef('public.lesson_quota(text,integer,uuid,integer,integer)'::regprocedure);
 src:=replace(src,'units_requested not between 1 and 4000','units_requested not between 1 and (case when provider_name=''groq'' then 7500 else 4000 end)');
 if strpos(src,'then 7500 else 4000 end)')=0 then raise exception 'limit drift'; end if;
 execute src;

 src:=pg_get_functiondef('lesson_private.admission16()'::regprocedure);
 src:=replace(src,'''policy'',161,','''policy'',161,''room'',7500,');
 if strpos(src,'''room'',7500')=0 then raise exception 'gate drift'; end if;
 execute src;
end $migration$;
