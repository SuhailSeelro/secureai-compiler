import { useState } from 'react';
import { Trash2, Code2, History as Hist, ShieldAlert } from 'lucide-react';
import { api } from '../services/api.js';
import { useAsync, timeAgo } from '../hooks/useLocalStorage.js';
import { useToasts } from '../hooks/useToasts.jsx';
import { Spinner, ErrorBox, Empty, LangChip, StatusBadge, SevBadge, Modal, ConfirmModal } from '../components/ui.jsx';

export default function HistoryPage({ openInWorkspace }) {
  const toast = useToasts();
  const [tab, setTab] = useState('exec');
  const [lang, setLang] = useState('');
  const [status, setStatus] = useState('');
  const ex = useAsync(() => api.executions({ limit: 100, language: lang, status }), [lang, status]);
  const sc = useAsync(() => api.scans(), []);
  const [detail, setDetail] = useState(null);
  const [confirm, setConfirm] = useState(null);

  const openExec = async (id) => { try { setDetail({ type: 'exec', data: await api.execution(id) }); } catch (e) { toast.error(e.message); } };
  const openScan = async (id) => { try { setDetail({ type: 'scan', data: await api.scan_detail(id) }); } catch (e) { toast.error(e.message); } };
  const clear = (fn, r, msg) => setConfirm({ title: 'Clear history?', message: msg, run: async () => { try { await fn(); toast.success('History cleared'); r(); } catch (e) { toast.error(e.message); } } });

  return (
    <div className="page">
      <div className="page-head"><div><h1>History</h1><p>Execution history and security scan history stored in the database.</p></div></div>
      <div className="subtabs" style={{ marginBottom: 14 }}><button className={`subtab ${tab === 'exec' ? 'active' : ''}`} onClick={() => setTab('exec')}><Hist size={13} /> Executions {ex.data ? `(${ex.data.total})` : ''}</button>
        <button className={`subtab ${tab === 'scan' ? 'active' : ''}`} onClick={() => setTab('scan')}><ShieldAlert size={13} /> Security scans {sc.data ? `(${sc.data.total})` : ''}</button></div>

      {tab === 'exec' && <>
        <div className="row" style={{ marginBottom: 12 }}>
          <select style={{ width: 'auto' }} value={lang} onChange={(e) => setLang(e.target.value)} aria-label="Language filter"><option value="">All languages</option><option value="python">Python</option><option value="cpp">C++</option><option value="java">Java</option><option value="minic">MiniC</option></select>
          <select style={{ width: 'auto' }} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status filter"><option value="">All statuses</option>{['success', 'compile_error', 'runtime_error', 'timeout', 'output_limit'].map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</select>
          <span className="grow" /><button className="btn btn-danger btn-sm" disabled={!ex.data?.total} onClick={() => clear(api.clearExecutions, ex.reload, 'All execution records will be deleted.')}><Trash2 size={14} />Clear</button></div>
        {ex.loading && !ex.data && <Spinner />}{ex.error && <ErrorBox error={ex.error} retry={ex.reload} />}
        {ex.data && (ex.data.items.length === 0 ? <div className="card"><Empty icon={Hist} title="No executions recorded">Run a program from the workspace and it will show up here.</Empty></div> :
          <div className="table-wrap"><table><thead><tr><th>#</th><th>File</th><th>Mode</th><th>Status</th><th>Exit</th><th>Time</th><th>When</th></tr></thead><tbody>
            {ex.data.items.map((e) => <tr key={e.id} className="click" onClick={() => openExec(e.id)}><td className="dim">{e.id}</td><td><div className="row" style={{ gap: 8 }}><LangChip lang={e.language} />{e.entry}</div></td><td>{e.mode}</td><td><StatusBadge status={e.status} /></td><td className="mono">{e.exit_code ?? '-'}</td><td className="mono">{e.duration_ms} ms</td><td className="small dim">{timeAgo(e.created_at)}</td></tr>)}</tbody></table></div>)}
      </>}

      {tab === 'scan' && <>
        <div className="row" style={{ marginBottom: 12 }}><span className="grow" /><button className="btn btn-danger btn-sm" disabled={!sc.data?.total} onClick={() => clear(api.clearScans, sc.reload, 'All security scan records will be deleted.')}><Trash2 size={14} />Clear</button></div>
        {sc.loading && !sc.data && <Spinner />}{sc.error && <ErrorBox error={sc.error} retry={sc.reload} />}
        {sc.data && (sc.data.items.length === 0 ? <div className="card"><Empty icon={ShieldAlert} title="No scans yet">Use "Scan" in the workspace toolbar.</Empty></div> :
          <div className="table-wrap"><table><thead><tr><th>#</th><th>File</th><th>Findings</th><th>Severity breakdown</th><th>When</th></tr></thead><tbody>
            {sc.data.items.map((s) => <tr key={s.id} className="click" onClick={() => openScan(s.id)}><td className="dim">{s.id}</td><td><div className="row" style={{ gap: 8 }}><LangChip lang={s.language} />{s.file_name || '(unnamed)'}</div></td><td>{s.total}</td>
              <td><div className="row" style={{ gap: 4 }}>{Object.entries(s.counts).filter(([, v]) => v > 0).map(([k, v]) => <span key={k} className={`badge sev-${k}`}>{k} {v}</span>)}{s.total === 0 && <span className="dim small">none</span>}</div></td><td className="small dim">{timeAgo(s.created_at)}</td></tr>)}</tbody></table></div>)}
      </>}

      {detail?.type === 'exec' && (
        <Modal wide title={`Execution #${detail.data.id}: ${detail.data.entry}`} onClose={() => setDetail(null)} footer={<button className="btn btn-primary" onClick={() => { openInWorkspace({ scratch: { language: detail.data.language, files: [{ name: detail.data.entry, content: detail.data.code }] } }); }}><Code2 size={15} />Open code in editor</button>}>
          <div className="row"><StatusBadge status={detail.data.status} /><span className="mono small">exit {detail.data.exit_code ?? '-'} · {detail.data.duration_ms} ms · {timeAgo(detail.data.created_at)}</span></div>
          <b>Code</b><pre className="card mono" style={{ margin: 0, maxHeight: 220, overflow: 'auto', padding: 12 }}>{detail.data.code}</pre>
          {detail.data.stdout && <><b>Output</b><pre className="card mono" style={{ margin: 0, maxHeight: 160, overflow: 'auto', padding: 12, whiteSpace: 'pre-wrap' }}>{detail.data.stdout}</pre></>}
          {detail.data.stderr && <><b>Errors</b><pre className="card mono" style={{ margin: 0, maxHeight: 160, overflow: 'auto', padding: 12, whiteSpace: 'pre-wrap', color: 'var(--err-soft)' }}>{detail.data.stderr}</pre></>}
        </Modal>)}
      {detail?.type === 'scan' && (
        <Modal wide title={`Security scan #${detail.data.id}: ${detail.data.file_name || detail.data.language}`} onClose={() => setDetail(null)}>
          {detail.data.findings.length === 0 && <div className="note">No findings were reported by this scan.</div>}
          {detail.data.findings.map((f) => <div key={f.id} className={`finding ${f.severity}`}><div className="row"><SevBadge sev={f.severity} /><b>{f.name}</b><span className="dim mono small">line {f.line}</span><span className={`badge ${f.evidence === 'heuristic' ? 'warn' : 'ok'}`}>{f.evidence}</span></div><pre>{f.snippet}</pre><div className="why">{f.explanation}</div><div className="fix"><b>Fix: </b>{f.fix}</div></div>)}
        </Modal>)}
      {confirm && <ConfirmModal title={confirm.title} message={confirm.message} confirmLabel="Clear" danger onClose={() => setConfirm(null)} onConfirm={confirm.run} />}
    </div>
  );
}
