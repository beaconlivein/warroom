"""Show control end-to-end test in a real browser against the local stack, with the Hyderabad line-up moved to "now".
Run: python3 tests/show_e2e.py   (app on :5173, gateway on :54321, seed_hyderabad.sql applied)"""
import email, glob, os, re, subprocess, sys, time
from playwright.sync_api import sync_playwright

APP = os.environ.get("APP", "http://127.0.0.1:5173")
MAIL = "/opt/bwr/mail"
SHOTS = os.environ.get("SHOTS", "/tmp/claude-0/bwr-shots")
os.makedirs(SHOTS, exist_ok=True)
SEED = os.path.join(os.path.dirname(__file__), "..", "supabase", "seed_hyderabad.sql")
RUN = str(int(time.time()))[-6:]
OWNER, SM1, SM2, LIA = "owner@beacon.test", f"sm1-{RUN}@beacon.test", f"sm2-{RUN}@beacon.test", f"lia-{RUN}@beacon.test"
results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  -> {detail}"))


def psql(sql):
    return subprocess.run(["psql", "-h", "localhost", "-p", "54322", "-U", "postgres", "-Atc", sql], capture_output=True, text=True).stdout.strip()


def code_for(addr, since):
    for _ in range(40):
        files = [f for f in sorted(glob.glob(f"{MAIL}/*_{addr.replace('@', '_at_')}.eml")) if int(os.path.basename(f).split("_")[0]) >= since]
        if files:
            msg = email.message_from_bytes(open(files[-1], "rb").read())
            body = "".join(p.get_payload(decode=True).decode("utf8", "ignore") for p in msg.walk() if p.get_content_type() in ("text/plain", "text/html"))
            m = re.search(r"code:\s*(\d{6})", body) or re.search(r"\b(\d{6})\b", body)
            if m:
                return m.group(1)
        time.sleep(0.25)
    raise RuntimeError(f"no code email for {addr}")


def login(page, addr):
    since = int(time.time() * 1000) - 1000
    page.goto(APP)
    page.get_by_label("Email", exact=True).fill(addr)
    page.get_by_role("button", name="Email me a sign-in code").click()
    page.get_by_label("Code").wait_for()
    page.get_by_label("Code").fill(code_for(addr, since))
    page.get_by_role("button", name="Sign in").click()


# fresh line-up, shifted so the first Main Stage act was due 10 minutes ago
psql("update show_slots set status='upcoming', actual_start=null, actual_end=null")
subprocess.run(["psql", "-h", "localhost", "-p", "54322", "-U", "postgres", "-q", "-f", SEED], capture_output=True, check=True)
EID = psql("select id from events where name = 'TOCF Hyderabad'")
delta = psql(f"select extract(epoch from (now() - interval '10 minutes') - min(planned_start))::int from show_slots s join show_stages st on st.id = s.stage_id where st.name = 'Main Stage' and s.event_id = '{EID}'")
psql(f"""update show_slots set planned_start = planned_start + interval '{delta} seconds', planned_end = planned_end + interval '{delta} seconds',
        backstage_at = backstage_at + interval '{delta} seconds' where event_id = '{EID}';
     update show_artists set call_at = call_at + interval '{delta} seconds', hmu_start = hmu_start + interval '{delta} seconds', hmu_end = hmu_end + interval '{delta} seconds',
        photo_start = photo_start + interval '{delta} seconds', photo_end = photo_end + interval '{delta} seconds',
        shoot_start = shoot_start + interval '{delta} seconds', shoot_end = shoot_end + interval '{delta} seconds' where event_id = '{EID}';
     update show_stages set opens_at = opens_at + interval '{delta} seconds', closes_at = closes_at + interval '{delta} seconds' where event_id = '{EID}';
     delete from auth.users where email ~ '^(sm1|sm2|lia)-[0-9]+@beacon.test$';""")

with sync_playwright() as p:
    browser = p.chromium.launch()

    def ctx(w, h, mobile=False):
        c = browser.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile)
        c.route(re.compile(r"fonts\.(googleapis|gstatic)\.com"), lambda r: r.abort())
        return c

    errors = []
    owner = ctx(1600, 1000).new_page(); owner.on("pageerror", lambda e: errors.append(f"owner: {e}"))
    login(owner, OWNER)
    owner.get_by_role("link", name="New event").wait_for()

    # --- owner adds the crew ---
    owner.goto(f"{APP}/e/{EID}/people")
    owner.get_by_role("heading", name="Show crew").wait_for()
    forms = owner.locator("form", has=owner.get_by_role("button", name="Add stage manager"))
    ok("two stage manager invite forms (one per stage)", forms.count() == 2, forms.count())
    forms.nth(0).get_by_label("Email", exact=True).fill(SM1); forms.nth(0).get_by_label("Name").fill("Stage Manager 1")
    forms.nth(0).get_by_role("button", name="Add stage manager").click()
    owner.wait_for_selector(f"text=Invite emailed to {SM1}")
    forms.nth(1).get_by_label("Email", exact=True).fill(SM2); forms.nth(1).get_by_label("Name").fill("Stage Manager 2")
    forms.nth(1).get_by_role("button", name="Add stage manager").click()
    owner.wait_for_selector(f"text=Invite emailed to {SM2}")
    lf = owner.locator("form", has=owner.get_by_role("button", name="Add liaison"))
    lf.get_by_label("Email", exact=True).fill(LIA); lf.get_by_label("Name").fill("Liaison Lead")
    lf.get_by_role("button", name="Add liaison").click()
    owner.wait_for_selector(f"text=Invite emailed to {LIA}")
    ok("crew listed with their stage", owner.get_by_text("Stage manager · Main Stage").is_visible() and owner.get_by_text("Stage manager · The Pit").is_visible())
    owner.screenshot(path=f"{SHOTS}/show-people.png", full_page=True)

    # --- owner war room Show tab ---
    owner.goto(f"{APP}/e/{EID}/show")
    owner.get_by_role("heading", name="Main Stage").wait_for()
    ok("war room shows both stages", owner.get_by_role("heading", name="The Pit").is_visible())
    try:
        owner.wait_for_selector("text=min behind", timeout=10000)
    except Exception:
        owner.screenshot(path=f"{SHOTS}/show-debug.png", full_page=True)
        print("DEBUG", owner.locator(".stagecard").first.inner_text())
        raise
    ok("Main Stage shows it is behind (first act not live yet)", owner.locator(".stagecard", has_text="Main Stage").locator(".behind").inner_text().endswith("min behind"))
    owner.screenshot(path=f"{SHOTS}/show-wall-before.png", full_page=True)
    # side by side: at least one time row has acts on both stages
    both = owner.locator(".tl-row").evaluate_all("rows => rows.filter(r => [...r.querySelectorAll('.tl-cell')].every(c => c.children.length > 0)).length")
    ok("timeline puts both stages side by side on shared rows", both >= 1, both)
    picks = owner.locator("#bwr-names option").evaluate_all("o => o.map(x => x.value)")
    ok("search box has a pick list of artists and acts", "Swati Sachdeva" in picks and "Tushar Basra" in picks and "Break" not in picks, picks[:5])
    owner.get_by_label("Search artist or act").fill("swati"); owner.wait_for_timeout(300)
    ok("search finds Swati only", owner.locator(".ros-row").count() == 1 and "Swati" in owner.locator(".ros-row").first.inner_text(), owner.locator(".ros-row").count())
    owner.get_by_role("button", name="Clear").click(); owner.wait_for_timeout(300)
    owner.get_by_label("Stage filter").select_option(label="The Pit"); owner.wait_for_timeout(300)
    ok("stage filter: only The Pit", owner.get_by_text("Swati Sachdeva").count() == 0 and owner.get_by_text("Tushar Basra").count() > 0)
    owner.get_by_label("Stage filter").select_option(label="All stages")
    opts = owner.get_by_label("Time filter").locator("option").all_inner_texts()
    ok("time filter lists hour buckets", len(opts) >= 5 and opts[0] == "All times", opts)
    owner.get_by_label("Time filter").select_option(index=1); owner.wait_for_timeout(300)
    n_hour = owner.locator(".ros-row").count()
    ok("time filter narrows the list", 0 < n_hour < 34, n_hour)
    owner.get_by_label("Time filter").select_option(label="All times")
    owner.get_by_label("Status filter").select_option("overdue"); owner.wait_for_timeout(300)
    ok("overdue filter: Aadar (start passed) shown, Ravi (later) not", owner.get_by_text("Aadar Malik (host)").count() >= 1 and owner.locator(".ros-row", has_text="Ravi Gupta").count() == 0)
    owner.get_by_role("button", name="Clear").click()

    # --- stage manager 1 on a phone ---
    sm1 = ctx(390, 844, True).new_page(); sm1.on("pageerror", lambda e: errors.append(f"sm1: {e}"))
    login(sm1, SM1)
    sm1.get_by_text("TOCF Hyderabad").first.click()
    sm1.get_by_role("button", name="Go live").wait_for()
    ok("SM1 sees Main Stage", sm1.get_by_text("Main Stage · TOCF Hyderabad").is_visible())
    ok("SM1 does not see The Pit acts", sm1.get_by_text("Tushar Basra").count() == 0 and sm1.get_by_text("Tarang Hardikar").count() == 0)
    ok("SM1 has no war room tabs", sm1.get_by_role("link", name="War room").count() == 0 and sm1.get_by_role("link", name="Incidents").count() == 0)
    ok("SM1 sees next act Aadar Malik", "Aadar Malik (host)" in sm1.locator(".nowcard").inner_text())
    sm1.screenshot(path=f"{SHOTS}/show-sm1-before.png", full_page=True)
    sm1.get_by_role("button", name="Go live").click()
    sm1.get_by_role("button", name="Off stage").wait_for()
    ok("Go live: Aadar Malik live", "Aadar Malik (host)" in sm1.locator(".nowcard").inner_text() and psql(f"select status from show_slots where event_id='{EID}' and title='Aadar Malik (host)'") == "live")
    # stage now 10 min behind: next acts shifted
    sm1.wait_for_selector(".ros-row .late")
    shifted = sm1.locator(".ros-row.st-upcoming .late").first.inner_text()
    ok("remaining acts shifted and marked late (+10 min)", shifted.startswith("+1"), shifted)
    owner.reload(); owner.get_by_role("heading", name="Main Stage").wait_for(); owner.wait_for_timeout(1000)
    ok("war room sees Main Stage 10 min behind while the late act is live", owner.locator(".stagecard", has_text="Main Stage").locator(".behind").inner_text() == "10 min behind",
       owner.locator(".stagecard", has_text="Main Stage").locator(".behind").inner_text())
    ok("war room shows Aadar live", "Aadar Malik (host)" in owner.locator(".stagecard", has_text="Main Stage").inner_text())
    # backstage check for Sai Kiran (own stage) — tap it
    sai = sm1.locator(".ros-row", has_text="Sai Kiran").first
    sai.get_by_role("button", name=re.compile("Backstage")).click()
    sm1.wait_for_timeout(800)
    ok("SM1 ticks Sai Kiran at backstage", psql(f"select t.done from show_tasks t join show_slots s on s.id=t.slot_id where s.event_id='{EID}' and s.title='Sai Kiran' and t.kind='backstage' and s.stage_id=(select id from show_stages where event_id='{EID}' and name='Main Stage')") == "t")
    hidden = [k for k in ("Call", "Arrived", "HMU", "Photo", "Shoot") if sai.get_by_role("button", name=re.compile(rf"^{k}\b")).count()]
    ok("SM1 row shows no artist Call / Arrived / HMU / Photo / Shoot checks", not hidden, hidden)
    sm1.get_by_role("button", name="Raise incident").click()
    dlg = sm1.get_by_role("dialog")
    ok("SM raise-incident form prefills the stage", dlg.get_by_label("Where (stage, gate, grid square)").input_value() == "Main Stage")
    dlg.get_by_label("What happened").fill("E2E mic failure")
    dlg.get_by_role("button", name=re.compile("^Raise")).click(); sm1.wait_for_timeout(1500)
    ok("SM1 raises an incident", psql(f"select count(*) from incidents where event_id='{EID}' and title='E2E mic failure' and location='Main Stage'") == "1")
    psql(f"delete from incidents where title='E2E mic failure'")
    md = sm1.locator(".ros-row", has_text="Mohammad Hussain")
    ok("recording act shows recording checks", md.get_by_text("● Rec").is_visible() and md.get_by_role("button", name=re.compile("Rec on")).is_visible())
    sm_picks = sm1.locator("#bwr-names option").evaluate_all("o => o.map(x => x.value)")
    ok("stage manager pick list has only their stage", "Swati Sachdeva" in sm_picks and "Tushar Basra" not in sm_picks, sm_picks[:5])
    sm1.get_by_label("Search artist or act").fill("swati"); sm1.wait_for_timeout(300)
    ok("stage manager search finds Swati only", sm1.locator(".ros-row").count() == 1)
    sm1.get_by_label("Search artist or act").fill("tushar"); sm1.wait_for_timeout(300)
    ok("stage manager search cannot find the other stage's act", sm1.locator(".ros-row").count() == 0)
    sm1.get_by_role("button", name="Clear").click(); sm1.wait_for_timeout(300)
    sm1.get_by_role("button", name="Off stage").click()
    sm1.wait_for_timeout(800)
    ok("Off stage: Aadar done", psql(f"select status from show_slots where event_id='{EID}' and title='Aadar Malik (host)'") == "done")
    sm1.get_by_role("button", name=re.compile("^Needs attention")).click()
    sdlg = sm1.get_by_role("dialog"); sdlg.wait_for()
    ok("stage manager's list has only their own stage items", sdlg.get_by_text("Tushar Basra").count() == 0 and sdlg.get_by_text(re.compile("HMU|Hair|Photoshoot|Call artist|Arrived at venue")).count() == 0)
    sdlg.get_by_role("button", name="Close").click()
    sm1.get_by_role("link", name=re.compile("Requirements")).click()
    sm1.get_by_label("New requirement").fill("2 handheld mics and a stool")
    sm1.get_by_role("button", name="Add").click()
    sm1.wait_for_selector("text=2 handheld mics and a stool")
    ok("SM1 adds a stage requirement", psql(f"select count(*) from show_requirements where event_id='{EID}'") == "1")
    sm1.screenshot(path=f"{SHOTS}/show-sm1-after.png", full_page=True)

    # --- stage manager 2 sees only The Pit and not Main's requirement ---
    sm2 = ctx(390, 844, True).new_page(); sm2.on("pageerror", lambda e: errors.append(f"sm2: {e}"))
    login(sm2, SM2)
    sm2.get_by_text("TOCF Hyderabad").first.click()
    sm2.get_by_text("The Pit · TOCF Hyderabad").wait_for()
    ok("SM2 sees Pit acts, not Main acts", sm2.get_by_text("Tushar Basra").count() > 0 and sm2.get_by_text("Swati Sachdeva").count() == 0)
    sm2.get_by_role("link", name=re.compile("Requirements")).click()
    ok("SM2 cannot see Main requirement", sm2.get_by_text("2 handheld mics").count() == 0)

    # --- liaison ---
    lia = ctx(390, 844, True).new_page(); lia.on("pageerror", lambda e: errors.append(f"lia: {e}"))
    login(lia, LIA)
    lia.get_by_text("TOCF Hyderabad").first.click()
    lia.get_by_text("Artist liaison · TOCF Hyderabad").wait_for()
    swati = lia.locator(".card", has_text="Swati Sachdeva")
    swati.get_by_role("button", name=re.compile("HMU")).wait_for()
    ok("liaison sees Swati with HMU check", swati.get_by_role("button", name=re.compile("HMU")).is_visible())
    ok("liaison sees Swati's shifted stage time", "Main Stage" in swati.inner_text())
    swati.get_by_role("button", name=re.compile("HMU")).click()
    lia.wait_for_timeout(800)
    ok("liaison ticks Swati HMU", psql(f"select done from show_tasks t join show_artists a on a.id=t.artist_id where a.event_id='{EID}' and a.name='Swati Sachdeva' and t.kind='hmu'") == "t")
    swati.get_by_role("button", name=re.compile("Arrived")).click()
    lia.wait_for_timeout(800)
    ok("liaison ticks Swati arrived at venue", psql(f"select done from show_tasks t join show_artists a on a.id=t.artist_id where a.event_id='{EID}' and a.name='Swati Sachdeva' and t.kind='arrival'") == "t")
    ok("liaison sees Call and Arrived as separate checks", swati.get_by_role("button", name=re.compile(r"^Call\b")).count() == 1)
    onst = swati.get_by_role("button", name=re.compile("On stage"))
    ok("liaison sees On stage / Set done for the artist, view only", onst.count() == 1 and "ro" in (onst.get_attribute("class") or ""))
    ok("liaison has no Go live buttons", lia.get_by_role("button", name="Go live").count() == 0)
    lia.screenshot(path=f"{SHOTS}/show-liaison.png", full_page=True)

    # --- war room sees it all, live ---
    owner.goto(f"{APP}/e/{EID}/show")
    owner.get_by_role("heading", name="Main Stage").wait_for()
    owner.wait_for_timeout(1500)
    # host slot is 8 min, went live 10 min late and ended at once: next act is ~2 min late, not 10
    mt = owner.locator(".stagecard", has_text="Main Stage").inner_text()
    ok("war room: Main Stage mostly caught up after the short set", bool(re.search(r"On time|\b[1-3] min behind", mt)), mt)
    ok("war room counts the open requirement", "1 req open" in owner.locator(".stagecard", has_text="Needs attention").inner_text())
    owner.get_by_role("button", name=re.compile("^Needs attention")).click()
    dlg = owner.get_by_role("dialog")
    dlg.wait_for()
    ok("Needs attention opens the list", dlg.get_by_text(re.compile("Urgent|Late")).count() >= 1 and dlg.get_by_text("2 handheld mics and a stool").count() == 1)
    before = int(re.search(r"\((\d+)\)", dlg.get_by_role("heading").first.inner_text()).group(1))
    dlg.locator(".attn-item").first.get_by_role("button", name=re.compile("Tick")).click(); owner.wait_for_timeout(1200)
    after = int(re.search(r"\((\d+)\)", dlg.get_by_role("heading").first.inner_text()).group(1))
    ok("ticking from the list clears the item", after == before - 1, (before, after))
    target = dlg.locator(".attn-item", has=owner.get_by_role("button", name="Go to act")).first
    target.get_by_role("button", name="Go to act").click(); owner.wait_for_timeout(1200)
    ok("Go to act jumps to the act and highlights it", owner.locator(".ros-row.flash").count() == 1 and owner.locator(".ros-row.flash").is_visible())
    owner.locator("button.stagecard", has_text="The Pit").click(); owner.wait_for_timeout(300)
    ok("tapping The Pit strip shows only The Pit", owner.get_by_text("Swati Sachdeva").count() == 0 and owner.get_by_text("Tushar Basra").count() > 0)
    owner.locator("button.stagecard", has_text="The Pit").click(); owner.wait_for_timeout(300)
    ok("tapping it again shows both stages", owner.get_by_text("Swati Sachdeva").count() > 0)
    owner.get_by_role("button", name="Checklist").click()
    row = owner.locator("tr", has_text="Swati Sachdeva")
    ok("checklist shows Swati HMU done", row.locator(".tchip.done").count() >= 1)
    nesan = owner.locator("tr", has_text="Sai Kiran")
    nesan.get_by_role("button", name=re.compile("On stage")).click(); owner.wait_for_timeout(1000)
    ok("checklist: ticking On stage puts the act live", psql(f"select status from show_slots where event_id='{EID}' and title='Sai Kiran'") == "live")
    nesan.get_by_role("button", name=re.compile("Set done")).click(); owner.wait_for_timeout(1000)
    ok("checklist: ticking Set done takes it off stage", psql(f"select status || (actual_end is not null) from show_slots where event_id='{EID}' and title='Sai Kiran'") == "donetrue")
    nesan.get_by_role("button", name=re.compile("Set done")).click(); owner.wait_for_timeout(1000)
    ok("checklist: unticking Set done puts it back on stage", psql(f"select status from show_slots where event_id='{EID}' and title='Sai Kiran'") == "live")
    nesan.get_by_role("button", name=re.compile("On stage")).click(); owner.wait_for_timeout(1000)
    ok("checklist: unticking On stage resets the act", psql(f"select status || coalesce(actual_start::text,'-') from show_slots where event_id='{EID}' and title='Sai Kiran'") == "upcoming-")
    owner.screenshot(path=f"{SHOTS}/show-checklist.png", full_page=True)
    owner.get_by_role("button", name="Edit line-up").click()
    owner.locator(".editrow", has_text="Surprise act – Ravi Gupta").first.click()
    owner.get_by_label("Name on the run of show").fill("Act 2 – Test Comic")
    owner.get_by_role("button", name="Save").click()
    owner.wait_for_timeout(800)
    ok("owner renames a slot", psql(f"select count(*) from show_slots where event_id='{EID}' and title='Act 2 – Test Comic'") == "1")
    owner.get_by_role("button", name="Run of show").click()
    owner.wait_for_timeout(500)
    owner.screenshot(path=f"{SHOTS}/show-wall-after.png", full_page=True)
    # the stage manager sees the rename live
    sm2.get_by_role("link", name="Run of show").click()
    sm2.wait_for_selector("text=Act 2 – Test Comic", timeout=20000)
    ok("stage manager sees the rename without reloading", True)
    ok("no JavaScript errors", not errors, errors)
    browser.close()

# reset the line-up to the real times
psql("update show_slots set status='upcoming', actual_start=null, actual_end=null")
psql("delete from show_requirements")
subprocess.run(["psql", "-h", "localhost", "-p", "54322", "-U", "postgres", "-q", "-f", SEED], capture_output=True)
psql("delete from auth.users where email ~ '^(sm1|sm2|lia)-[0-9]+@beacon.test$'")
passed = sum(1 for _, c in results if c)
print(f"\n{passed}/{len(results)} passed")
sys.exit(0 if passed == len(results) else 1)
