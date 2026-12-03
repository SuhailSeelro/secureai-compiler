import { useState } from 'react';
import { Plus, FolderOpen, Pencil, Trash2, Download, History as Hist, Search, FolderKanban, RotateCcw } from 'lucide-react';
import { api, download } from '../services/api.js';
import { useAsync, timeAgo } from '../hooks/useLocalStorage.js';
import { useToasts } from '../hooks/useToasts.jsx';
import { Spinner, ErrorBox, Empty, LangChip, LANGS, Modal, ConfirmModal, PromptModal } from '../components/ui.jsx';

export default function Projects({ go }) {
  const toast = useToasts();
  const { loading, data, error, reload } = useAsync(() => api.projects(), []);
  const [q, setQ] = useState('');
  const [modal, setModal] = useState(null);
  const list = (data || []).filter((p) => p.name.toLowerCase().includes(q.toLowerCase()));
  const act = async (fn, ok) => { try { await fn(); ok && toast.success(ok); reload(); } catch (e) { toast.error(e.message); } };
  const exportZip = async (p) => { try { download(await api.exportProject(p.id), `${p.name.replace(/\W+/g, '_')}.zip`); } catch (e) { toast.error(e.message); } };

  return (
    <div className="page">
      <div className="page-head"><div><h1>Projects</h1><p>Projects are stored in the local SQLite database and persist across restarts.</p></div>
        <button className="btn btn-primary" onClick={() => setModal({ create: true })}><Plus size={16} />New project</button></div>
      <div style={{ position: 'relative', maxWidth: 380, marginBottom: 16 }}><Search size={15} style={{ position: 'absolute', left: 11, top: 11, color: 'var(--dim)' }} /><input style={{ paddingLeft: 34 }} placeholder="Search projects" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search projects" /></div>
      {loading && !data && <Spinner />}{error && <ErrorBox error={error} retry={reload} />}
      {data && list.length === 0 && <div className="card"><Empty icon={FolderKanban} title={q ? 'No matching projects' : 'No projects yet'}>{q ? 'Try a different search.' : 'Create a project to start coding. Each project keeps its files and a version history.'}</Empty></div>}
      <div className="grid grid-2">
        {list.map((p) => (
          <div key={p.id} className="card">
            <div className="row"><LangChip lang={p.language} /><div className="grow"><h2 style={{ margin: 0 }}>{p.name}</h2><div className="small dim">{LANGS[p.language]} · {p.file_count} file{p.file_count === 1 ? '' : 's'} · modified {timeAgo(p.updated_at)}</div></div></div>
            <div className="row" style={{ marginTop: 14 }}>
              <button className="btn btn-primary btn-sm" onClick={() => go('workspace', p.id)}><FolderOpen size={14} />Open</button>
              <button className="btn btn-sm" onClick={() => setModal({ rename: p })}><Pencil size={14} />Rename</button>
              <button className="btn btn-sm" onClick={() => setModal({ history: p })}><Hist size={14} />History</button>
              <button className="btn btn-sm" onClick={() => exportZip(p)}><Download size={14} />ZIP</button>
              <button className="btn btn-sm btn-danger" onClick={() => setModal({ del: p })}><Trash2 size={14} />Delete</button></div>
          </div>))}
      </div>
      {modal?.create && <Create onClose={() => setModal(null)} onCreate={async (v) => { try { const p = await api.createProject(v); toast.success(`Created "${p.name}"`); go('workspace', p.id); } catch (e) { toast.error(e.message); } }} />}
      {modal?.rename && <PromptModal title="Rename project" label="Project name" initial={modal.rename.name} confirmLabel="Rename" onClose={() => setModal(null)} onSubmit={(name) => act(() => api.saveProject(modal.rename.id, { name }), 'Renamed')} />}
      {modal?.del && <ConfirmModal title={`Delete "${modal.del.name}"?`} message="The project, all of its files and its version history are permanently removed." confirmLabel="Delete" danger onClose={() => setModal(null)} onConfirm={() => act(() => api.deleteProject(modal.del.id), 'Project deleted')} />}
      {modal?.history && <HistoryModal project={modal.history} onClose={() => setModal(null)} onRestored={reload} />}
    </div>
  );
}

function Create({ onClose, onCreate }) {
  const [name, setName] = useState('');
  const [language, setLanguage] = useState('python');
  return (
    <Modal title="New project" onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn btn-primary" disabled={!name.trim()} onClick={() => { onCreate({ name: name.trim(), language }); onClose(); }}>Create</button></>}>
      <label>Name<input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="My compiler experiment" maxLength={120} /></label>
      <label>Language<select value={language} onChange={(e) => setLanguage(e.target.value)}>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <div className="small muted">A starter template for the chosen language is added automatically.</div>
    </Modal>
  );
}

function HistoryModal({ project, onClose, onRestored }) {
  const toast = useToasts();
  const { loading, data, error, reload } = useAsync(() => api.history(project.id), [project.id]);
  return (
    <Modal title={`History: ${project.name}`} onClose={onClose}>
      {loading && <Spinner />}{error && <ErrorBox error={error} />}
      {data && <div className="table-wrap"><table><thead><tr><th>Version</th><th>Label</th><th>When</th><th>Files</th><th /></tr></thead><tbody>
        {data.map((v, i) => <tr key={v.id}><td className="mono">#{v.id}{i === 0 && <span className="badge ok" style={{ marginLeft: 6 }}>current</span>}</td><td>{v.label}</td><td>{timeAgo(v.created_at)}</td><td className="small">{v.files.join(', ')}</td>
          <td>{i > 0 && <button className="btn btn-sm" onClick={async () => { try { await api.restore(project.id, v.id); toast.success(`Restored version #${v.id}`); onRestored(); reload(); } catch (e) { toast.error(e.message); } }}><RotateCcw size={13} />Restore</button>}</td></tr>)}</tbody></table></div>}
      <div className="small muted">The latest 50 saved versions are kept. Restoring creates a new version, so nothing is lost.</div>
    </Modal>
  );
}
