#!/usr/bin/env bash
# Apply every migration to a new disposable database. Run each SQL test right after
# the migration it covers, because later migrations intentionally change old limits.
# Uses the standard PG* variables. Needs a throwaway server: it creates Supabase roles.
set -euo pipefail
cd "$(dirname "$0")/.."

db="acl_sql_test_$$"
createdb "$db"
trap 'dropdb "$db"' EXIT
sql() { psql -X -q -At -v ON_ERROR_STOP=1 -d "$db" "$@"; }

# Tests expect an empty Vault and a factory that has been idle, and always roll back.
check() {
  echo "test $*"
  {
    echo "begin; delete from vault.secrets;"
    echo "set local session_replication_role=replica;"
    echo "update lesson_private.factory set changed=now()-interval '1 hour';"
    echo "set local session_replication_role=origin;"
    cat "$@"
    echo "rollback;"
  } | sql >/dev/null
}

declare -A covers=(
  [step16_stabilization]=step16
  [step161_efficiency]=step161
  [free_routes]=routes162
  [adaptive_edits]=adaptive_edits
  [router_utc]=router_utc
  [review165]=review165
  [media17]=media17
  [simplify18]=simplify18
  [timing181]=timing181
  [groq_budget]=groq_budget
  [correction_marks]=correction_marks
  [twelve_words]=twelve_words
  [room_to_think]=room_to_think
  [fewer_words]=fewer_words
  [free_length]=free_length
  [google_voice]=google_voice
)

sql -f tests/supabase_stub.sql
ran=0
for file in supabase/migrations/*.sql; do
  sql -1 -f "$file" >/dev/null
  name=$(basename "$file" .sql)
  test=${covers[${name#*_}]:-}
  if [ -n "$test" ]; then
    check "tests/$test.sql"
    ran=$((ran + 1))
  fi
done
[ "$ran" -eq "${#covers[@]}" ] || { echo "a mapped migration is missing" >&2; exit 1; }
check tests/publisher_held.sql
check tests/weak_review.sql
check tests/edition_before.sql scripts/activate_public_edition.sql tests/edition_after.sql tests/retention_after.sql
check tests/edition_before.sql scripts/activate_public_edition.sql tests/edition_after.sql \
  tests/restart_before.sql scripts/restart_course.sql tests/restart_after.sql
twice=(tests/edition_before.sql scripts/activate_public_edition.sql tests/edition_after.sql
  tests/restart_before.sql scripts/restart_course.sql tests/restart_after.sql tests/restart20_before.sql scripts/restart_course_20.sql)
check "${twice[@]}" tests/restart20_after.sql
check "${twice[@]}" scripts/restart_course_20_undo.sql tests/restart20_undone.sql
check "${twice[@]}" scripts/advert_cache_20.sql tests/advert_cache_20.sql
check "${twice[@]}" scripts/advert_cache_20.sql scripts/growth22.sql tests/growth22.sql
check "${twice[@]}" scripts/advert_cache_20.sql scripts/growth22.sql scripts/short22.sql scripts/short22_owner.sql scripts/short22_quality.sql tests/short22.sql
echo "all migrations and $((ran + 9)) SQL checks passed"
