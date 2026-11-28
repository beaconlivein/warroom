import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { supabase } from './supabase';

export type SlotKind = 'host' | 'set' | 'show' | 'host_link' | 'break' | 'changeover';
export type SlotStatus = 'upcoming' | 'live' | 'done' | 'skipped';
export type TaskKind = 'call' | 'arrival' | 'hmu' | 'photo' | 'shoot' | 'backstage' | 'rec_start' | 'rec_saved';

export interface Stage { id: string; event_id: string; name: string; sort: number; opens_at: string | null; closes_at: string | null; manager_label: string }
export interface Artist {
  id: string; event_id: string; name: string; call_at: string | null; hmu_start: string | null; hmu_end: string | null;
  photo_start: string | null; photo_end: string | null; shoot_start: string | null; shoot_end: string | null;
  recording: boolean; notes: string; sort: number;
}
export interface Slot {
  id: string; event_id: string; stage_id: string; sort: number; kind: SlotKind; title: string; artist_id: string | null;
  planned_start: string; planned_end: string; backstage_at: string | null; recording: boolean; notes: string;
  status: SlotStatus; actual_start: string | null; actual_end: string | null; updated_by: string | null; updated_at: string;
}
export interface Task {
  id: string; event_id: string; owner: 'liaison' | 'stage'; kind: TaskKind; artist_id: string | null; slot_id: string | null;
  stage_id: string | null; due_at: string | null; done: boolean; done_at: string | null; done_by: string | null; note: string;
}
export interface Requirement {
  id: string; event_id: string; stage_id: string; text: string; done: boolean; created_by: string | null;
  created_at: string; done_by: string | null; done_at: string | null;
}

export const TASK_LABEL: Record<TaskKind, string> = {
  call: 'Call artist (directions)', arrival: 'Arrived at venue', hmu: 'Hair & make-up', photo: 'Photoshoot', shoot: 'Shoot',
  backstage: 'At backstage', rec_start: 'Recording started', rec_saved: 'Recording saved',
};
export const TASK_SHORT: Record<TaskKind, string> = {
  call: 'Call', arrival: 'Arrived', hmu: 'HMU', photo: 'Photo', shoot: 'Shoot', backstage: 'Backstage', rec_start: 'Rec on', rec_saved: 'Rec saved',
};
export const LIAISON_KINDS: TaskKind[] = ['call', 'arrival', 'hmu', 'photo', 'shoot'];
// artist checks the artist's stage manager can tick as well as the liaison
export const SM_LIAISON_KINDS: TaskKind[] = ['hmu', 'photo', 'shoot'];
export const KIND_LABEL: Record<SlotKind, string> = {
  host: 'Host', set: 'Set', show: 'Show', host_link: 'Host link', break: 'Break', changeover: 'Changeover',
};
export const isAct = (k: SlotKind) => k === 'host' || k === 'set' || k === 'show' || k === 'host_link';

const MIN = 60000;
const ms = (iso: string | null) => (iso ? Date.parse(iso) : NaN);

export interface Projected {
  slot: Slot;
  start: number; // projected (or actual) start, ms
  end: number;
  late: number; // minutes later than planned (projected start vs planned start); 0 if on time or early
  backstage: number | null; // projected backstage time
}

// Run of show for one stage with delays carried forward: an act cannot start before the previous one ends,
// and an act that has not started cannot start before now.
export function project(slots: Slot[], now: number): { rows: Projected[]; behind: number; live: Projected | null; next: Projected | null } {
  const ordered = [...slots].sort((a, b) => ms(a.planned_start) - ms(b.planned_start) || a.sort - b.sort);
  const rows: Projected[] = [];
  let cursor = -Infinity;
  const anyLive = ordered.some((s) => s.status === 'live');
  let firstWaiting = true;
  for (const s of ordered) {
    const ps = ms(s.planned_start), pe = ms(s.planned_end), dur = pe - ps;
    const lead = s.backstage_at ? ps - ms(s.backstage_at) : null;
    let start: number, end: number;
    if (s.status === 'skipped') {
      rows.push({ slot: s, start: ps, end: ps, late: 0, backstage: s.backstage_at ? ms(s.backstage_at) : null });
      continue;
    }
    if (s.status === 'done') {
      start = s.actual_start ? ms(s.actual_start) : ps;
      end = s.actual_end ? ms(s.actual_end) : pe;
    } else if (s.status === 'live') {
      start = s.actual_start ? ms(s.actual_start) : ps;
      end = Math.max(start + dur, now);
    } else {
      start = Math.max(ps, cursor);
      if (firstWaiting && !anyLive) start = Math.max(start, now > ps ? now : start);
      firstWaiting = false;
      end = start + dur;
    }
    cursor = Math.max(cursor, end);
    const late = Math.max(0, Math.floor((start - ps) / MIN + 0.01));
    rows.push({ slot: s, start, end, late, backstage: lead == null ? null : start - lead });
  }
  const live = rows.find((r) => r.slot.status === 'live') ?? null;
  const next = rows.find((r) => r.slot.status === 'upcoming') ?? null;
  // how far behind the stage is: the next act's delay, or the live act's overrun
  let behind = 0;
  if (next) behind = next.late;
  else if (live) behind = Math.max(0, Math.round((live.end - ms(live.slot.planned_end)) / MIN));
  return { rows, behind, live, next };
}

// When a stage check is due, using the projected run of show
export function taskDue(t: Task, proj: Map<string, Projected>): number | null {
  if (t.owner === 'stage' && t.slot_id) {
    const p = proj.get(t.slot_id);
    if (p) {
      if (t.kind === 'backstage') return p.backstage;
      if (t.kind === 'rec_start') return p.start;
      if (t.kind === 'rec_saved') return p.end;
    }
  }
  return t.due_at ? Date.parse(t.due_at) : null;
}

export function fmtLate(min: number) { return min > 0 ? `+${min} min` : 'on time'; }

export interface ShowData {
  stages: Stage[]; slots: Slot[]; artists: Artist[]; tasks: Task[]; reqs: Requirement[];
  loading: boolean; error: string | null; live: boolean; lastSync: number; reload: () => Promise<void>;
  byStage: Map<string, ReturnType<typeof project>>; proj: Map<string, Projected>;
  artist: (id: string | null) => Artist | undefined;
}

const POLL_MS = 15000;

export function useShow(eventId: string, now: number): ShowData {
  const [st, setSt] = useState({ stages: [] as Stage[], slots: [] as Slot[], artists: [] as Artist[], tasks: [] as Task[], reqs: [] as Requirement[], loading: true, error: null as string | null, lastSync: 0 });
  const [live, setLive] = useState(false);
  const busy = useRef(false);
  const reload = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      const [a, b, c, d, e] = await Promise.all([
        supabase.from('show_stages').select('*').eq('event_id', eventId).order('sort'),
        supabase.from('show_slots').select('*').eq('event_id', eventId).order('planned_start').limit(1000),
        supabase.from('show_artists').select('*').eq('event_id', eventId).order('sort').limit(1000),
        supabase.from('show_tasks').select('*').eq('event_id', eventId).limit(5000),
        supabase.from('show_requirements').select('*').eq('event_id', eventId).order('created_at').limit(1000),
      ]);
      const err = a.error || b.error || c.error || d.error || e.error;
      if (err) throw err;
      setSt({ stages: a.data as Stage[], slots: b.data as Slot[], artists: c.data as Artist[], tasks: d.data as Task[], reqs: e.data as Requirement[], loading: false, error: null, lastSync: Date.now() });
    } catch (e) {
      // keep the last good data on a failed refresh
      setSt((s) => ({ ...s, loading: false, error: s.lastSync ? null : String((e as { message?: string })?.message || e) }));
    } finally {
      busy.current = false;
    }
  }, [eventId]);

  useEffect(() => {
    reload();
    const t = setInterval(reload, POLL_MS);
    const onVis = () => document.visibilityState === 'visible' && reload();
    document.addEventListener('visibilitychange', onVis);
    window.addEventListener('online', reload);
    let timer: ReturnType<typeof setTimeout> | null = null;
    const soon = () => { if (timer) clearTimeout(timer); timer = setTimeout(reload, 250); };
    const ch = supabase.channel(`show-${eventId}`);
    for (const table of ['show_slots', 'show_tasks', 'show_requirements', 'show_artists', 'show_stages']) {
      ch.on('postgres_changes', { event: '*', schema: 'public', table, filter: `event_id=eq.${eventId}` }, soon);
    }
    ch.subscribe((s) => setLive(s === 'SUBSCRIBED'));
    return () => {
      clearInterval(t); if (timer) clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVis); window.removeEventListener('online', reload);
      supabase.removeChannel(ch);
    };
  }, [eventId, reload]);

  const byStage = useMemo(() => {
    const m = new Map<string, ReturnType<typeof project>>();
    for (const s of st.stages) m.set(s.id, project(st.slots.filter((x) => x.stage_id === s.id), now));
    return m;
  }, [st.stages, st.slots, now]);
  const proj = useMemo(() => {
    const m = new Map<string, Projected>();
    byStage.forEach((v) => v.rows.forEach((r) => m.set(r.slot.id, r)));
    return m;
  }, [byStage]);
  const artistMap = useMemo(() => new Map(st.artists.map((a) => [a.id, a])), [st.artists]);
  const artist = useCallback((id: string | null) => (id ? artistMap.get(id) : undefined), [artistMap]);

  return { ...st, live, reload, byStage, proj, artist };
}

export async function setSlotStatus(slotId: string, status: SlotStatus) {
  const { error } = await supabase.rpc('show_slot_status', { p_slot: slotId, p_status: status });
  if (error) throw error;
}
export async function setTask(taskId: string, done: boolean, note?: string) {
  const { error } = await supabase.rpc('show_task_set', { p_task: taskId, p_done: done, p_note: note ?? null });
  if (error) throw error;
}

// What needs attention right now: overdue checks, recording not rolling on a live recording act
export interface Alert { key: string; level: 'red' | 'amber'; text: string; stageId: string | null; taskId?: string; slotId?: string | null }
export function alerts(data: ShowData, now: number, tz: string, fmt: (ms: number) => string): Alert[] {
  const out: Alert[] = [];
  const stageOfArtist = (aid: string | null) => data.slots.find((s) => s.artist_id === aid)?.stage_id ?? null;
  // the artist's next (or last) slot, to jump to
  const slotOfArtist = (aid: string | null) => {
    const list = data.slots.filter((s) => s.artist_id === aid).sort((a, b) => Date.parse(a.planned_start) - Date.parse(b.planned_start));
    return (list.find((s) => s.status === 'upcoming' || s.status === 'live') ?? list[list.length - 1])?.id ?? null;
  };
  for (const t of data.tasks) {
    if (t.done) continue;
    const due = taskDue(t, data.proj);
    if (due == null) continue;
    const slot = t.slot_id ? data.slots.find((s) => s.id === t.slot_id) : undefined;
    if (slot && (slot.status === 'done' || slot.status === 'skipped') && t.kind !== 'rec_saved') continue;
    const who = slot ? slot.title : data.artist(t.artist_id)?.name ?? '';
    const overdue = Math.round((now - due) / MIN);
    if (t.kind === 'rec_start' && slot?.status === 'live') {
      out.push({ key: t.id, level: 'red', text: `${who}: live but recording not started`, stageId: t.stage_id, taskId: t.id, slotId: t.slot_id });
    } else if (t.kind === 'rec_saved' && slot?.status === 'done') {
      out.push({ key: t.id, level: 'red', text: `${who}: recording not confirmed saved`, stageId: t.stage_id, taskId: t.id, slotId: t.slot_id });
    } else if (overdue >= 1) {
      out.push({ key: t.id, level: overdue >= 10 ? 'red' : 'amber', text: `${who}: ${TASK_LABEL[t.kind]} due ${fmt(due)} (${overdue} min late)`, stageId: t.stage_id ?? stageOfArtist(t.artist_id), taskId: t.id, slotId: t.slot_id ?? slotOfArtist(t.artist_id) });
    }
  }
  void tz;
  return out.sort((a, b) => (a.level === b.level ? 0 : a.level === 'red' ? -1 : 1));
}
