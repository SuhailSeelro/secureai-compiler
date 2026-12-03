import { useCallback, useEffect, useState } from 'react';
import AppLayout from './layouts/AppLayout.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Workspace from './pages/Workspace.jsx';
import Projects from './pages/Projects.jsx';
import HistoryPage from './pages/History.jsx';
import SettingsPage from './pages/Settings.jsx';
import { api } from './services/api.js';

const parse = () => { const [route = 'dashboard', arg] = window.location.hash.replace(/^#\/?/, '').split('/'); return { route: ['dashboard', 'workspace', 'projects', 'history', 'settings'].includes(route) ? route : 'dashboard', arg }; };

export default function App() {
  const [loc, setLoc] = useState(parse);
  const [health, setHealth] = useState('checking');
  const [demo, setDemo] = useState(false);   // false | true (server demo) | 'browser'
  const [openSpec, setOpenSpec] = useState(null);   // what the workspace should load: {projectId} | {scratch:{language,files}}
  const [visited, setVisited] = useState({ [parse().route]: true });

  useEffect(() => { const h = () => setLoc(parse()); window.addEventListener('hashchange', h); return () => window.removeEventListener('hashchange', h); }, []);
  useEffect(() => { setVisited((v) => ({ ...v, [loc.route]: true })); }, [loc.route]);
  useEffect(() => {
    let live = true;
    const ping = () => api.health().then((h) => { if (live) { setHealth(h.status === 'ok' ? 'ok' : 'down'); setDemo(h.demo || false); } }).catch(() => live && setHealth('down'));
    ping(); const t = setInterval(ping, 15000);
    return () => { live = false; clearInterval(t); };
  }, []);
  useEffect(() => { if (loc.route === 'workspace' && loc.arg) setOpenSpec({ projectId: Number(loc.arg), n: Date.now() }); }, [loc.route, loc.arg]);

  const go = useCallback((route, arg) => { window.location.hash = `#/${route}${arg ? '/' + arg : ''}`; }, []);
  const openInWorkspace = useCallback((spec) => { setOpenSpec({ ...spec, n: Date.now() }); window.location.hash = '#/workspace'; }, []);

  return (
    <AppLayout route={loc.route} go={go} health={health} demo={demo}>
      {loc.route === 'dashboard' && <Dashboard go={go} openInWorkspace={openInWorkspace} />}
      {visited.workspace && <div style={{ display: loc.route === 'workspace' ? 'block' : 'none', flex: 1, minHeight: 0 }}><Workspace active={loc.route === 'workspace'} openSpec={openSpec} go={go} /></div>}
      {loc.route === 'projects' && <Projects go={go} openInWorkspace={openInWorkspace} />}
      {loc.route === 'history' && <HistoryPage openInWorkspace={openInWorkspace} />}
      {loc.route === 'settings' && <SettingsPage />}
    </AppLayout>
  );
}
