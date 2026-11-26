import { useState } from 'react';
import { DateTime } from 'luxon';
import { supabase, friendlyError } from '../lib/supabase';
import { toast } from '../lib/eventCtx';
import {
  KIND_LABEL, LIAISON_KINDS, TASK_LABEL, TASK_SHORT, fmtLate, isAct, setSlotStatus, setTask, taskDue,
  type Artist, type Projected, type ShowData, type Slot, type SlotKind, type Stage, type Task,
} from '../lib/show';

export const hm = (msv: number | null, tz: string) => (msv == null || isNaN(msv) ? '' : DateTime.fromMillis(msv).setZone(tz).toFormat('HH:mm'));
const hmIso = (iso: string | null, tz: string) => (iso ? DateTime.fromISO(iso).setZone(tz).toFormat('HH:mm') : '');

export interface Perms { canControl: boolean; myStage: string | null; liaison: boolean }
export const canStage = (p: Perms, stageId: string | null) => p.canControl || (!!stageId && p.myStage === stageId);
export const canTick = (p: Perms, t: Task) => p.canControl || (t.owner === 'liaison' ? p.liaison : canStage(p, t.stage_id));

async function run(f: () => Promise<void>, ok: string | null, reload: () => Promise<void>) {
  try { await f(); if (ok) toast(ok); } catch (e) { toast(friendlyError(e)); } finally { await reload(); }
}

export function TaskChip({ t, data, perms, tz, now, label }: { t: Task; data: ShowData; perms: Perms; tz: string; now: number; label?: string }) {
  const [busy, setBusy] = useState(false);
  const due = taskDue(t, data.proj);
  const late = !t.done && due != null && now > due + 60000;
  const allowed = canTick(perms, t);
  const toggle = async () => {
    if (!allowed || busy) return;
    setBusy(true);
    await run(() => setTask(t.id, !t.done), null, data.reload);
    setBusy(false);
  };
  return (
    <button type="button" className={`tchip ${t.done ? 'done' : late ? 'late' : ''} ${allowed ? '' : 'ro'}`} onClick={toggle} disabled={busy}
      aria-pressed={t.done} title={`${TASK_LABEL[t.kind]}${due ? ` · due ${hm(due, tz)}` : ''}${t.done && t.done_at ? ` · done ${hmIso(t.done_at, tz)}` : ''}${allowed ? '' : ' · view only'}`}>
      <span aria-hidden>{t.done ? '✓' : late ? '!' : '○'}</span> {label ?? TASK_SHORT[t.kind]}{due && !t.done && label == null ? <small> {hm(due, tz)}</small> : null}
    </button>
  );
}

// On stage / Set done: the act's Go live / Off stage, as ticks
export function StageTick({ s, which, data, perms, tz }: { s: Slot; which: 'on' | 'done'; data: ShowData; perms: Perms; tz: string }) {
  const [busy, setBusy] = useState(false);
  const ticked = which === 'on' ? s.status === 'live' || s.status === 'done' : s.status === 'done';
  const allowed = canStage(perms, s.stage_id) && s.status !== 'skipped';
  const at = which === 'on' ? s.actual_start : s.actual_end;
  const label = which === 'on' ? 'On stage' : 'Set done';
  const toggle = async () => {
    if (!allowed || busy) return;
    let next: Slot['status'];
    if (which === 'on') next = ticked ? 'upcoming' : 'live';
    else if (ticked) {
      // unticking "done" puts the act back on stage, unless another act is on now
      if (data.slots.some((x) => x.stage_id === s.stage_id && x.status === 'live' && x.id !== s.id)) {
        toast('Another act is on stage now. Untick its "On stage" first.'); return;
      }
      next = 'live';
    } else next = 'done';
    setBusy(true);
    await run(() => setSlotStatus(s.id, next), next === 'live' ? `${s.title} on stage` : next === 'done' ? `${s.title} set done` : `${s.title} reset`, data.reload);
    setBusy(false);
  };
  return (
    <button type="button" className={`tchip ${ticked ? 'done' : ''} ${allowed ? '' : 'ro'}`} onClick={toggle} disabled={busy} aria-pressed={ticked}
      title={`${label}${ticked && at ? ` · ${hmIso(at, tz)}` : ''}${allowed ? '' : ' · view only'}`}>
      <span aria-hidden>{ticked ? '✓' : '○'}</span> {label}{ticked && at ? <small> {hmIso(at, tz)}</small> : null}
    </button>
  );
}

function tasksForSlot(data: ShowData, s: Slot, includeLiaison: boolean) {
  const stage = data.tasks.filter((t) => t.slot_id === s.id);
  const order = ['backstage', 'rec_start', 'rec_saved'];
  stage.sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind));
  if (!includeLiaison || !s.artist_id) return stage;
  const li = data.tasks.filter((t) => t.owner === 'liaison' && t.artist_id === s.artist_id);
  li.sort((a, b) => LIAISON_KINDS.indexOf(a.kind) - LIAISON_KINDS.indexOf(b.kind));
  return [...li, ...stage];
}

export function StageBoard({ stage, data, perms, tz, now, big }: { stage: Stage; data: ShowData; perms: Perms; tz: string; now: number; big?: boolean }) {
  const p = data.byStage.get(stage.id);
  const mine = canStage(perms, stage.id);
  const [busy, setBusy] = useState<string | null>(null);
  if (!p) return null;
  const act = async (slot: Slot, status: Slot['status'], msg: string) => {
    setBusy(slot.id);
    await run(() => setSlotStatus(slot.id, status), msg, data.reload);
    setBusy(null);
  };
  return (
    <section className="stack" style={{ gap: 8 }} aria-label={stage.name}>
      <div className="row">
        <h2 className="grow" style={{ margin: 0 }}>{stage.name}</h2>
        <span className={`behind ${p.behind >= 10 ? 'red' : p.behind > 0 ? 'amber' : 'green'}`}>{p.behind > 0 ? `${p.behind} min behind` : 'On time'}</span>
      </div>
      {mine && (p.live || p.next) && (
        <div className="card nowcard stack" style={{ gap: 8 }}>
          {p.live && (
            <div className="row">
              <div className="grow"><div className="lbl">Live now</div><div className="big">{p.live.slot.title}</div>
                <div className="small">since {hm(p.live.start, tz)} · planned off {hmIso(p.live.slot.planned_end, tz)}{now > Date.parse(p.live.slot.planned_end) ? <b className="redtxt"> · over by {Math.round((now - Date.parse(p.live.slot.planned_end)) / 60000)} min</b> : null}</div></div>
              <button className="btn danger huge" disabled={busy === p.live.slot.id} onClick={() => act(p.live!.slot, 'done', `${p.live!.slot.title} off stage`)}>Off stage</button>
            </div>
          )}
          {p.next && (
            <div className="row">
              <div className="grow"><div className="lbl">Next</div><div className="big">{p.next.slot.title}</div>
                <div className="small">{hm(p.next.start, tz)}{p.next.late > 0 ? <b className="ambtxt"> ({fmtLate(p.next.late)}, planned {hmIso(p.next.slot.planned_start, tz)})</b> : null}</div></div>
              <button className="btn primary huge" disabled={busy === p.next.slot.id} onClick={() => act(p.next!.slot, 'live', `${p.next!.slot.title} is live`)}>Go live</button>
            </div>
          )}
        </div>
      )}
      <ol className="ros">
        {p.rows.map((r) => <SlotRow key={r.slot.id} r={r} data={data} perms={perms} tz={tz} now={now} mine={mine} big={big} busy={busy === r.slot.id} act={act} />)}
      </ol>
    </section>
  );
}

function SlotRow({ r, data, perms, tz, now, mine, big, busy, act }: { r: Projected; data: ShowData; perms: Perms; tz: string; now: number; mine: boolean; big?: boolean; busy: boolean; act: (s: Slot, st: Slot['status'], m: string) => Promise<void> }) {
  const s = r.slot;
  const [open, setOpen] = useState(false);
  const tasks = tasksForSlot(data, s, true);
  const plannedHm = hmIso(s.planned_start, tz);
  const shown = hm(r.start, tz);
  return (
    <li className={`ros-row st-${s.status} k-${s.kind} ${big ? 'big' : ''}`}>
      <div className="ros-time">
        <b>{shown}</b>
        {r.late > 0 && s.status === 'upcoming' ? <><s className="small">{plannedHm}</s><span className="late">{fmtLate(r.late)}</span></> : null}
        {s.status !== 'upcoming' && s.status !== 'skipped' && s.actual_start && Math.round((r.start - Date.parse(s.planned_start)) / 60000) > 0
          ? <span className="late">+{Math.round((r.start - Date.parse(s.planned_start)) / 60000)} min</span> : null}
      </div>
      <div className="ros-main">
        <div className="row" style={{ gap: 6 }}>
          <span className="ros-title">{s.title}</span>
          {s.kind !== 'set' ? <span className="tag">{KIND_LABEL[s.kind]}</span> : null}
          {s.recording && <span className="tag rec">● Rec</span>}
          {s.status === 'live' && <span className="chip in_progress">LIVE</span>}
          {s.status === 'done' && <span className="chip done">Done {s.actual_end ? hmIso(s.actual_end, tz) : ''}</span>}
          {s.status === 'skipped' && <span className="chip na">Skipped</span>}
        </div>
        <div className="small muted">{hm(r.start, tz)}–{hm(r.end, tz)} · {Math.round((Date.parse(s.planned_end) - Date.parse(s.planned_start)) / 60000)} min{s.notes ? ` · ${s.notes}` : ''}</div>
        {(tasks.length > 0 || isAct(s.kind)) && (
          <div className="tchips">
            {tasks.filter((t) => t.kind !== 'rec_start' && t.kind !== 'rec_saved').map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} />)}
            {isAct(s.kind) && <StageTick s={s} which="on" data={data} perms={perms} tz={tz} />}
            {tasks.filter((t) => t.kind === 'rec_start').map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} />)}
            {isAct(s.kind) && <StageTick s={s} which="done" data={data} perms={perms} tz={tz} />}
            {tasks.filter((t) => t.kind === 'rec_saved').map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} />)}
          </div>
        )}
      </div>
      {mine && (
        <div className="ros-act">
          {s.status === 'upcoming' && <button className="btn sm" disabled={busy} onClick={() => act(s, 'live', `${s.title} is live`)}>Live</button>}
          {s.status === 'live' && <button className="btn sm danger" disabled={busy} onClick={() => act(s, 'done', `${s.title} off stage`)}>Off</button>}
          <button className="btn sm ghost" aria-label="More" onClick={() => setOpen(!open)}>⋯</button>
          {open && (
            <div className="menu">
              {s.status !== 'upcoming' && <button className="btn sm" disabled={busy} onClick={() => { setOpen(false); act(s, 'upcoming', `${s.title} reset`); }}>Undo (back to upcoming)</button>}
              {s.status === 'upcoming' && <button className="btn sm" disabled={busy} onClick={() => { setOpen(false); act(s, 'skipped', `${s.title} skipped`); }}>Skip this</button>}
            </div>
          )}
        </div>
      )}
    </li>
  );
}

export function Requirements({ stage, data, perms, tz }: { stage: Stage; data: ShowData; perms: Perms; tz: string }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const mine = canStage(perms, stage.id);
  const list = data.reqs.filter((r) => r.stage_id === stage.id);
  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    const { data: u } = await supabase.auth.getUser();
    const { error } = await supabase.from('show_requirements').insert({ event_id: stage.event_id, stage_id: stage.id, text: text.trim(), created_by: u.user?.id });
    setBusy(false);
    if (error) return toast(friendlyError(error));
    setText(''); data.reload();
  };
  const toggle = async (id: string, done: boolean) => {
    const { data: u } = await supabase.auth.getUser();
    const { error } = await supabase.from('show_requirements').update({ done, done_by: done ? u.user?.id : null, done_at: done ? new Date().toISOString() : null }).eq('id', id);
    if (error) toast(friendlyError(error));
    data.reload();
  };
  return (
    <section className="card stack" style={{ gap: 8 }}>
      <h3 style={{ margin: 0 }}>{stage.name}: requirements <span className="small muted">{list.filter((r) => !r.done).length} open</span></h3>
      {list.length === 0 && <p className="muted small" style={{ margin: 0 }}>None yet.</p>}
      {list.map((r) => (
        <label key={r.id} className={`check req ${r.done ? 'done' : ''}`}>
          <input type="checkbox" checked={r.done} disabled={!mine} onChange={(e) => toggle(r.id, e.target.checked)} />
          <span className="grow">{r.text}</span>
          <span className="small muted">{r.done && r.done_at ? `done ${hmIso(r.done_at, tz)}` : `added ${hmIso(r.created_at, tz)}`}</span>
        </label>
      ))}
      {mine && (
        <form className="row" onSubmit={add}>
          <input className="in grow" placeholder="Add a requirement, e.g. 2 handheld mics, stool, water" value={text} onChange={(e) => setText(e.target.value)} aria-label="New requirement" />
          <button className="btn primary sm" disabled={busy || !text.trim()}>Add</button>
        </form>
      )}
    </section>
  );
}

export function ArtistCard({ a, data, perms, tz, now }: { a: Artist; data: ShowData; perms: Perms; tz: string; now: number }) {
  const tasks = data.tasks.filter((t) => t.owner === 'liaison' && t.artist_id === a.id).sort((x, y) => LIAISON_KINDS.indexOf(x.kind) - LIAISON_KINDS.indexOf(y.kind));
  const slots = data.slots.filter((s) => s.artist_id === a.id);
  const range = (s: string | null, e: string | null) => (s ? `${hmIso(s, tz)}${e ? `–${hmIso(e, tz)}` : ''}` : '');
  const lbl: Record<string, string> = {
    call: `Call ${a.call_at ? hm(Date.parse(a.call_at) - 3600e3, tz) : ''}`, arrival: `Arrived ${hmIso(a.call_at, tz)}`, hmu: `HMU ${range(a.hmu_start, a.hmu_end)}`,
    photo: `Photo ${range(a.photo_start, a.photo_end)}`, shoot: `Shoot ${range(a.shoot_start, a.shoot_end)}`,
  };
  return (
    <div className="card stack" style={{ gap: 8 }}>
      <div className="row">
        <b className="grow" style={{ fontSize: '1.1rem' }}>{a.name}</b>
        {a.recording && <span className="tag rec">● Recording</span>}
      </div>
      <div className="small">
        {slots.length === 0 ? <span className="muted">Not in the line-up yet</span> : slots.map((s) => {
          const p = data.proj.get(s.id);
          const stage = data.stages.find((x) => x.id === s.stage_id);
          return <div key={s.id}>{stage?.name ?? 'Stage'}: <b>{p ? hm(p.start, tz) : hmIso(s.planned_start, tz)}</b>{p && p.late > 0 && s.status === 'upcoming' ? <b className="ambtxt"> ({fmtLate(p.late)})</b> : null} · {s.status === 'live' ? 'LIVE' : s.status === 'done' ? 'done' : s.title}</div>;
        })}
      </div>
      {tasks.length > 0 && <div className="tchips">{tasks.map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} label={lbl[t.kind]} />)}</div>}
      {slots.map((s) => {
        const st = tasksForSlot(data, s, false);
        const stage = data.stages.find((x) => x.id === s.stage_id);
        return (
          <div key={s.id} className="tchips" aria-label={`${stage?.name ?? ''} set`}>
            <span className="small" style={{ alignSelf: 'center' }}><b>{stage?.name}</b></span>
            {st.filter((t) => t.kind === 'backstage').map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} />)}
            <StageTick s={s} which="on" data={data} perms={perms} tz={tz} />
            {st.filter((t) => t.kind === 'rec_start').map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} />)}
            <StageTick s={s} which="done" data={data} perms={perms} tz={tz} />
            {st.filter((t) => t.kind === 'rec_saved').map((t) => <TaskChip key={t.id} t={t} data={data} perms={perms} tz={tz} now={now} />)}
          </div>
        );
      })}
    </div>
  );
}

// ---------- line-up editing (owner and controllers) ----------
const toLocal = (iso: string | null, tz: string) => (iso ? DateTime.fromISO(iso).setZone(tz).toFormat('HH:mm') : '');
function fromLocal(hhmm: string, dayIso: string, tz: string): string | null {
  if (!hhmm) return null;
  const day = DateTime.fromISO(dayIso).setZone(tz).toFormat('yyyy-MM-dd');
  const d = DateTime.fromISO(`${day}T${hhmm}`, { zone: tz });
  return d.isValid ? d.toUTC().toISO() : null;
}

export function SlotEditor({ slot, stage, data, tz, onClose }: { slot: Slot | null; stage: Stage; data: ShowData; tz: string; onClose: () => void }) {
  const base = slot?.planned_start ?? stage.opens_at ?? new Date().toISOString();
  const rows = data.byStage.get(stage.id)?.rows ?? [];
  const last = rows.length ? rows[rows.length - 1].slot : undefined;
  const [f, setF] = useState({
    title: slot?.title ?? '', kind: (slot?.kind ?? 'set') as SlotKind, artist_id: slot?.artist_id ?? '',
    start: toLocal(slot?.planned_start ?? last?.planned_end ?? stage.opens_at, tz), end: toLocal(slot?.planned_end ?? null, tz),
    backstage: toLocal(slot?.backstage_at ?? null, tz), recording: slot?.recording ?? false, notes: slot?.notes ?? '',
  });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f, v: string | boolean) => setF((x) => ({ ...x, [k]: v }));
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const row = {
      title: f.title.trim(), kind: f.kind, artist_id: f.artist_id || null,
      planned_start: fromLocal(f.start, base, tz), planned_end: fromLocal(f.end, base, tz),
      backstage_at: fromLocal(f.backstage, base, tz), recording: f.recording, notes: f.notes.trim(),
    };
    if (!row.title || !row.planned_start || !row.planned_end) return toast('Add a name, start and end time');
    if (Date.parse(row.planned_end) < Date.parse(row.planned_start)) return toast('End must be after start');
    setBusy(true);
    const res = slot
      ? await supabase.from('show_slots').update(row).eq('id', slot.id)
      : await supabase.from('show_slots').insert({ ...row, event_id: stage.event_id, stage_id: stage.id, sort: (last?.sort ?? 0) + 1 });
    setBusy(false);
    if (res.error) return toast(friendlyError(res.error));
    toast(slot ? 'Saved' : 'Added to the line-up'); data.reload(); onClose();
  };
  const del = async () => {
    if (!slot || !confirm(`Remove "${slot.title}" from ${stage.name}?`)) return;
    const { error } = await supabase.from('show_slots').delete().eq('id', slot.id);
    if (error) return toast(friendlyError(error));
    toast('Removed'); data.reload(); onClose();
  };
  return (
    <form className="stack" onSubmit={save}>
      <label className="f">Name on the run of show<input className="in" value={f.title} onChange={(e) => set('title', e.target.value)} required /></label>
      <div className="row">
        <label className="f grow">Type
          <select className="in" value={f.kind} onChange={(e) => set('kind', e.target.value)}>
            {Object.entries(KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
        <label className="f grow">Artist (for call / HMU checks)
          <select className="in" value={f.artist_id} onChange={(e) => { set('artist_id', e.target.value); const a = data.artist(e.target.value); if (a) set('recording', a.recording); }}>
            <option value="">None</option>
            {data.artists.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select></label>
      </div>
      <div className="row">
        <label className="f grow">On stage<input className="in" type="time" value={f.start} onChange={(e) => set('start', e.target.value)} required /></label>
        <label className="f grow">Off stage<input className="in" type="time" value={f.end} onChange={(e) => set('end', e.target.value)} required /></label>
        <label className="f grow">Backstage by<input className="in" type="time" value={f.backstage} onChange={(e) => set('backstage', e.target.value)} /></label>
      </div>
      <label className="check"><input type="checkbox" checked={f.recording} onChange={(e) => set('recording', e.target.checked)} /> Stand-up recording (adds "recording started" and "saved" checks)</label>
      <label className="f">Notes<input className="in" value={f.notes} onChange={(e) => set('notes', e.target.value)} /></label>
      <div className="row">
        <button className="btn primary" disabled={busy}>{busy ? 'Saving…' : slot ? 'Save' : 'Add to line-up'}</button>
        {slot && <button type="button" className="btn danger" onClick={del}>Remove</button>}
        <span className="small muted">Times are {tz}.</span>
      </div>
    </form>
  );
}

export function ArtistEditor({ a, eventId, day, data, tz, onClose }: { a: Artist | null; eventId: string; day: string; data: ShowData; tz: string; onClose: () => void }) {
  const [f, setF] = useState({
    name: a?.name ?? '', call: toLocal(a?.call_at ?? null, tz), hmu_s: toLocal(a?.hmu_start ?? null, tz), hmu_e: toLocal(a?.hmu_end ?? null, tz),
    ph_s: toLocal(a?.photo_start ?? null, tz), ph_e: toLocal(a?.photo_end ?? null, tz), sh_s: toLocal(a?.shoot_start ?? null, tz), sh_e: toLocal(a?.shoot_end ?? null, tz),
    recording: a?.recording ?? false, notes: a?.notes ?? '',
  });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f, v: string | boolean) => setF((x) => ({ ...x, [k]: v }));
  const t = (v: string) => fromLocal(v, day, tz);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const row = { name: f.name.trim(), call_at: t(f.call), hmu_start: t(f.hmu_s), hmu_end: t(f.hmu_e), photo_start: t(f.ph_s), photo_end: t(f.ph_e), shoot_start: t(f.sh_s), shoot_end: t(f.sh_e), recording: f.recording, notes: f.notes.trim() };
    if (!row.name) return toast('Add a name');
    setBusy(true);
    const res = a ? await supabase.from('show_artists').update(row).eq('id', a.id)
      : await supabase.from('show_artists').insert({ ...row, event_id: eventId, sort: data.artists.length });
    setBusy(false);
    if (res.error) return toast(friendlyError(res.error));
    toast('Saved'); data.reload(); onClose();
  };
  const del = async () => {
    if (!a || !confirm(`Remove ${a.name}? Their checks are removed and their slots stay without an artist.`)) return;
    const { error } = await supabase.from('show_artists').delete().eq('id', a.id);
    if (error) return toast(friendlyError(error));
    toast('Removed'); data.reload(); onClose();
  };
  const pair = (label: string, s: keyof typeof f, e: keyof typeof f) => (
    <div className="row"><span style={{ width: 90 }} className="small"><b>{label}</b></span>
      <input className="in grow" type="time" value={f[s] as string} onChange={(x) => set(s, x.target.value)} aria-label={`${label} start`} />
      <input className="in grow" type="time" value={f[e] as string} onChange={(x) => set(e, x.target.value)} aria-label={`${label} end`} /></div>
  );
  return (
    <form className="stack" onSubmit={save}>
      <label className="f">Artist name<input className="in" value={f.name} onChange={(e) => set('name', e.target.value)} required /></label>
      <label className="f">Call time<input className="in" type="time" value={f.call} onChange={(e) => set('call', e.target.value)} /></label>
      {pair('HMU', 'hmu_s', 'hmu_e')}{pair('Photoshoot', 'ph_s', 'ph_e')}{pair('Shoot', 'sh_s', 'sh_e')}
      <label className="check"><input type="checkbox" checked={f.recording} onChange={(e) => set('recording', e.target.checked)} /> Stand-up recording (all their sets)</label>
      <label className="f">Notes<input className="in" value={f.notes} onChange={(e) => set('notes', e.target.value)} /></label>
      <div className="row">
        <button className="btn primary" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
        {a && <button type="button" className="btn danger" onClick={del}>Remove</button>}
        <span className="small muted">Empty time = no check for it. Times are {tz}.</span>
      </div>
    </form>
  );
}
