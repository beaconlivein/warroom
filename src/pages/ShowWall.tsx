import { useMemo, useState } from 'react';
import { useEv, useNow } from '../lib/eventCtx';
import { alerts, isAct, LIAISON_KINDS, TASK_LABEL, taskDue, useShow, type Artist, type Slot, type Stage, type TaskKind } from '../lib/show';
import { ArtistCard, ArtistEditor, Requirements, SlotEditor, StageBoard, StageTick, TaskChip, hm, type Perms } from '../components/Show';
import { Sheet } from '../components/ui';
import { fmtTime } from '../lib/time';

type View = 'run' | 'checklist' | 'artists' | 'reqs' | 'edit';

// War room view of the show: every stage, every check. Owner and controllers can work and edit everything.
export default function ShowWall() {
  const ev = useEv();
  const e = ev.event!;
  const tz = e.timezone;
  const now = useNow(5000);
  const data = useShow(e.id, now);
  const [view, setView] = useState<View>('run');
  const perms: Perms = { canControl: ev.me.canControl, myStage: null, liaison: false };
  const list = useMemo(() => alerts(data, now, tz, (m) => hm(m, tz)), [data, now, tz]);

  if (data.loading) return <main className="page"><p className="muted">Loading show…</p></main>;
  if (data.error) return <main className="page"><div className="err">{data.error}</div></main>;
  if (data.stages.length === 0) return (
    <main className="page"><div className="card"><h2>No show line-up for this event</h2>
      <p className="muted">The run of show is loaded from the line-up file. Ask Claude to load it, or add stages from the database.</p></div></main>
  );

  const tabs: [View, string][] = [['run', 'Run of show'], ['checklist', 'Checklist'], ['artists', 'Artists'], ['reqs', 'Requirements'], ...(ev.me.canControl ? [['edit', 'Edit line-up'] as [View, string]] : [])];
  return (
    <main className="page wide stack show">
      <section className="row" style={{ alignItems: 'flex-end', gap: 20 }}>
        <div><div className="small muted">{tz}</div><div className="clock">{fmtTime(new Date(now).toISOString(), tz)}</div></div>
        <div className="grow row" style={{ gap: 12 }}>
          {data.stages.map((s) => {
            const p = data.byStage.get(s.id)!;
            return (
              <div key={s.id} className={`card stagecard ${p.behind >= 10 ? 'red' : p.behind > 0 ? 'amber' : ''}`}>
                <div className="row"><b className="grow">{s.name}</b><span className="small muted">{s.manager_label}</span></div>
                <div className="big">{p.live ? p.live.slot.title : 'Nothing live'}</div>
                <div className="small">{p.live ? `live since ${hm(p.live.start, tz)}` : p.next ? `next ${p.next.slot.title} at ${hm(p.next.start, tz)}` : 'Stage finished'}</div>
                <div className={`behind ${p.behind >= 10 ? 'red' : p.behind > 0 ? 'amber' : 'green'}`}>{p.behind > 0 ? `${p.behind} min behind` : 'On time'}</div>
              </div>
            );
          })}
          <div className={`card stagecard ${list.some((a) => a.level === 'red') ? 'red' : list.length ? 'amber' : ''}`}>
            <b>Needs attention</b>
            <div className="big">{list.length}</div>
            <div className="small">{list.filter((a) => a.level === 'red').length} urgent · {data.reqs.filter((r) => !r.done).length} stage requirements open</div>
          </div>
        </div>
        <span className={`sync ${data.live ? '' : 'poll'}`}><i />{data.live ? 'Live' : 'Refreshing every 15 s'}</span>
      </section>

      {list.length > 0 && (
        <section className="card stack alerts" style={{ gap: 4 }} aria-label="Needs attention">
          {list.slice(0, 12).map((a) => (
            <div key={a.key} className={`alert ${a.level}`}>{a.level === 'red' ? '●' : '○'} {a.stageId ? `${data.stages.find((s) => s.id === a.stageId)?.name ?? ''} · ` : ''}{a.text}</div>
          ))}
          {list.length > 12 && <div className="small muted">and {list.length - 12} more in the Checklist</div>}
        </section>
      )}

      <nav className="seg" aria-label="Show views">
        {tabs.map(([k, l]) => <button key={k} className={view === k ? 'on' : ''} onClick={() => setView(k)}>{l}</button>)}
      </nav>

      {view === 'run' && (
        <div className="stagegrid">
          {data.stages.map((s) => <StageBoard key={s.id} stage={s} data={data} perms={perms} tz={tz} now={now} />)}
        </div>
      )}
      {view === 'checklist' && <Checklist data={data} perms={perms} tz={tz} now={now} />}
      {view === 'artists' && (
        <div className="artistgrid">
          {[...data.artists].sort((a, b) => (Date.parse(a.call_at ?? '') || 9e15) - (Date.parse(b.call_at ?? '') || 9e15)).map((a) => <ArtistCard key={a.id} a={a} data={data} perms={perms} tz={tz} now={now} />)}
        </div>
      )}
      {view === 'reqs' && <div className="stagegrid">{data.stages.map((s) => <Requirements key={s.id} stage={s} data={data} perms={perms} tz={tz} />)}</div>}
      {view === 'edit' && ev.me.canControl && <EditLineup data={data} tz={tz} eventId={e.id} day={e.starts_at} />}
    </main>
  );
}

function Checklist({ data, perms, tz, now }: { data: ReturnType<typeof useShow>; perms: Perms; tz: string; now: number }) {
  const [stage, setStage] = useState('');
  const [only, setOnly] = useState<'all' | 'open' | 'late'>('all');
  const kinds: TaskKind[] = [...LIAISON_KINDS, 'backstage', 'rec_start'];
  // one row per act slot (artist checks shown on each of their slots), ordered by projected time
  const rows = data.slots
    .filter((s) => (!stage || s.stage_id === stage) && (s.artist_id || data.tasks.some((t) => t.slot_id === s.id)))
    .map((s) => ({ s, p: data.proj.get(s.id) }))
    .sort((a, b) => (a.p?.start ?? 0) - (b.p?.start ?? 0));
  const taskFor = (s: Slot, k: TaskKind) => LIAISON_KINDS.includes(k)
    ? data.tasks.find((t) => t.owner === 'liaison' && t.artist_id === s.artist_id && t.kind === k)
    : data.tasks.find((t) => t.slot_id === s.id && t.kind === k);
  const allKinds: TaskKind[] = [...kinds, 'rec_saved'];
  const isLate = (s: Slot) => allKinds.some((k) => { const t = taskFor(s, k); const d = t && taskDue(t, data.proj); return t && !t.done && d != null && now > d + 60000; });
  const isOpen = (s: Slot) => (s.status !== 'done' && s.status !== 'skipped' && (s.artist_id != null)) || allKinds.some((k) => { const t = taskFor(s, k); return t && !t.done; });
  const shown = rows.filter(({ s }) => only === 'all' || (only === 'open' ? isOpen(s) : isLate(s)));
  const acts = data.slots.filter((s) => isAct(s.kind) && s.status !== 'skipped');
  const total = data.tasks.length + acts.length * 2;
  const done = data.tasks.filter((t) => t.done).length + acts.filter((s) => s.status === 'live' || s.status === 'done').length + acts.filter((s) => s.status === 'done').length;
  return (
    <section className="stack">
      <div className="row">
        <select className="in" style={{ width: 'auto' }} value={stage} onChange={(e) => setStage(e.target.value)} aria-label="Stage">
          <option value="">All stages</option>{data.stages.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select className="in" style={{ width: 'auto' }} value={only} onChange={(e) => setOnly(e.target.value as typeof only)} aria-label="Show">
          <option value="all">Everything</option><option value="open">Not finished</option><option value="late">Late only</option>
        </select>
        <span className="grow" />
        <b>{done}/{total} checks done</b>
      </div>
      <div className="scrollx">
        <table className="t check-t">
          <thead><tr><th>Time</th><th>Act</th>{kinds.map((k) => <th key={k}>{TASK_LABEL[k]}</th>)}<th>On stage</th><th>Set done</th><th>{TASK_LABEL.rec_saved}</th></tr></thead>
          <tbody>
            {shown.map(({ s, p }) => (
              <tr key={s.id} className={s.status === 'live' ? 'liverow' : ''}>
                <td><b>{p ? hm(p.start, tz) : ''}</b>{p && p.late > 0 && s.status === 'upcoming' ? <div className="late">+{p.late} min</div> : null}<div className="small muted">{data.stages.find((x) => x.id === s.stage_id)?.name}</div></td>
                <td><b>{s.title}</b>{s.recording ? <> <span className="tag rec">● Rec</span></> : null}</td>
                {kinds.map((k) => { const t = taskFor(s, k); return <td key={k}>{t ? <TaskChip t={t} data={data} perms={perms} tz={tz} now={now} label={t.done ? "" : hm(taskDue(t, data.proj), tz)} /> : <span className="muted">–</span>}</td>; })}
                <td>{s.status === 'skipped' ? <span className="chip na">Skipped</span> : <StageTick s={s} which="on" data={data} perms={perms} tz={tz} />}</td>
                <td>{s.status === 'skipped' ? null : <StageTick s={s} which="done" data={data} perms={perms} tz={tz} />}</td>
                <td>{(() => { const t = taskFor(s, 'rec_saved'); return t ? <TaskChip t={t} data={data} perms={perms} tz={tz} now={now} label={t.done ? '' : hm(taskDue(t, data.proj), tz)} /> : <span className="muted">–</span>; })()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">Tap a check to tick or untick it. Call, Arrived, HMU, Photoshoot and Shoot are the artist liaison team's; At backstage, On stage, Set done and recording are the stage manager's. Ticking On stage / Set done is the same as Go live / Off stage.</p>
    </section>
  );
}

function EditLineup({ data, tz, eventId, day }: { data: ReturnType<typeof useShow>; tz: string; eventId: string; day: string }) {
  const [slot, setSlot] = useState<{ stage: Stage; slot: Slot | null } | null>(null);
  const [artist, setArtist] = useState<{ a: Artist | null } | null>(null);
  return (
    <section className="stack">
      <div className="stagegrid">
        {data.stages.map((st) => (
          <div key={st.id} className="card stack" style={{ gap: 6 }}>
            <div className="row"><h3 className="grow" style={{ margin: 0 }}>{st.name}</h3><button className="btn sm primary" onClick={() => setSlot({ stage: st, slot: null })}>Add slot</button></div>
            {data.byStage.get(st.id)!.rows.map(({ slot: s }) => (
              <button key={s.id} className="editrow" onClick={() => setSlot({ stage: st, slot: s })}>
                <b>{fmtTime(s.planned_start, tz)}–{fmtTime(s.planned_end, tz)}</b> <span>{s.title}</span>{s.recording ? <span className="tag rec">● Rec</span> : null}
                {s.status !== 'upcoming' ? <span className="tag">{s.status}</span> : null}<span className="grow" /><span className="small muted">Edit</span>
              </button>
            ))}
          </div>
        ))}
      </div>
      <div className="card stack" style={{ gap: 6 }}>
        <div className="row"><h3 className="grow" style={{ margin: 0 }}>Artists (call, HMU, photo, shoot)</h3><button className="btn sm primary" onClick={() => setArtist({ a: null })}>Add artist</button></div>
        {data.artists.map((a) => (
          <button key={a.id} className="editrow" onClick={() => setArtist({ a })}>
            <b>{a.call_at ? fmtTime(a.call_at, tz) : '—'}</b> <span>{a.name}</span>{a.recording ? <span className="tag rec">● Rec</span> : null}
            {!data.slots.some((s) => s.artist_id === a.id) ? <span className="tag">not in line-up</span> : null}<span className="grow" /><span className="small muted">Edit</span>
          </button>
        ))}
      </div>
      {slot && <Sheet title={slot.slot ? `Edit: ${slot.slot.title}` : `Add to ${slot.stage.name}`} onClose={() => setSlot(null)}><SlotEditor slot={slot.slot} stage={slot.stage} data={data} tz={tz} onClose={() => setSlot(null)} /></Sheet>}
      {artist && <Sheet title={artist.a ? `Edit: ${artist.a.name}` : 'Add artist'} onClose={() => setArtist(null)}><ArtistEditor a={artist.a} eventId={eventId} day={day} data={data} tz={tz} onClose={() => setArtist(null)} /></Sheet>}
    </section>
  );
}
