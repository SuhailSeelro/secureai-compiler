import { FolderKanban, Play, ShieldAlert, Languages, Plus, Code2, Wrench, CheckCircle2, XCircle, Activity, FileCode2, Lock } from 'lucide-react';
import { api } from '../services/api.js';
import { useAsync, timeAgo } from '../hooks/useLocalStorage.js';
import { Spinner, ErrorBox, Empty, LangChip, LANGS } from '../components/ui.jsx';

const SEV = [['critical', 'var(--crit)'], ['high', 'var(--high)'], ['medium', 'var(--med)'], ['low', 'var(--low)'], ['info', 'var(--info)']];

export default function Dashboard({ go, openInWorkspace }) {
  const { loading, data: d, error, reload } = useAsync(() => api.dashboard(), []);
  if (loading && !d) return <div className="page"><Spinner label="Loading dashboard…" /></div>;
  if (error) return <div className="page"><ErrorBox error={error} retry={reload} /></div>;
  const s = d.stats, totalF = s.security_findings;
  const rate = s.executions ? Math.round((s.successful_executions / s.executions) * 100) : null;
  const quick = (lang) => openInWorkspace({ newLang: lang });
  return (
    <div className="page">
      <div className="page-head"><div><h1>Dashboard</h1><p>Live overview of your projects, executions and security scans.</p></div>
        <div className="row"><button className="btn btn-primary" onClick={() => go('workspace')}><Code2 size={16} />Open workspace</button><button className="btn" onClick={() => go('projects')}><Plus size={16} />New project</button></div></div>

      <div className="grid grid-4">
        <div className="card stat"><FolderKanban size={18} color="var(--blue)" /><div className="num">{s.projects}</div><div className="lbl">Saved projects</div></div>
        <div className="card stat"><Play size={18} color="var(--cyan)" /><div className="num">{s.executions}</div><div className="lbl">Code executions</div>
          <div className="sub">{rate === null ? 'No runs yet' : `${rate}% successful${s.average_run_ms !== null ? ` · avg ${s.average_run_ms} ms` : ''}`}</div></div>
        <div className="card stat"><ShieldAlert size={18} color="var(--high)" /><div className="num">{totalF}</div><div className="lbl">Security findings</div>
          <div className="sub">{s.security_scans} scan{s.security_scans === 1 ? '' : 's'} performed</div>
          {totalF > 0 && <div className="sevbar" aria-label="Findings by severity">{SEV.map(([k, c]) => s.findings_by_severity[k] > 0 && <i key={k} title={`${k}: ${s.findings_by_severity[k]}`} style={{ width: `${(s.findings_by_severity[k] / totalF) * 100}%`, background: c }} />)}</div>}</div>
        <div className="card stat"><Languages size={18} color="var(--blue)" /><div className="num">{d.languages.filter((l) => l.executable).length}<span className="dim" style={{ fontSize: 18 }}> / {d.languages.length}</span></div><div className="lbl">Languages ready</div>
          <div className="sub">{d.languages.map((l) => l.name.split(' ')[0]).join(' · ')}</div></div>
      </div>

      <div className="grid grid-2" style={{ marginTop: 16 }}>
        <div className="card"><h2><Wrench size={16} />Compiler & toolchain status</h2>
          <div className="list">{d.toolchain.map((t) => (
            <div key={t.id} className="list-item" style={{ cursor: 'default' }}>{t.available ? <CheckCircle2 size={18} color="var(--ok)" /> : <XCircle size={18} color="var(--crit)" />}
              <div className="grow"><div>{t.name}</div><div className="small dim mono" style={{ overflowWrap: 'anywhere' }}>{t.available ? t.version || t.path : 'Not found. See Settings → Compiler.'}</div></div></div>))}</div>
          <div className={`note ${d.sandbox.trusted_local_only ? 'warn' : ''}`} style={{ marginTop: 12 }}>
            <div className="row" style={{ gap: 6 }}><Lock size={14} /><b>Execution isolation: {d.sandbox.level}</b></div>
            <div className="small" style={{ marginTop: 4 }}>{d.sandbox.mechanism}.{d.sandbox.trusted_local_only ? ' Run only code you trust: file-system access is not fully restricted at this level.' : ''}</div></div></div>

        <div className="card"><h2><FileCode2 size={16} />Recent projects</h2>
          {d.recent_projects.length === 0 ? <Empty icon={FolderKanban} title="No projects yet">Save your first file from the workspace to see it here.</Empty> :
            <div className="list">{d.recent_projects.map((p) => (
              <button key={p.id} className="list-item" onClick={() => go('workspace', p.id)}><LangChip lang={p.language} /><div className="grow"><div>{p.name}</div><div className="small dim">{LANGS[p.language]} · {p.file_count} file{p.file_count === 1 ? '' : 's'}</div></div><span className="small dim">{timeAgo(p.updated_at)}</span></button>))}</div>}</div>

        <div className="card"><h2>Quick actions</h2>
          <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))' }}>
            {d.languages.map((l) => <button key={l.id} className="btn" onClick={() => quick(l.id)} style={{ justifyContent: 'flex-start' }}><LangChip lang={l.id} />New {l.name.split(' ')[0]} file</button>)}
            <button className="btn" onClick={() => go('history')} style={{ justifyContent: 'flex-start' }}><Activity size={16} />View history</button></div></div>

        <div className="card"><h2><Activity size={16} />Recent activity</h2>
          {d.recent_activity.length === 0 ? <Empty icon={Activity} title="Nothing yet">Runs, scans and project changes will be listed here.</Empty> :
            <div className="timeline">{d.recent_activity.map((a) => <div key={a.id} className="ev"><span className="dot" /><span style={{ overflowWrap: 'anywhere' }}>{a.message}</span><span className="small dim">{timeAgo(a.created_at)}</span></div>)}</div>}</div>
      </div>
    </div>
  );
}
