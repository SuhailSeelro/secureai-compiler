import { useState } from 'react';
import ThemeToggle from '../components/ThemeToggle.jsx';
import { LayoutDashboard, Code2, FolderKanban, History, Settings, Menu, ShieldCheck, X } from 'lucide-react';

export const NAV = [['dashboard', 'Dashboard', LayoutDashboard], ['workspace', 'Workspace', Code2], ['projects', 'Projects', FolderKanban], ['history', 'History', History], ['settings', 'Settings', Settings]];

export default function AppLayout({ route, go, children, health, demo }) {
  const [open, setOpen] = useState(false);
  const nav = (id) => { setOpen(false); go(id); };
  return (
    <div className="shell">
      <div className={`scrim ${open ? 'open' : ''}`} onClick={() => setOpen(false)} />
      <aside className={`sidebar ${open ? 'open' : ''}`} aria-label="Main navigation">
        <div className="brand"><div className="brand-mark"><ShieldCheck size={20} /></div><div><b>SecureAI</b><span>Compiler Studio</span></div>
          <button className="icon-btn" style={{ marginLeft: 'auto', display: open ? 'grid' : 'none' }} aria-label="Close menu" onClick={() => setOpen(false)}><X size={18} /></button></div>
        {NAV.map(([id, label, Icon]) => (
          <button key={id} className={`nav-link ${route === id ? 'active' : ''}`} onClick={() => nav(id)} aria-current={route === id ? 'page' : undefined}><Icon size={18} />{label}</button>
        ))}
        <div className="sidebar-foot">
          <ThemeToggle />
          <div className="row" style={{ gap: 7 }}><span className="dot" style={{ background: health === 'ok' ? 'var(--ok)' : health === 'down' ? 'var(--crit)' : 'var(--med)' }} />
            Backend {health === 'ok' ? 'online' : health === 'down' ? 'offline' : 'checking…'}</div>
          <div>v1.0.0 · Compiler Construction project</div>
        </div>
      </aside>
      <div className="main">
        <div className="mobile-bar"><button className="icon-btn" aria-label="Open menu" onClick={() => setOpen(true)}><Menu size={22} /></button><b>SecureAI Compiler</b></div>
        {demo && <div className="demo-banner" role="note">{demo === 'browser'
          ? <><b>Browser demo.</b> Everything runs inside your browser and nothing is sent to a server. The compiler pipeline, optimiser, security scanner and MiniC programs work; running Python, C++ and Java, saving projects, PDF reports and AI need the full app on your own computer.</>
          : <><b>Public demo.</b> The compiler pipeline, optimiser and security scanner work here. Running code, saving projects, settings and AI are disabled; run the project on your own computer for the full app.</>}</div>}
        {children}
      </div>
    </div>
  );
}
