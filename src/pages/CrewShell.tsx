import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { supabase } from '../lib/supabase';
import { useEv, useNow, registerToast } from '../lib/eventCtx';
import { useShow } from '../lib/show';
import { RaiseIncident } from '../components/Incidents';
import { ArtistCard, AttentionPanel, FilterBar, attentionCount, jumpToSlot, Requirements, StageBoard, artistMatches, useShowFilter, type Perms } from '../components/Show';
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
  const [tab, setTab] = useState<'run' | 'reqs'>('run');
  const [f, setF] = useShowFilter(`${e.id}-${role}`);
  useEffect(() => { registerToast(setToast); return () => registerToast(null); }, []);
  useEffect(() => {
    if (role !== 'stage_manager') return;
    supabase.from('event_members').select('stage_id').eq('event_id', e.id).eq('user_id', ev.me.id).maybeSingle()
      .then(({ data: m }) => setMyStage((m as { stage_id: string | null } | null)?.stage_id ?? null));
  }, [role, e.id, ev.me.id]);
  const perms: Perms = { canControl: false, myStage, liaison: role === 'liaison', smView: role === 'stage_manager' };
  const [raise, setRaise] = useState(false);
  const stage = data.stages.find((s) => s.id === myStage) ?? (role === 'stage_manager' ? data.stages[0] : undefined);
  const latest = ev.broadcasts.find((b) => now - Date.parse(b.created_at) < 3 * 3600e3);
  const keep = (a: { stageId: string | null; taskId?: string }) => {
    const t = data.tasks.find((x) => x.id === a.taskId);
    return role === 'liaison' ? t?.owner === 'liaison' : t?.owner === 'stage' && a.stageId === myStage;
  };
  const attn = attentionCount(data, now, tz, keep, role === 'liaison' ? () => false : (id) => id === myStage);
  const [attnOpen, setAttnOpen] = useState(false);
  const jump = (slotId: string) => { setTab('run'); setF({ q: '', stage: '', hour: '', status: 'all' }); jumpToSlot(slotId); };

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
            <button type="button" className={`sum stagecard attn ${attn.red ? 'red' : attn.total ? 'amber' : 'green'}`} onClick={() => setAttnOpen(true)} aria-haspopup="dialog">
              <b className="sum-name">Needs attention</b>
              <span className="sum-line"><b>{attn.list.length}</b> ({attn.red} urgent){role === 'stage_manager' ? ` · ${attn.reqs.length} req open` : ''}</span>
              <span className="small" aria-hidden>›</span>
            </button>
            {role === 'stage_manager' && <button type="button" className="btn danger" onClick={() => setRaise(true)}>Raise incident</button>}
            {attnOpen && <AttentionPanel data={data} perms={perms} tz={tz} now={now} keep={keep} reqStage={role === 'liaison' ? () => false : (id) => id === myStage} onJump={role === 'stage_manager' ? jump : undefined} onClose={() => setAttnOpen(false)} />}
            {role === 'stage_manager' && !stage && <div className="card">No stage is assigned to you yet. Ask the war room.</div>}
            {role === 'stage_manager' && stage && tab === 'run' && <><FilterBar f={f} set={setF} data={data} tz={tz} showStage={false} /><StageBoard stage={stage} data={data} perms={perms} tz={tz} now={now} big f={f} /></>}
            {role === 'stage_manager' && stage && tab === 'reqs' && <Requirements stage={stage} data={data} perms={perms} tz={tz} />}
            {role === 'liaison' && (
              <>
                <FilterBar f={f} set={setF} data={data} tz={tz}
                  extra={<b className="small">{data.tasks.filter((t) => t.owner === 'liaison' && t.done).length}/{data.tasks.filter((t) => t.owner === 'liaison').length} done</b>} />
                {[...data.artists]
                  .filter((a) => artistMatches(data, a, f, now, tz))
                  .sort((a, b) => (Date.parse(a.call_at ?? '') || 9e15) - (Date.parse(b.call_at ?? '') || 9e15))
                  .map((a) => <ArtistCard key={a.id} a={a} data={data} perms={perms} tz={tz} now={now} />)}
              </>
            )}
          </>
        )}
      </main>
      {raise && <RaiseIncident onClose={() => setRaise(false)} defaultLocation={stage?.name} />}
      {toastMsg && <div className="toast" role="status">{toastMsg}</div>}
    </>
  );
}
