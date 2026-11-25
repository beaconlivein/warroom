"""Builds supabase/seed_hyderabad.sql: the TOCF Hyderabad event (29 Nov 2026) and its show control line-up,
taken from the "Call sheet" tab of Curation - Hyderabad.xlsx. Run: python3 scripts/build_hyd_seed.py"""
import os

DAY = "2026-11-29"
TZ = "+05:30"
EVENT = "TOCF Hyderabad"


def ts(hhmm):
    return "null" if hhmm is None else f"'{DAY} {hhmm}:00{TZ}'::timestamptz"


def q(s):
    return "'" + s.replace("'", "''") + "'"


# name: (call, hmu, photo, shoot, recording)   times "HH:MM" (24h); ranges as (start, end)
ARTISTS = {
    "Aadar Malik": ("14:00", ("14:00", "14:20"), ("14:20", "14:40"), ("14:40", "15:30"), False),
    "Sai Kiran": ("14:10", ("14:10", "14:30"), ("14:30", "14:50"), ("14:50", "15:40"), False),
    "Raj Shekhar": ("14:20", ("14:20", "14:40"), ("14:40", "15:00"), ("15:00", "15:50"), False),
    "Mohammad Hussain": ("14:30", ("14:30", "14:50"), ("14:50", "15:10"), ("15:10", "16:00"), True),
    "Rohit Swain": ("14:15", ("14:15", "14:35"), ("14:35", "14:55"), ("14:55", "15:45"), False),
    "Nesan David": ("14:55", ("14:55", "15:15"), ("15:15", "15:35"), ("15:35", "16:25"), False),
    "Urooj": ("15:10", ("15:10", "15:30"), ("15:30", "15:50"), ("15:50", "16:40"), False),
    "Swati Sachdeva": ("15:30", ("15:30", "15:50"), ("15:50", "16:10"), ("16:10", "17:00"), False),
    "Anirban": ("16:10", ("16:10", "16:30"), ("16:30", "16:50"), ("16:50", "17:40"), False),
    "Abhishek Kumar": ("16:35", ("16:35", "16:55"), ("16:55", "17:15"), ("17:15", "18:05"), False),
    "Vaibhav Sethia": ("16:25", ("16:25", "16:45"), ("16:45", "17:05"), ("17:05", "17:55"), True),
    "Gaurav Kapoor": ("17:45", ("17:45", "18:05"), ("18:05", "18:25"), ("18:25", "19:15"), False),
    "Biswa Kalyan Rath": ("18:15", ("18:15", "18:35"), ("18:35", "18:55"), ("18:55", "19:45"), False),
    "Ravi Gupta": ("18:45", ("18:45", "19:05"), ("19:05", "19:25"), ("19:25", "20:15"), False),
    "Tushar Basra": ("13:30", ("13:30", "13:50"), ("13:50", "14:10"), ("14:10", "15:00"), False),
    "Tarang Hardikar": ("13:55", ("13:55", "14:15"), ("14:15", "14:35"), ("14:35", "15:25"), True),
    "KVizzing (Kumar Varun)": ("14:40", ("14:40", "15:10"), ("15:10", "15:40"), ("15:40", "16:10"), False),
    "Act 2 (TBC)": ("15:40", ("15:40", "16:00"), ("16:00", "16:20"), ("16:20", "17:10"), False),
    "Act 4 (TBC)": ("16:10", ("16:10", "16:30"), ("16:30", "16:50"), ("16:50", "17:40"), False),
    "Trump (Agrawal)": ("16:50", ("16:50", "17:10"), ("17:10", "17:30"), ("17:30", "18:20"), False),
    "Lie Hard (Gaurav Kapoor)": ("17:15", ("17:15", "17:45"), ("17:45", "18:15"), ("18:15", "18:45"), False),
    # recording artists not yet in the line-up: no times until a slot is added
    "Srijan Kaushik": (None, (None, None), (None, None), (None, None), True),
    "Nitin Mandal": (None, (None, None), (None, None), (None, None), True),
}

# (kind, title, artist or None, start, end, backstage, notes)
MAIN = [
    ("host", "Aadar Malik (host)", "Aadar Malik", "16:00", "16:10", "15:50", ""),
    ("set", "Sai Kiran", "Sai Kiran", "16:10", "16:20", "16:00", "Also on The Pit later – stays on site"),
    ("set", "Raj Shekhar", "Raj Shekhar", "16:20", "16:30", "16:10", ""),
    ("set", "Mohammad Hussain", "Mohammad Hussain", "16:30", "16:45", "16:20", ""),
    ("set", "Rohit Swain", "Rohit Swain", "16:45", "16:55", "16:35", "On site – walks over after his Pit set"),
    ("set", "Nesan David", "Nesan David", "16:55", "17:10", "16:45", ""),
    ("set", "Urooj", "Urooj", "17:10", "17:30", "17:00", ""),
    ("set", "Swati Sachdeva", "Swati Sachdeva", "17:30", "17:50", "17:20", ""),
    ("break", "Break 1", None, "17:50", "18:05", None, ""),
    ("host_link", "Aadar Malik – back", "Aadar Malik", "18:05", "18:10", "17:55", ""),
    ("set", "Anirban", "Anirban", "18:10", "18:35", "18:00", ""),
    ("set", "Abhishek Kumar", "Abhishek Kumar", "18:35", "19:00", "18:25", "Headliner"),
    ("break", "Break 2", None, "19:00", "19:15", None, ""),
    ("host_link", "Aadar Malik – back", "Aadar Malik", "19:15", "19:20", "19:05", ""),
    ("set", "Vaibhav Sethia", "Vaibhav Sethia", "19:20", "19:45", "19:10", "On site – walks over after his Pit set"),
    ("set", "Gaurav Kapoor", "Gaurav Kapoor", "19:45", "20:15", "19:35", "Headliner"),
    ("set", "Biswa Kalyan Rath", "Biswa Kalyan Rath", "20:15", "20:45", "20:05", "Headliner"),
    ("set", "Ravi Gupta", "Ravi Gupta", "20:45", "21:30", "20:35", "Headliner · closing"),
]
PIT = [
    ("set", "Tushar Basra", "Tushar Basra", "15:30", "15:50", "15:20", ""),
    ("host_link", "Host link", None, "15:50", "15:55", "15:40", ""),
    ("set", "Tarang Hardikar", "Tarang Hardikar", "15:55", "16:10", "15:45", ""),
    ("host_link", "Host link", None, "16:10", "16:15", "16:00", ""),
    ("set", "Act 1 – Rohit Swain", "Rohit Swain", "16:15", "16:25", "16:05", "Then walks to Main Stage"),
    ("changeover", "Changeover", None, "16:25", "16:40", None, ""),
    ("show", "KVizzing", "KVizzing (Kumar Varun)", "16:40", "17:25", "16:25", ""),
    ("changeover", "Changeover", None, "17:25", "17:40", None, ""),
    ("set", "Act 2 (TBC)", "Act 2 (TBC)", "17:40", "17:50", "17:30", ""),
    ("host_link", "Host link", None, "17:50", "17:55", "17:40", ""),
    ("set", "Act 3 – Sai Kiran", "Sai Kiran", "17:55", "18:05", "17:45", "On site from his Main Stage set"),
    ("host_link", "Host link", None, "18:05", "18:10", "17:55", ""),
    ("set", "Act 4 (TBC)", "Act 4 (TBC)", "18:10", "18:20", "18:00", ""),
    ("host_link", "Host link", None, "18:20", "18:25", "18:10", ""),
    ("set", "Vaibhav Sethia", "Vaibhav Sethia", "18:25", "18:45", "18:15", "Then walks to Main Stage"),
    ("host_link", "Host link", None, "18:45", "18:50", "18:35", ""),
    ("set", "Act 5 – Trump (Agrawal)", "Trump (Agrawal)", "18:50", "19:00", "18:40", ""),
    ("changeover", "Changeover", None, "19:00", "19:15", None, ""),
    ("show", "Lie Hard", "Lie Hard (Gaurav Kapoor)", "19:15", "20:00", "19:00", ""),
]
STAGES = [("Main Stage", 1, "16:00", "21:30", "Stage Manager 1", MAIN), ("The Pit", 2, "15:30", "20:00", "Stage Manager 2", PIT)]

out = [f"""-- TOCF Hyderabad · 29 Nov 2026 · show control line-up (from the Call sheet). Generated by scripts/build_hyd_seed.py.
-- Run once in the Supabase SQL editor, after 0005_show_control.sql.
-- Safe to run again before the show: it rebuilds the line-up. It refuses once any act has gone live.
do $$
declare eid uuid; owner_id uuid; st uuid; a uuid;
begin
  select id into owner_id from public.profiles where is_owner order by created_at limit 1;
  select id into eid from public.events where name = {q(EVENT)} and starts_at::date = '{DAY}';
  if eid is null then
    insert into public.events (name, country, city, venue, venue_type, timezone, starts_at, ends_at, ticketed, created_by)
    values ({q(EVENT)}, 'India', 'Hyderabad', '', 'other', 'Asia/Kolkata', {ts('15:30')}, {ts('21:30')}, true, owner_id)
    returning id into eid;
    insert into public.event_departments (event_id, dept_key, enabled) select eid, d.key, true from public.departments d;
    insert into public.items (event_id, dept_key, title, phase, due_at, critical, photo_required, source, sort)
    select eid, t.dept_key, t.title, t.phase,
           (case when t.anchor = 'end' then {ts('21:30')} else {ts('15:30')} end) + make_interval(mins => t.offset_minutes),
           t.critical, t.photo_required, 'template', t.sort
    from public.template_items t;
  end if;
  if exists (select 1 from public.show_slots where event_id = eid and status <> 'upcoming') then
    raise exception 'The show has started (an act is live or done). Not rebuilding the line-up.';
  end if;
  delete from public.show_slots where event_id = eid;
  delete from public.show_artists where event_id = eid;
  delete from public.show_requirements where event_id = eid;
  delete from public.show_stages where event_id = eid;
"""]
for i, (name, (call, hmu, photo, shoot, rec)) in enumerate(ARTISTS.items()):
    out.append(f"  insert into public.show_artists (event_id, name, call_at, hmu_start, hmu_end, photo_start, photo_end, shoot_start, shoot_end, recording, sort) "
               f"values (eid, {q(name)}, {ts(call)}, {ts(hmu[0])}, {ts(hmu[1])}, {ts(photo[0])}, {ts(photo[1])}, {ts(shoot[0])}, {ts(shoot[1])}, {str(rec).lower()}, {i});")
for name, sort, opens, closes, label, slots in STAGES:
    out.append(f"  insert into public.show_stages (event_id, name, sort, opens_at, closes_at, manager_label) values (eid, {q(name)}, {sort}, {ts(opens)}, {ts(closes)}, {q(label)}) returning id into st;")
    for j, (kind, title, artist, s, e, bs, notes) in enumerate(slots):
        art = f"(select id from public.show_artists where event_id = eid and name = {q(artist)})" if artist else "null"
        rec = f"coalesce((select recording from public.show_artists where event_id = eid and name = {q(artist)}), false)" if artist else "false"
        out.append(f"  insert into public.show_slots (event_id, stage_id, sort, kind, title, artist_id, planned_start, planned_end, backstage_at, recording, notes) "
                   f"values (eid, st, {j}, {q(kind)}, {q(title)}, {art}, {ts(s)}, {ts(e)}, {ts(bs)}, {rec}, {q(notes)});")
out.append("  raise notice 'TOCF Hyderabad ready: event %', eid;\nend $$;\n")

path = os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")
open(path, "w").write("\n".join(out))
print("wrote", os.path.normpath(path), sum(len(s[5]) for s in STAGES), "slots,", len(ARTISTS), "artists")
