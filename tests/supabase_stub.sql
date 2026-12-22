-- Minimal stand-ins for the Supabase services used by the migrations. Disposable database only.
create role anon; create role authenticated; create role service_role;
create schema extensions; create extension pgcrypto schema extensions;
create schema auth; create schema storage; create schema vault; create schema cron; create schema net;
create table storage.buckets(id text primary key,name text,public boolean default false,file_size_limit bigint,allowed_mime_types text[]);
create table storage.objects(id uuid primary key default gen_random_uuid(),bucket_id text,name text,owner uuid,created_at timestamptz default now(),updated_at timestamptz default now(),metadata jsonb,version text,unique(bucket_id,name));
create table vault.secrets(id uuid primary key default gen_random_uuid(),name text unique,secret text,description text);
create view vault.decrypted_secrets as select id,name,secret as decrypted_secret,description from vault.secrets;
create function vault.create_secret(s text,n text default null,d text default '') returns uuid language sql as 'insert into vault.secrets(secret,name,description) values(s,n,d) returning id';
create function vault.update_secret(i uuid,s text default null,n text default null,d text default null) returns void language sql as 'update vault.secrets set secret=coalesce(s,secret) where id=i';
create table cron.job(jobid bigserial primary key,jobname text unique,schedule text,command text,active boolean default true);
create function cron.schedule(n text,s text,c text) returns bigint language sql as 'insert into cron.job(jobname,schedule,command) values(n,s,c) on conflict(jobname) do update set schedule=excluded.schedule,command=excluded.command returning jobid';
create function cron.unschedule(n text) returns boolean language sql as 'delete from cron.job where jobname=n returning true';
create table net._http_response(id bigint,status_code int,created timestamptz default now(),content text,timed_out boolean,error_msg text);
create function net.http_post(url text,body jsonb default '{}',params jsonb default '{}',headers jsonb default '{}',timeout_milliseconds int default 5000) returns bigint language sql as 'select 1::bigint';
