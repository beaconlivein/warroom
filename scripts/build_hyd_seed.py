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
    "Surprise Act 1 (TBC)": ("14:35", ("14:35", "14:55"), ("14:55", "15:15"), ("15:15", "16:05"), False),
    "Surprise Act 2 (TBC)": ("15:40", ("15:40", "16:00"), ("16:00", "16:20"), ("16:20", "17:10"), False),
    "Nitin Mandal": ("15:55", ("15:55", "16:15"), ("16:15", "16:35"), ("16:35", "17:25"), True),
    "Surprise Act 3 (TBC)": ("16:05", ("16:05", "16:25"), ("16:25", "16:45"), ("16:45", "17:35"), False),
    "Tarang Hardikar": ("16:15", ("16:15", "16:35"), ("16:35", "16:55"), ("16:55", "17:45"), True),
    "Srijan Kaushik": ("16:50", ("16:50", "17:10"), ("17:10", "17:30"), ("17:30", "18:20"), True),
    "Surprise Act 4 (TBC)": ("17:00", ("17:00", "17:20"), ("17:20", "17:40"), ("17:40", "18:30"), False),
    "Surprise Act 5 (TBC)": ("17:10", ("17:10", "17:30"), ("17:30", "17:50"), ("17:50", "18:40"), False),
}
# names used in the first line-up, renamed so ticks already made carry over
RENAMES = {"Raj Shekhar": "Rajasekhar Mamidanna", "Anirban": "Anirban Dasgupta", "Urooj": "Urooj Ashfaq",
           "Act 2 (TBC)": "Surprise Act 1 (TBC)", "Act 4 (TBC)": "Surprise Act 2 (TBC)"}

# (kind, title, artist or None, start, end, backstage, notes)
MAIN = [
    ("host", "Aadar Malik (host)", "Aadar Malik", "16:00", "16:10", "15:50", "Hyderabad Home Turf"),
    ("set", "Mohammad Hussain", "Mohammad Hussain", "16:10", "16:22", "16:00", "Then The Pit at 6:31"),
    ("set", "Vaibhav Sethia", "Vaibhav Sethia", "16:22", "16:37", "16:10", "On site from his 3:20 Pit set · then Lie Hard 4:55"),
    ("set", "Rohit Swain", "Rohit Swain", "16:37", "16:49", "16:25", "Then The Pit at 6:41"),
    ("set", "Rajasekhar Mamidanna", "Rajasekhar Mamidanna", "16:49", "17:09", "16:35", "On site from his 3:30 Pit set"),
    # call sheet starts this at 5:08, 1 min before Rajasekhar ends; starts at 5:09 here so it isn't shown 1 min late
    ("host_link", "Aadar Malik – back", "Aadar Malik", "17:09", "17:18", "16:55", "The Gala"),
    ("set", "Nesan David", "Nesan David", "17:18", "17:33", "17:05", "Then The Pit at 6:26"),
    ("set", "Sai Kiran", "Sai Kiran", "17:33", "17:48", "17:20", ""),
    ("set", "Anirban Dasgupta", "Anirban Dasgupta", "17:48", "18:03", "17:35", ""),
    ("set", "Urooj Ashfaq", "Urooj Ashfaq", "18:03", "18:23", "17:50", "On site from KVizzing"),
    ("break", "Break", None, "18:23", "19:00", None, ""),
    ("set", "Pratyush Chaubey", "Pratyush Chaubey", "19:00", "19:15", "18:50", "Double Bill · on site from Lie Hard"),
    ("set", "Ravi Gupta", "Ravi Gupta", "19:15", "19:45", "19:05", "Headliner"),
    ("set", "Swati Sachdeva", "Swati Sachdeva", "19:45", "19:57", "19:35", ""),
    ("set", "Gaurav Kapoor", "Gaurav Kapoor", "19:57", "20:27", "19:45", "Headliner · on site from Lie Hard"),
    ("host_link", "Aadar Malik – back", "Aadar Malik", "20:27", "20:37", "20:15", "Headliner"),
    ("set", "Abhishek Kumar", "Abhishek Kumar", "20:37", "20:57", "20:25", "Headliner · on site from KVizzing"),
    ("set", "Biswa Kalyan Rath", "Biswa Kalyan Rath", "20:57", "21:37", "20:45", "Headliner · closing"),
]
PIT = [
    ("host", "Tushar Basra (host) – open", "Tushar Basra", "15:15", "15:20", "15:05", ""),
    ("set", "Vaibhav Sethia", "Vaibhav Sethia", "15:20", "15:30", "15:10", "Then Main Stage 4:22 and Lie Hard 4:55"),
    ("set", "Rajasekhar Mamidanna", "Rajasekhar Mamidanna", "15:30", "15:40", "15:20", "Then Main Stage at 4:49"),
    ("changeover", "Changeover (host)", None, "15:40", "15:48", None, ""),
    ("show", "KVizzing – Kumar Varun", "KVizzing (Kumar Varun)", "15:48", "16:33", "15:33", "ft. Abhishek Kumar, Urooj Ashfaq, surprise panelist"),
    ("changeover", "Changeover (host)", None, "16:33", "16:37", None, ""),
    ("set", "Surprise Act 1 (TBC)", "Surprise Act 1 (TBC)", "16:37", "16:47", "16:25", ""),
    ("changeover", "Changeover (host)", None, "16:47", "16:55", None, ""),
    ("show", "Lie Hard – Gaurav Kapoor", "Lie Hard (Gaurav Kapoor)", "16:55", "17:40", "16:40", "ft. Nishant Suri, Pratyush Chaubey, Vaibhav Sethia"),
    ("changeover", "Changeover (host)", None, "17:40", "17:44", None, ""),
    ("set", "Surprise Act 2 (TBC)", "Surprise Act 2 (TBC)", "17:44", "17:56", "17:30", ""),
    ("set", "Nitin Mandal", "Nitin Mandal", "17:56", "18:06", "17:45", ""),
    ("set", "Surprise Act 3 (TBC)", "Surprise Act 3 (TBC)", "18:06", "18:16", "17:55", ""),
    ("set", "Tarang Hardikar", "Tarang Hardikar", "18:16", "18:26", "18:05", ""),
    ("set", "Nesan David", "Nesan David", "18:26", "18:31", "18:15", "On site from his Main Stage set"),
    ("set", "Mohammad Hussain", "Mohammad Hussain", "18:31", "18:41", "18:20", "On site from his Main Stage set"),
    ("set", "Rohit Swain", "Rohit Swain", "18:41", "18:51", "18:30", "On site from his Main Stage set"),
    ("set", "Srijan Kaushik", "Srijan Kaushik", "18:51", "19:01", "18:40", ""),
    ("set", "Surprise Act 4 (TBC)", "Surprise Act 4 (TBC)", "19:01", "19:11", "18:50", ""),
    ("set", "Surprise Act 5 (TBC)", "Surprise Act 5 (TBC)", "19:11", "19:26", "19:00", ""),
]
STAGES = [("Main Stage", 1, "16:00", "21:37", "Manmeet Singh", MAIN), ("The Pit", 2, "15:15", "19:26", "Siddhant Chalana", PIT)]
EV_START, EV_END = "15:15", "21:37"

out = [f"""-- TOCF Hyderabad · 29 Nov 2026 · show control line-up (from the Call sheet). Generated by scripts/build_hyd_seed.py.
-- Run once in the Supabase SQL editor, after 0005_show_control.sql.
-- Safe to run again before the show: it updates the line-up and keeps stages, requirements, stage managers
-- and liaison ticks. It refuses once any act has gone live.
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
  if exists (select 1 from public.show_slots where event_id = eid and status <> 'upcoming') then
    raise exception 'The show has started (an act is live or done). Not rebuilding the line-up.';
  end if;
  -- slots are rebuilt (their stage checks come back with them); stages, requirements, invited stage
  -- managers and the artists' liaison ticks are kept.
  update public.events set starts_at = {ts(EV_START)}, ends_at = {ts(EV_END)} where id = eid;
  delete from public.show_slots where event_id = eid;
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
                   f"values (eid, st, {j}, {q(kind)}, {q(title)}, {art}, {ts(s)}, {ts(e)}, {ts(bs)}, {rec}, {q(notes)});")
    out.append("  st := null;")
out.append("  raise notice 'TOCF Hyderabad ready: event %', eid;\nend $$;\n")

path = os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")
open(path, "w").write("\n".join(out))
print("wrote", os.path.normpath(path), sum(len(s[5]) for s in STAGES), "slots,", len(ARTISTS), "artists")
