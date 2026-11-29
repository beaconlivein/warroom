"""Show control access-rule tests (stage managers, liaison, war room). Needs the migrations and seed_hyderabad.sql applied.
Run: python3 tests/show_rls_test.py   (env PGPORT, default 54322)"""
import json, os, subprocess, sys, uuid

PORT = os.environ.get("PGPORT", "54322")
U = {k: str(uuid.uuid4()) for k in ["owner", "ctrl", "poc", "sm1", "sm2", "lia", "viewer", "outsider"]}
fails = []


def psql(sql, as_user=None):
    pre = ""
    if as_user:
        claims = json.dumps({"sub": U[as_user], "role": "authenticated"})
        pre = f"set local role authenticated; select set_config('request.jwt.claims', '{claims}', true);"
    r = subprocess.run(["psql", "-h", "localhost", "-p", PORT, "-U", "postgres", "-At", "-q", "-v", "ON_ERROR_STOP=1", "-c", f"begin; {pre} {sql}; commit;"],
                       capture_output=True, text=True)
    out = [l for l in r.stdout.strip().splitlines() if l and not l.startswith('{"sub"')]
    return r.returncode == 0, (out[-1] if out else ""), r.stderr.strip()


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        fails.append(name)


def eq(name, sql, user, want):
    ok, out, err = psql(sql, user)
    check(name, ok and out == str(want), f"ok={ok} out={out!r} err={err[:200]}")
    return out


def err(name, sql, user, contains=""):
    ok, out, e = psql(sql, user)
    check(name, (not ok) and contains in e, f"ok={ok} out={out!r} err={e[:200]}")


def val(sql):
    return psql(sql)[1]


# reset the Hyderabad line-up, then add test people
subprocess.run(["psql", "-h", "localhost", "-p", PORT, "-U", "postgres", "-q", "-v", "ON_ERROR_STOP=1", "-f",
                os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")], capture_output=True, check=True)
psql("delete from incidents where title like 'SM test%'")
psql("delete from auth.users where email like '%@show.test'")
for k, uid in U.items():
    psql(f"insert into auth.users (id, email, aud, role, instance_id, confirmation_token, recovery_token, email_change_token_new, email_change) values ('{uid}', '{k}@show.test', 'authenticated', 'authenticated', '00000000-0000-0000-0000-000000000000', '', '', '', '')")
psql(f"update public.profiles set is_owner = (id = '{U['owner']}') where email like '%@show.test'")
EID = val("select id from events where name = 'TOCF Hyderabad'")
psql(f"delete from show_log where event_id = '{EID}'")
MAIN = val(f"select id from show_stages where event_id = '{EID}' and name = 'Main Stage'")
PIT = val(f"select id from show_stages where event_id = '{EID}' and name = 'The Pit'")
psql(f"""insert into event_members (event_id, user_id, role, dept_key, stage_id) values
 ('{EID}', '{U['ctrl']}', 'controller', null, null), ('{EID}', '{U['poc']}', 'poc', 'security', null),
 ('{EID}', '{U['sm1']}', 'stage_manager', null, '{MAIN}'), ('{EID}', '{U['sm2']}', 'stage_manager', null, '{PIT}'),
 ('{EID}', '{U['lia']}', 'liaison', null, null), ('{EID}', '{U['viewer']}', 'viewer', null, null)""")
err("stage manager without a stage refused",
    f"insert into event_members (event_id, user_id, role) values ('{EID}', '{U['outsider']}', 'stage_manager')", None, "event_members_stage_chk")

MAIN_SLOT = val(f"select id from show_slots where stage_id = '{MAIN}' order by planned_start limit 1")
MAIN_SLOT2 = val(f"select id from show_slots where stage_id = '{MAIN}' order by planned_start offset 1 limit 1")
PIT_SLOT = val(f"select id from show_slots where stage_id = '{PIT}' order by planned_start limit 1")
REC_SLOT = val(f"select id from show_slots where stage_id = '{MAIN}' and recording limit 1")
PIT_TASK = val(f"select id from show_tasks where stage_id = '{PIT}' and kind = 'backstage' limit 1")
MAIN_TASK = val(f"select id from show_tasks where stage_id = '{MAIN}' and kind = 'backstage' limit 1")
LIA_TASK = val(f"select t.id from show_tasks t join show_artists a on a.id = t.artist_id where a.event_id = '{EID}' and a.name = 'Biswa Kalyan Rath' and t.kind = 'hmu'")
PIT_ONLY_ARTIST_TASK = val(f"select t.id from show_tasks t join show_artists a on a.id = t.artist_id where a.event_id = '{EID}' and a.name = 'Tarang Hardikar' and t.kind = 'call'")

# --- the seed ---
eq("seed: 2 stages", f"select count(*) from show_stages where event_id = '{EID}'", None, 2)
eq("seed: 34 slots", f"select count(*) from show_slots where event_id = '{EID}'", None, 34)
eq("seed: recording slots get start + saved checks", f"select count(*) from show_tasks where event_id = '{EID}' and kind in ('rec_start','rec_saved')", None, 10)
eq("seed: Srijan and Nitin recorded on The Pit",
   f"select count(*) from show_slots s join show_artists a on a.id = s.artist_id join show_stages g on g.id = s.stage_id where a.event_id = '{EID}' and s.recording and g.name = 'The Pit' and a.name in ('Srijan Kaushik','Nitin Mandal')", None, 2)
eq("seed: arrival due at call time, call due 60 min before",
   f"select bool_and(ar.due_at = a.call_at and c.due_at = a.call_at - interval '60 minutes') from show_artists a join show_tasks ar on ar.artist_id = a.id and ar.kind = 'arrival' join show_tasks c on c.artist_id = a.id and c.kind = 'call' where a.event_id = '{EID}'", None, "t")
eq("seed: every scheduled artist has call, arrival, HMU, photo, shoot", f"select count(*) from show_tasks where event_id = '{EID}' and owner = 'liaison'", None, 97)
eq("seed: panelist (Nishant) has call + arrival only; HMU sits on Lie Hard",
   f"select string_agg(t.kind, ',' order by t.kind) from show_tasks t join show_artists a on a.id = t.artist_id where a.name = 'Nishant Suri' and a.event_id = '{EID}'", None, "arrival,call")

# --- who sees what ---
eq("owner sees both stages", f"select count(*) from show_stages where event_id = '{EID}'", "owner", 2)
eq("viewer sees both stages", f"select count(*) from show_stages where event_id = '{EID}'", "viewer", 2)
eq("POC sees the show", f"select count(*) from show_slots where event_id = '{EID}'", "poc", 34)
eq("stage manager 1 sees only Main Stage", f"select string_agg(name, ',') from show_stages where event_id = '{EID}'", "sm1", "Main Stage")
eq("stage manager 1 sees only Main slots", f"select count(*) from show_slots where event_id = '{EID}' and stage_id <> '{MAIN}'", "sm1", 0)
eq("stage manager 2 sees only Pit slots", f"select count(*) from show_slots where event_id = '{EID}' and stage_id <> '{PIT}'", "sm2", 0)
eq("stage manager 1 cannot see Pit tasks", f"select count(*) from show_tasks where stage_id = '{PIT}'", "sm1", 0)
eq("stage manager 1 sees liaison status of own artists (Biswa)", f"select count(*) from show_tasks where id = '{LIA_TASK}'", "sm1", 1)
eq("stage manager 1 cannot see Pit-only artist (Tarang)", f"select count(*) from show_tasks where id = '{PIT_ONLY_ARTIST_TASK}'", "sm1", 0)
eq("stage manager cannot see war room checklist", f"select count(*) from items where event_id = '{EID}'", "sm1", 0)
eq("stage manager cannot see incidents or members list", f"select count(*) from event_members where event_id = '{EID}'", "sm1", 1)
eq("stage manager can open the event", f"select count(*) from events where id = '{EID}'", "sm1", 1)
eq("liaison sees all artists", f"select count(*) from show_artists where event_id = '{EID}'", "lia", 23)
eq("liaison sees both stages' line-up", f"select count(*) from show_slots where event_id = '{EID}'", "lia", 34)
eq("liaison cannot see stage requirements", f"select count(*) from show_requirements where event_id = '{EID}'", "lia", 0)
eq("liaison cannot see war room checklist", f"select count(*) from items where event_id = '{EID}'", "lia", 0)
eq("outsider sees nothing", f"select count(*) from show_slots where event_id = '{EID}'", "outsider", 0)

# --- live / off stage ---
err("stage manager 1 cannot put a Pit act live", f"select show_slot_status('{PIT_SLOT}', 'live')", "sm1", "only this stage")
err("liaison cannot put an act live", f"select show_slot_status('{MAIN_SLOT}', 'live')", "lia", "only this stage")
err("viewer cannot put an act live", f"select show_slot_status('{MAIN_SLOT}', 'live')", "viewer", "only this stage")
eq("stage manager 1 puts first Main act live", f"select show_slot_status('{MAIN_SLOT}', 'live'); select status from show_slots where id = '{MAIN_SLOT}'", "sm1", "live")
eq("actual start recorded", f"select actual_start is not null from show_slots where id = '{MAIN_SLOT}'", None, "t")
eq("next act live takes previous off", f"select show_slot_status('{MAIN_SLOT2}', 'live'); select status || '/' || (actual_end is not null) from show_slots where id = '{MAIN_SLOT}'", "sm1", "done/true")
eq("stage manager 2 puts Pit act live", f"select show_slot_status('{PIT_SLOT}', 'live'); select status from show_slots where id = '{PIT_SLOT}'", "sm2", "live")
eq("controller can undo", f"select show_slot_status('{PIT_SLOT}', 'upcoming'); select status || coalesce(actual_start::text, '-') from show_slots where id = '{PIT_SLOT}'", "ctrl", "upcoming-")
eq("history logged", f"select count(*) from show_log where event_id = '{EID}'", None, 4)
psql(f"update show_slots set status = 'live', actual_start = now() where id = '{PIT_SLOT}'")
seed_ok = subprocess.run(["psql", "-h", "localhost", "-p", PORT, "-U", "postgres", "-q", "-v", "ON_ERROR_STOP=1", "-f",
                os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")], capture_output=True).returncode == 0
check("seed re-runs mid-show", seed_ok)
eq("mid-show re-run keeps the live act as it is", f"select status from show_slots where id = '{PIT_SLOT}'", None, "live")
eq("mid-show re-run adds no duplicate", f"select count(*) from show_slots where event_id = '{EID}'", None, 34)
psql(f"update show_slots set status = 'upcoming', actual_start = null where id = '{PIT_SLOT}'")

# --- checklist ticks ---
err("stage manager 1 cannot tick a Pit check", f"select show_task_set('{PIT_TASK}', true)", "sm1", "cannot tick")
eq("stage manager 1 ticks own backstage check", f"select show_task_set('{MAIN_TASK}', true); select done from show_tasks where id = '{MAIN_TASK}'", "sm1", "t")
LIA_CALL = val(f"select t.id from show_tasks t join show_artists a on a.id = t.artist_id where a.event_id = '{EID}' and a.name = 'Biswa Kalyan Rath' and t.kind = 'call'")
err("stage manager cannot tick hair & make-up", f"select show_task_set('{LIA_TASK}', true)", "sm1", "cannot tick")
err("stage manager cannot tick the artist call", f"select show_task_set('{LIA_CALL}', true)", "sm1", "cannot tick")
eq("stage manager raises an incident", f"insert into incidents (event_id, level, dept_key, title, location) values ('{EID}', 2, 'control', 'SM test incident', 'Main Stage') returning level", "sm1", 2)
err("liaison cannot raise an incident", f"insert into incidents (event_id, level, dept_key, title) values ('{EID}', 3, 'control', 'x')", "lia", "row-level security")
OTHER = val("select id from auth.users where email = 'owner@beacon.test'")
err("stage manager cannot raise an incident as someone else", f"insert into incidents (event_id, level, dept_key, title, raised_by) values ('{EID}', 3, 'control', 'SM test x', '{OTHER}')", "sm1", "row-level security")
eq("war room sees the stage manager's incident", f"select count(*) from incidents where event_id = '{EID}' and title = 'SM test incident'", "poc", 1)
eq("liaison ticks hair & make-up", f"select show_task_set('{LIA_TASK}', true, 'all set'); select done || note from show_tasks where id = '{LIA_TASK}'", "lia", "trueall set")
err("liaison cannot tick stage checks", f"select show_task_set('{MAIN_TASK}', false)", "lia", "cannot tick")
eq("controller can tick anything", f"select show_task_set('{PIT_TASK}', true); select done from show_tasks where id = '{PIT_TASK}'", "ctrl", "t")
eq("stage manager cannot tick directly in the table", f"update show_tasks set done = false where id = '{MAIN_TASK}' returning id", "sm1", "")
eq("...and the row is unchanged", f"select done from show_tasks where id = '{MAIN_TASK}'", None, "t")

# --- requirements ---
eq("stage manager 1 adds a Main requirement", f"insert into show_requirements (event_id, stage_id, text, created_by) values ('{EID}', '{MAIN}', '2 handheld mics', '{U['sm1']}') returning stage_id = '{MAIN}'", "sm1", "t")
err("stage manager 1 cannot add a Pit requirement", f"insert into show_requirements (event_id, stage_id, text, created_by) values ('{EID}', '{PIT}', 'x', '{U['sm1']}')", "sm1", "row-level security")
eq("stage manager 2 cannot see Main requirements", f"select count(*) from show_requirements where stage_id = '{MAIN}'", "sm2", 0)
eq("war room sees requirements", f"select count(*) from show_requirements where event_id = '{EID}'", "viewer", 1)
eq("stage manager 1 marks it done", f"update show_requirements set done = true, done_by = '{U['sm1']}', done_at = now() where stage_id = '{MAIN}' returning done", "sm1", "t")
err("stage manager cannot move a requirement to another stage", f"update show_requirements set stage_id = '{PIT}' where stage_id = '{MAIN}'", "sm1", "permission denied")

# --- line-up edits ---
eq("stage manager cannot rename an act", f"update show_slots set title = 'x' where id = '{MAIN_SLOT}' returning id", "sm1", "")
eq("...title unchanged", f"select title from show_slots where id = '{MAIN_SLOT}'", None, "Aadar Malik (host)")
eq("controller renames a slot", f"update show_slots set title = 'Surprise act – New Name' where event_id = '{EID}' and title = 'Surprise act – Ravi Gupta' returning title", "ctrl", "Surprise act – New Name")
eq("liaison cannot edit artists", f"update show_artists set name = 'x' where event_id = '{EID}' returning id", "lia", "")
eq("turning recording on adds the recording checks",
   f"update show_slots set recording = true where id = '{PIT_SLOT}'; select count(*) from show_tasks where slot_id = '{PIT_SLOT}' and kind like 'rec_%'", "ctrl", 2)
eq("moving a slot moves its check times",
   f"update show_slots set backstage_at = backstage_at + interval '10 min' where id = '{PIT_SLOT}'; select (select due_at from show_tasks where slot_id = '{PIT_SLOT}' and kind = 'backstage') = (select backstage_at from show_slots where id = '{PIT_SLOT}')", "ctrl", "t")
eq("flagging an artist for recording updates their slots",
   f"update show_artists set recording = true where event_id = '{EID}' and name = 'Ravi Gupta'; select bool_and(s.recording) from show_slots s join show_artists a on a.id = s.artist_id where a.name = 'Ravi Gupta' and a.event_id = '{EID}'", "owner", "t")

# --- war room unaffected for existing roles ---
eq("POC still sees war room checklist", f"select count(*) > 0 from items where event_id = '{EID}'", "poc", "t")
eq("viewer still sees members", f"select count(*) from event_members where event_id = '{EID}'", "viewer", 6)

# clean up: reset the line-up and test people
psql("delete from auth.users where email like '%@show.test'")
subprocess.run(["psql", "-h", "localhost", "-p", PORT, "-U", "postgres", "-q", "-v", "ON_ERROR_STOP=1", "-c",
                f"update show_slots set status='upcoming', actual_start=null, actual_end=null where event_id='{EID}'"], capture_output=True)
subprocess.run(["psql", "-h", "localhost", "-p", PORT, "-U", "postgres", "-q", "-v", "ON_ERROR_STOP=1", "-f",
                os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")], capture_output=True)
psql("delete from incidents where title like 'SM test%'")
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
