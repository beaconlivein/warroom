import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { supabase } from '../lib/supabase';
import { useEv, useNow, registerToast } from '../lib/eventCtx';
import { alerts, useShow } from '../lib/show';
import { ArtistCard, Requirements, StageBoard, hm, type Perms } from '../components/Show';
import { fmtTime, fmtAgo } from '../lib/time';

// Stage manager (one stage) and artist liaison (all artists) screens. Phone first.
export default function CrewShell({ role }: { role: 'stage_manager' | 'liaison' }) {
  const ev = useEv();
  const e = ev.event!;
  const tz = e.timezone;
  const now = useNow(5000);
  const data = useShow(e.id, now);
  const [toastMsg, setToast] = useState<string | null>(null);
  const [myStage, setMyStage] = useState<string | null>(null);
  const [tab, setTab] = useState<'run' | 'reqs' | 'all'>('run');
  useEffect(() => { registerToast(setToast); return () => registerToast(null); }, []);
  useEffect(() => {
    if (role !== 'stage_manager') return;
    supabase.from('event_members').select('stage_id').eq('event_id', e.id).eq('user_id', ev.me.id).maybeSingle()
      .then(({ data: m }) => setMyStage((m as { stage_id: string | null } | null)?.stage_id ?? null));
  }, [role, e.id, ev.me.id]);
  const perms: Perms = { canControl: false, myStage, liaison: role === 'liaison' };
  const stage = data.stages.find((s) => s.id === myStage) ?? (role === 'stage_manager' ? data.stages[0] : undefined);
  const latest = ev.broadcasts.find((b) => now - Date.parse(b.created_at) < 3 * 3600e3);
  const mine = useMemo(() => alerts(data, now, tz, (m) => hm(m, tz))
    .filter((a) => (role === 'liaison' ? data.tasks.find((t) => t.id === a.taskId)?.owner === 'liaison' : a.stageId === myStage && data.tasks.find((t) => t.id === a.taskId)?.owner === 'stage')),
  [data, now, tz, role, myStage]);

  return (
    <>
      <header className="top">
        <div className="row">
          <Link to="/" className="btn sm ghost" style={{ textDecoration: 'none' }}>Events</Link>
          <div className="title grow">{role === 'liaison' ? 'Artist liaison' : stage?.name ?? 'Stage'} · {e.name}</div>
          <span className="clock" style={{ fontSize: '1.4rem' }}>{fmtTime(new Date(now).toISOString(), tz)}</span>
          <span className={`sync ${data.live ? '' : 'poll'}`} title={data.live ? 'Live' : 'Refreshing every 15 seconds'}><i /><span className="desk-only">{data.live ? 'Live' : data.lastSync ? `Synced ${fmtAgo(new Date(data.lastSync).toISOString(), now)}` : 'Connecting'}</span></span>
        </div>
        {role === 'stage_manager' && (
          <nav className="tabs" aria-label="Sections">
            <a href="#run" className={tab === 'run' ? 'on' : ''} onClick={(x) => { x.preventDefault(); setTab('run'); }}>Run of show</a>
            <a href="#reqs" className={tab === 'reqs' ? 'on' : ''} onClick={(x) => { x.preventDefault(); setTab('reqs'); }}>Requirements{stage ? ` (${data.reqs.filter((r) => r.stage_id === stage.id && !r.done).length})` : ''}</a>
          </nav>
        )}
      </header>
      <main className="page stack show">
        {latest && <div className={`bcast ${latest.urgent ? 'urgent' : ''}`} role="status"><div className="small muted">War room · {fmtAgo(latest.created_at, now)}</div><div style={{ fontWeight: 700 }}>{latest.message}</div></div>}
        {data.loading ? <p className="muted">Loading…</p> : data.error ? <div className="err">{data.error}</div> : (
          <>
            {mine.length > 0 && (
              <section className="card stack alerts" style={{ gap: 4 }}>
                {mine.slice(0, 6).map((a) => <div key={a.key} className={`alert ${a.level}`}>{a.level === 'red' ? '●' : '○'} {a.text}</div>)}
              </section>
            )}
            {role === 'stage_manager' && !stage && <div className="card">No stage is assigned to you yet. Ask the war room.</div>}
            {role === 'stage_manager' && stage && tab === 'run' && <StageBoard stage={stage} data={data} perms={perms} tz={tz} now={now} big />}
            {role === 'stage_manager' && stage && tab === 'reqs' && <Requirements stage={stage} data={data} perms={perms} tz={tz} />}
            {role === 'liaison' && (
              <>
                <div className="row">
                  <b className="grow">{data.tasks.filter((t) => t.owner === 'liaison' && t.done).length}/{data.tasks.filter((t) => t.owner === 'liaison').length} done</b>
                  <select className="in" style={{ width: 'auto' }} value={tab} onChange={(x) => setTab(x.target.value as typeof tab)} aria-label="Show">
                    <option value="run">Not finished</option><option value="all">Everyone</option>
                  </select>
                </div>
                {[...data.artists]
                  .filter((a) => tab === 'all' || data.tasks.some((t) => t.owner === 'liaison' && t.artist_id === a.id && !t.done))
                  .sort((a, b) => (Date.parse(a.call_at ?? '') || 9e15) - (Date.parse(b.call_at ?? '') || 9e15))
                  .map((a) => <ArtistCard key={a.id} a={a} data={data} perms={perms} tz={tz} now={now} />)}
              </>
            )}
          </>
        )}
      </main>
      {toastMsg && <div className="toast" role="status">{toastMsg}</div>}
    </>
  );
}
