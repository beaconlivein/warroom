#!/bin/bash
# LOCAL TEST ONLY: recreate the database from the migrations
# Expects the local stack files in /opt/bwr (auth binary, auth.env, pgrst.conf, keys.json) and Postgres on :54322.
set -e
P="psql -h 127.0.0.1 -p 54322 -U postgres -q -v ON_ERROR_STOP=1"
for p in $(pgrep -x gotrue) $(pgrep -x postgrest); do kill $p; done; sleep 1
$P -d template1 -c "drop database if exists postgres with (force)" -c "create database postgres"
for r in anon authenticated service_role authenticator supabase_auth_admin; do $P -d template1 -c "drop owned by $r cascade" 2>/dev/null || true; done
$P -d template1 -c "drop role if exists authenticator; drop role if exists anon; drop role if exists authenticated; drop role if exists service_role; drop role if exists supabase_auth_admin" 2>/dev/null || true
$P -f /home/claude/beaconwarroom/scripts/localstack/roles.sql
cd /opt/bwr && (set -a; . ./auth.env; set +a; nohup ./auth/gotrue > auth.log 2>&1 &) ; sleep 4
for f in /home/claude/beaconwarroom/supabase/migrations/000*.sql; do case $f in *0002_storage*) continue;; esac; $P -1 -f $f; done
$P -f /home/claude/beaconwarroom/supabase/seed_hyderabad.sql
(nohup ./postgrest pgrst.conf > pgrst.log 2>&1 &); sleep 2
SVC=$(node -p 'require("/opt/bwr/keys.json").service')
curl -s -X POST localhost:9999/admin/users -H "Authorization: Bearer $SVC" -H 'content-type: application/json' -d '{"email":"owner@beacon.test","email_confirm":true}' >/dev/null
$P -c "update profiles set is_owner=true where email='owner@beacon.test'"
echo DB-RESET
