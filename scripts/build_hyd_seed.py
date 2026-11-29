"""Builds supabase/seed_hyderabad.sql: the TOCF Hyderabad event (29 Nov 2026) and its show control line-up,
taken from the "Call sheet" tab (v4) of Curation - Hyderabad.xlsx. Run: python3 scripts/build_hyd_seed.py"""
import os

DAY = "2026-11-29"
TZ = "+05:30"
EVENT = "TOCF Hyderabad"


def ts(hhmm):
    return "null" if hhmm is None else f"'{DAY} {hhmm}:00{TZ}'::timestamptz"


def q(s):
    return "'" + s.replace("'", "''") + "'"


# name: (call, hmu, photo, shoot, recording)   times "HH:MM" (24h); ranges as (start, end)
# Call sheet v4. Artists marked "On site" take the call time of their first appearance; panelists in
# KVizzing / Lie Hard take that show's call time, and its HMU / photo / shoot sit on the show itself.
G = (None, None)
ARTISTS = {
    "Aadar Malik": ("14:00", ("14:00", "14:20"), ("14:20", "14:40"), ("14:40", "15:30"), False),
    "Mohammad Hussain": ("14:10", ("14:10", "14:30"), ("14:30", "14:50"), ("14:50", "15:40"), True),
    "Vaibhav Sethia": ("13:20", ("13:20", "13:40"), ("13:40", "14:00"), ("14:00", "14:50"), True),
    "Rohit Swain": ("14:35", ("14:35", "14:55"), ("14:55", "15:15"), ("15:15", "16:05"), False),
    "Rajasekhar Mamidanna": ("13:30", ("13:30", "13:50"), ("13:50", "14:10"), ("14:10", "15:00"), False),
    "Nesan David": ("15:15", ("15:15", "15:35"), ("15:35", "15:55"), ("15:55", "16:45"), False),
    "Sai Kiran": ("15:30", ("15:30", "15:50"), ("15:50", "16:10"), ("16:10", "17:00"), False),
    "Anirban Dasgupta": ("15:45", ("15:45", "16:05"), ("16:05", "16:25"), ("16:25", "17:15"), False),
    "Urooj Ashfaq": ("13:48", G, G, G, False),
    "Pratyush Chaubey": ("14:55", G, G, G, False),
    "Ravi Gupta": ("17:15", ("17:15", "17:35"), ("17:35", "17:55"), ("17:55", "18:45"), False),
    "Swati Sachdeva": ("17:45", ("17:45", "18:05"), ("18:05", "18:25"), ("18:25", "19:15"), False),
    "Gaurav Kapoor": ("14:55", G, G, G, False),
    "Abhishek Kumar": ("13:48", G, G, G, False),
    "Biswa Kalyan Rath": ("18:55", ("18:55", "19:15"), ("19:15", "19:35"), ("19:35", "20:25"), False),
    "Tushar Basra": ("13:15", ("13:15", "13:35"), ("13:35", "13:55"), ("13:55", "14:45"), False),
    "KVizzing (Kumar Varun)": ("13:48", ("13:48", "14:18"), ("14:18", "14:48"), ("14:48", "15:18"), False),
    "Lie Hard (Gaurav Kapoor)": ("14:55", ("14:55", "15:25"), ("15:25", "15:55"), ("15:55", "16:25"), False),
    "Nishant Suri": ("14:55", G, G, G, False),
    "Rahul S": ("13:48", G, G, G, False),
    "Nitin Mandal": ("15:55", ("15:55", "16:15"), ("16:15", "16:35"), ("16:35", "17:25"), True),
    "Tarang Hardikar": ("16:15", ("16:15", "16:35"), ("16:35", "16:55"), ("16:55", "17:45"), True),
    "Srijan Kaushik": ("16:50", ("16:50", "17:10"), ("17:10", "17:30"), ("17:30", "18:20"), True),
}
# names used in the first line-up, renamed so ticks already made carry over
RENAMES = {"Raj Shekhar": "Rajasekhar Mamidanna", "Anirban": "Anirban Dasgupta", "Urooj": "Urooj Ashfaq"}

# (kind, title, artist or None, start, end, backstage, notes)
def bs(t, lead=10):
    """backstage call: 10 min before the slot (the day-schedule sheet gives no backstage times)"""
    h, m = map(int, t.split(":")); m = h * 60 + m - lead
    return f"{m // 60:02d}:{m % 60:02d}"

# Day schedule sheet (29 Nov, 2:33 PM). (kind, title, artist or None, start, end, notes); backstage = start - 10 min
MAIN_ = [
    ("host", "Aadar Malik (host)", "Aadar Malik", "16:00", "16:08", "Hyderabad Home Turf"),
    ("set", "Mohammad Hussain", "Mohammad Hussain", "16:08", "16:20", ""),
    ("set", "Sai Kiran", "Sai Kiran", "16:20", "16:32", "Sheet also lists him at 5:38 in The Gala with no time: 'need to add his slot'"),
    ("set", "Rohit Swain", "Rohit Swain", "16:32", "16:44", "Then The Pit at 5:52"),
    ("set", "Rajasekhar Mamidanna", "Rajasekhar Mamidanna", "16:44", "17:04", "On site from his 3:25 Pit set"),
    ("host_link", "Aadar Malik – back", "Aadar Malik", "17:30", "17:38", "The Gala · sheet has nothing 5:04–5:30"),
    ("set", "Nesan David", "Nesan David", "17:38", "17:48", "Also The Pit 3:20 and 5:47 (clashes with this set)"),
    ("set", "Vaibhav Sethia", "Vaibhav Sethia", "17:48", "18:03", ""),
    ("set", "Pratyush Chaubey", "Pratyush Chaubey", "18:03", "18:18", ""),
    ("set", "Anirban Dasgupta", "Anirban Dasgupta", "18:18", "18:33", "Surprise act on The Pit at 4:20"),
    ("set", "Urooj Ashfaq", "Urooj Ashfaq", "18:33", "18:53", "KVizzing 3:35, surprise act on The Pit 6:07"),
    ("break", "Break", None, "18:53", "19:35", "Sheet: break 15–20 min"),
    ("host_link", "Aadar Malik – back", "Aadar Malik", "19:35", "19:40", "Double Bill"),
    ("set", "Ravi Gupta", "Ravi Gupta", "19:40", "20:10", "Surprise act on The Pit at 6:17"),
    ("set", "Swati Sachdeva", "Swati Sachdeva", "20:10", "20:20", ""),
    ("set", "Gaurav Kapoor", "Gaurav Kapoor", "20:20", "20:50", ""),
    ("host_link", "Aadar Malik – back", "Aadar Malik", "20:50", "20:55", "Headliner"),
    ("set", "Abhishek Kumar", "Abhishek Kumar", "20:55", "21:15", "Headliner"),
    ("set", "Biswa Kalyan Rath", "Biswa Kalyan Rath", "21:15", "21:55", "Headliner · closing · surprise act on The Pit at 5:15"),
]
PIT_ = [
    ("host", "Tushar Basra (host) – open", "Tushar Basra", "15:15", "15:20", ""),
    ("set", "Nesan David", "Nesan David", "15:20", "15:25", ""),
    ("set", "Rajasekhar Mamidanna", "Rajasekhar Mamidanna", "15:25", "15:35", "Then Main Stage at 4:44"),
    ("show", "KVizzing – Kumar Varun", "KVizzing (Kumar Varun)", "15:35", "16:20", "ft. Urooj Ashfaq, Abhishek Kumar, Rahul S"),
    ("set", "Surprise act – Anirban Dasgupta", "Anirban Dasgupta", "16:20", "16:30", "Surprise act"),
    ("show", "Lie Hard – Gaurav Kapoor", "Lie Hard (Gaurav Kapoor)", "16:30", "17:15", "Panel as per call sheet: Nishant Suri, Pratyush Chaubey, Vaibhav Sethia"),
    ("set", "Surprise act – Biswa Kalyan Rath", "Biswa Kalyan Rath", "17:15", "17:27", "Surprise act"),
    ("set", "Nitin Mandal", "Nitin Mandal", "17:27", "17:32", ""),
    ("set", "Surprise act – Aadar Malik (musical)", "Aadar Malik", "17:32", "17:42", "Surprise act"),
    ("set", "Tarang Hardikar", "Tarang Hardikar", "17:42", "17:47", ""),
    ("set", "Nesan David", "Nesan David", "17:47", "17:52", "Clashes with his Main Stage set 5:38–5:48"),
    ("set", "Rohit Swain", "Rohit Swain", "17:52", "18:02", "On site from his Main Stage set"),
    ("set", "Srijan Kaushik", "Srijan Kaushik", "18:02", "18:07", ""),
    ("set", "Surprise act – Urooj Ashfaq", "Urooj Ashfaq", "18:07", "18:17", "Surprise act"),
    ("set", "Surprise act – Ravi Gupta", "Ravi Gupta", "18:17", "18:32", "Surprise act"),
]
MAIN = [(k, t, a, s, e, None if k == "break" else bs(s), n) for k, t, a, s, e, n in MAIN_]
PIT = [(k, t, a, s, e, bs(s), n) for k, t, a, s, e, n in PIT_]
STAGES = [("Main Stage", 1, "16:00", "21:55", "Manmeet Singh", MAIN), ("The Pit", 2, "15:15", "18:32", "Siddhant Chalana", PIT)]
EV_START, EV_END = "15:15", "21:55"

out = [f"""-- TOCF Hyderabad · 29 Nov 2026 · show control line-up (from the Call sheet). Generated by scripts/build_hyd_seed.py.
-- Run once in the Supabase SQL editor, after 0005_show_control.sql.
-- Safe to run again before the show: it updates the line-up and keeps stages, requirements, stage managers
-- and liaison ticks. Mid-show, acts already live or done are kept and only upcoming ones are rebuilt.
do $$
declare eid uuid; owner_id uuid; st uuid; a uuid;
begin
  select id into owner_id from public.profiles where is_owner order by created_at limit 1;
  select id into eid from public.events where name = {q(EVENT)} and starts_at::date = '{DAY}';
  if eid is null then
    insert into public.events (name, country, city, venue, venue_type, timezone, starts_at, ends_at, ticketed, created_by)
    values ({q(EVENT)}, 'India', 'Hyderabad', '', 'other', 'Asia/Kolkata', {ts(EV_START)}, {ts(EV_END)}, true, owner_id)
    returning id into eid;
    insert into public.event_departments (event_id, dept_key, enabled) select eid, d.key, true from public.departments d;
    insert into public.items (event_id, dept_key, title, phase, due_at, critical, photo_required, source, sort)
    select eid, t.dept_key, t.title, t.phase,
           (case when t.anchor = 'end' then {ts(EV_END)} else {ts(EV_START)} end) + make_interval(mins => t.offset_minutes),
           t.critical, t.photo_required, 'template', t.sort
    from public.template_items t;
  end if;
  -- upcoming slots are rebuilt (their stage checks come back with them). Acts already live, done or skipped
  -- are kept as they are, so this can run mid-show. Stages, requirements, invited stage managers and the
  -- artists' liaison ticks are kept.
  update public.events set starts_at = {ts(EV_START)}, ends_at = {ts(EV_END)} where id = eid;
  delete from public.show_slots where event_id = eid and status = 'upcoming';
"""]
for old, new in RENAMES.items():
    out.append(f"  update public.show_artists set name = {q(new)} where event_id = eid and name = {q(old)} "
               f"and not exists (select 1 from public.show_artists where event_id = eid and name = {q(new)});")
names = ", ".join(q(n) for n in ARTISTS)
out.append(f"  delete from public.show_artists where event_id = eid and name not in ({names});")
for i, (name, (call, hmu, photo, shoot, rec)) in enumerate(ARTISTS.items()):
    out.append(f"  insert into public.show_artists (event_id, name, call_at, hmu_start, hmu_end, photo_start, photo_end, shoot_start, shoot_end, recording, sort) "
               f"values (eid, {q(name)}, {ts(call)}, {ts(hmu[0])}, {ts(hmu[1])}, {ts(photo[0])}, {ts(photo[1])}, {ts(shoot[0])}, {ts(shoot[1])}, {str(rec).lower()}, {i}) "
               f"on conflict (event_id, name) do update set call_at = excluded.call_at, hmu_start = excluded.hmu_start, hmu_end = excluded.hmu_end, "
               f"photo_start = excluded.photo_start, photo_end = excluded.photo_end, shoot_start = excluded.shoot_start, shoot_end = excluded.shoot_end, "
               f"recording = excluded.recording, sort = excluded.sort;")
for name, sort, opens, closes, label, slots in STAGES:
    out.append(f"  select id into st from public.show_stages where event_id = eid and name = {q(name)};")
    out.append(f"  if st is null then insert into public.show_stages (event_id, name, sort, opens_at, closes_at, manager_label) values (eid, {q(name)}, {sort}, {ts(opens)}, {ts(closes)}, {q(label)}) returning id into st;")
    out.append(f"  else update public.show_stages set sort = {sort}, opens_at = {ts(opens)}, closes_at = {ts(closes)}, manager_label = {q(label)} where id = st; end if;")
    for j, (kind, title, artist, s, e, bs, notes) in enumerate(slots):
        art = f"(select id from public.show_artists where event_id = eid and name = {q(artist)})" if artist else "null"
        rec = f"coalesce((select recording from public.show_artists where event_id = eid and name = {q(artist)}), false)" if artist else "false"
        out.append(f"  insert into public.show_slots (event_id, stage_id, sort, kind, title, artist_id, planned_start, planned_end, backstage_at, recording, notes) "
                   f"select eid, st, {j}, {q(kind)}, {q(title)}, {art}, {ts(s)}, {ts(e)}, {ts(bs)}, {rec}, {q(notes)} "
                   f"where not exists (select 1 from public.show_slots x where x.stage_id = st and x.title = {q(title)} and x.status <> 'upcoming' "
                   f"and abs(extract(epoch from x.planned_start - {ts(s)})) < 3600);")
    out.append("  st := null;")
out.append("  raise notice 'TOCF Hyderabad ready: event %', eid;\nend $$;\n")

path = os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")
open(path, "w").write("\n".join(out))
print("wrote", os.path.normpath(path), sum(len(s[5]) for s in STAGES), "slots,", len(ARTISTS), "artists")
