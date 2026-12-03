import { useEffect, useState } from 'react';
import { Loader2, RefreshCw, CheckCircle2, XCircle, Save, PlugZap, Lock } from 'lucide-react';
import { api } from '../services/api.js';
import { useAsync, useLocalStorage } from '../hooks/useLocalStorage.js';
import { useToasts } from '../hooks/useToasts.jsx';
import { Spinner, ErrorBox } from '../components/ui.jsx';
import { THEMES } from '../editor/monacoSetup';
import { SHORTCUTS } from './Workspace.jsx';
import ThemeToggle from '../components/ThemeToggle.jsx';
import { EDITOR_KEY } from '../hooks/theme.js';

export default function SettingsPage() {
  const [tab, setTab] = useState('general');
  const tabs = [['general', 'Editor'], ['compiler', 'Compiler & toolchain'], ['ai', 'AI assistant'], ['keys', 'Keyboard shortcuts']];
  return (
    <div className="page">
      <div className="page-head"><div><h1>Settings</h1><p>Editor preferences are stored in this browser; compiler and AI settings are stored in the database.</p></div></div>
      <div className="subtabs" style={{ marginBottom: 16 }}>{tabs.map(([id, l]) => <button key={id} className={`subtab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>{l}</button>)}</div>
      {tab === 'general' && <General />}{tab === 'compiler' && <Compiler />}{tab === 'ai' && <AI />}
      {tab === 'keys' && <div className="card"><h2>Keyboard shortcuts</h2><div className="table-wrap"><table><tbody>{SHORTCUTS.map(([a, k]) => <tr key={a}><td>{a}</td><td className="mono">{k}</td></tr>)}</tbody></table></div></div>}
    </div>
  );
}

function General() {
  const [s, setS] = useLocalStorage(EDITOR_KEY, { theme: 'auto', fontSize: 14, wordWrap: 'off', minimap: false });
  return (
    <div className="grid" style={{ maxWidth: 640 }}>
    <div className="card"><h2>Appearance</h2><div className="grid">
      <div className="row spread"><div><div>Colour theme</div><div className="small muted">System follows your operating system setting.</div></div><ThemeToggle labels /></div></div></div>
    <div className="card"><h2>Editor</h2><div className="grid">
      <div className="field-row"><label>Theme<select value={s.theme} onChange={(e) => setS({ ...s, theme: e.target.value })}>{THEMES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Font size ({s.fontSize}px)<input type="range" min="10" max="32" value={s.fontSize} onChange={(e) => setS({ ...s, fontSize: +e.target.value })} /></label></div>
      <label className="check"><input type="checkbox" checked={s.wordWrap === 'on'} onChange={(e) => setS({ ...s, wordWrap: e.target.checked ? 'on' : 'off' })} />Word wrap</label>
      <label className="check"><input type="checkbox" checked={s.minimap} onChange={(e) => setS({ ...s, minimap: e.target.checked })} />Show minimap</label>
      <div className="small muted">Changes apply to the workspace editor immediately. "Auto" switches the editor between its dark and light theme with the app.</div></div></div>
    </div>
  );
}

function Compiler() {
  const toast = useToasts();
  const status = useAsync(() => api.status(), []);
  const cfg = useAsync(() => api.settings(), []);
  const [f, setF] = useState(null);
  const [saving, setSaving] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  useEffect(() => { if (cfg.data) setF(cfg.data); }, [cfg.data]);
  if ((status.loading && !status.data) || !f) return <Spinner />;
  if (status.error || cfg.error) return <ErrorBox error={status.error || cfg.error} retry={() => { status.reload(); cfg.reload(); }} />;
  const sb = status.data.sandbox;
  const save = async () => {
    setSaving(true);
    try { const body = {}; ['exec_timeout_seconds', 'compile_timeout_seconds', 'exec_memory_mb'].forEach((k) => (body[k] = Number(f[k]))); ['python_path', 'gxx_path', 'javac_path', 'java_path'].forEach((k) => { if (f[k] !== cfg.data[k]) body[k] = f[k]; });
      await api.saveSettings(body); toast.success('Compiler settings saved'); cfg.reload(); status.reload(); } catch (e) { toast.error(e.message); } finally { setSaving(false); }
  };
  return (
    <div className="grid grid-2">
      <div className="card"><div className="row spread"><h2 style={{ margin: 0 }}>Toolchain detection</h2>
        <button className="btn btn-sm" disabled={refreshing} onClick={async () => { setRefreshing(true); try { await api.status(true); status.reload(); toast.info('Toolchain re-scanned'); } finally { setRefreshing(false); } }}>{refreshing ? <Loader2 className="spin" size={14} /> : <RefreshCw size={14} />}Re-detect</button></div>
        <div className="list" style={{ marginTop: 12 }}>{status.data.tools.map((t) => <div key={t.id} className="list-item" style={{ cursor: 'default' }}>{t.available ? <CheckCircle2 color="var(--ok)" size={18} /> : <XCircle color="var(--crit)" size={18} />}
          <div className="grow"><div>{t.name}</div><div className="small dim mono" style={{ overflowWrap: 'anywhere' }}>{t.available ? `${t.version} · ${t.path}` : `Not found (${t.required_for} unavailable)`}</div></div></div>)}</div>
        <div className={`note ${sb.trusted_local_only ? 'warn' : ''}`} style={{ marginTop: 12 }}><div className="row" style={{ gap: 6 }}><Lock size={14} /><b>Isolation level: {sb.level}</b></div><div className="small" style={{ marginTop: 4 }}>{sb.mechanism}</div>
          <ul className="small" style={{ margin: '6px 0 0', paddingLeft: 18 }}><li>Network isolated: {sb.network_isolated ? 'yes' : 'no'}</li><li>File system restricted: {sb.filesystem_restricted ? 'yes' : 'no'}</li><li>Memory limit: {sb.memory_limit ? 'yes' : 'no'}</li>{sb.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
          {sb.trusted_local_only && <div className="small" style={{ marginTop: 6 }}><b>Run only code you trust at this isolation level.</b> A timeout is not a security sandbox.</div>}</div></div>
      <div className="card"><h2>Limits & paths</h2><div className="grid">
        <div className="field-row"><label>Run timeout (s)<input type="number" min="1" max="60" value={f.exec_timeout_seconds} onChange={(e) => setF({ ...f, exec_timeout_seconds: e.target.value })} /></label>
          <label>Compile timeout (s)<input type="number" min="5" max="120" value={f.compile_timeout_seconds} onChange={(e) => setF({ ...f, compile_timeout_seconds: e.target.value })} /></label>
          <label>Memory limit (MB)<input type="number" min="32" max="2048" value={f.exec_memory_mb} onChange={(e) => setF({ ...f, exec_memory_mb: e.target.value })} /></label></div>
        {[['python_path', 'Python interpreter path'], ['gxx_path', 'g++ / clang++ path'], ['javac_path', 'javac path'], ['java_path', 'java path']].map(([k, l]) => <label key={k}>{l} (optional override)<input value={f[k] || ''} placeholder="auto-detect" onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>)}
        <div><button className="btn btn-primary" onClick={save} disabled={saving}>{saving ? <Loader2 className="spin" size={15} /> : <Save size={15} />}Save</button></div></div></div>
    </div>
  );
}

function AI() {
  const toast = useToasts();
  const cfg = useAsync(() => api.settings(), []);
  const [endpoint, setEndpoint] = useState('');
  const [model, setModel] = useState('');
  const [test, setTest] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (cfg.data) { setEndpoint(cfg.data.ollama_endpoint); setModel(cfg.data.ollama_model); } }, [cfg.data]);
  const runTest = async () => { setBusy(true); try { setTest(await api.aiStatus(endpoint)); } catch (e) { setTest({ reachable: false, error: e.message, models: [], endpoint }); } finally { setBusy(false); } };
  const save = async () => { try { await api.saveSettings({ ollama_endpoint: endpoint, ollama_model: model }); toast.success('AI settings saved'); } catch (e) { toast.error(e.message); } };
  if (cfg.loading && !cfg.data) return <Spinner />;
  return (
    <div className="card" style={{ maxWidth: 680 }}><h2>Ollama (optional)</h2>
      <div className="note" style={{ marginBottom: 14 }}>The AI assistant uses a local Ollama server. If Ollama is not installed or not running, everything else in the application keeps working.</div>
      <div className="grid"><label>Endpoint<input value={endpoint} onChange={(e) => setEndpoint(e.target.value)} placeholder="http://127.0.0.1:11434" /></label>
        <label>Model<input list="models" value={model} onChange={(e) => setModel(e.target.value)} placeholder="e.g. qwen2.5-coder:7b" /><datalist id="models">{(test?.models || []).map((m) => <option key={m} value={m} />)}</datalist></label>
        <div className="row"><button className="btn" onClick={runTest} disabled={busy}>{busy ? <Loader2 className="spin" size={15} /> : <PlugZap size={15} />}Test connection</button><button className="btn btn-primary" onClick={save}><Save size={15} />Save</button></div>
        {test && (test.reachable ? <div className="note"><CheckCircle2 size={14} style={{ verticalAlign: -2 }} /> Connected. {test.models.length ? `Installed models: ${test.models.join(', ')}` : 'No models installed yet (run "ollama pull <model>").'}
          {test.models.length > 0 && <div className="row" style={{ marginTop: 8 }}>{test.models.map((m) => <button key={m} className={`btn btn-sm ${m === model ? 'btn-primary' : ''}`} onClick={() => setModel(m)}>{m}</button>)}</div>}</div>
          : <div className="err-box">Not reachable: {test.error}</div>)}</div></div>
  );
}
