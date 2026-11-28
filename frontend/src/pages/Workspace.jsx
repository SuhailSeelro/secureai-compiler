import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Play, Hammer, Workflow, ShieldAlert, Zap, Sparkles, Save, FilePlus, FileText, Download, Eraser, Copy, Plus, Minus, WrapText, Keyboard, X, Lock, PanelRight, PanelBottom, FileDown, Loader2, FolderDown } from 'lucide-react';
import CodeEditor from '../editor/CodeEditor.jsx';
import { THEMES } from '../editor/monacoSetup';
import Terminal from '../components/Terminal.jsx';
import PipelinePanel from '../components/PipelinePanel.jsx';
import SecurityPanel from '../components/SecurityPanel.jsx';
import OptimizerPanel from '../components/OptimizerPanel.jsx';
import AIPanel from '../components/AIPanel.jsx';
import { ConfirmModal, PromptModal, Modal, LANGS, EXT } from '../components/ui.jsx';
import { api, download } from '../services/api.js';
import { useToasts } from '../hooks/useToasts.jsx';
import { useLocalStorage, readLS } from '../hooks/useLocalStorage.js';
import { useTheme, editorThemeFor, EDITOR_KEY } from '../hooks/theme.js';

const NAME_RE = /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}$/;
const FILE_EXT = { python: ['.py'], cpp: ['.cpp', '.cc', '.cxx', '.h', '.hpp'], java: ['.java'], minic: ['.mc'] };
export const SHORTCUTS = [['Run program', 'Ctrl + Enter'], ['Save', 'Ctrl + S'], ['Compile only', 'Ctrl + Shift + B'], ['Analyse (compiler pipeline)', 'Ctrl + Shift + A'], ['Security scan', 'Ctrl + Shift + S'],
  ['Preview optimisation', 'Ctrl + Shift + O'], ['Toggle terminal', 'Ctrl + `'], ['Toggle tools panel', 'Ctrl + B'], ['Find', 'Ctrl + F'], ['Find and replace', 'Ctrl + H'], ['Fold / unfold', 'Ctrl + Shift + [ / ]'], ['Comment line', 'Ctrl + /'], ['Zoom editor font', 'Ctrl + mouse wheel']];
const SEV_MAP = { critical: 'error', high: 'error', medium: 'warning', low: 'info', info: 'info' };
const javaSkeleton = (n) => `public class ${n.replace(/\.java$/, '')} {\n}\n`;

export default function Workspace({ active, openSpec, go }) {
  const toast = useToasts();
  const [templates, setTemplates] = useState(null);
  const [project, setProject] = useState({ id: null, name: 'Untitled', language: 'python' });
  const [files, setFiles] = useState([]);   // {name, content, saved|null}
  const [cur, setCur] = useState(0);
  const [stdin, setStdin] = useState('');
  const [lines, setLines] = useState([]);
  const [problemSets, setProblemSets] = useState({ exec: [], pipeline: [], security: [] });
  const [running, setRunning] = useState(null);       // 'run' | 'compile' | null
  const [pipeline, setPipeline] = useState(null);
  const [scan, setScan] = useState(null);
  const [opt, setOpt] = useState({ result: null, error: '' });
  const [revert, setRevert] = useState(null);
  const [busy, setBusy] = useState({ pipeline: false, scan: false, opt: false, ai: false, save: false });
  const [ai, setAi] = useState({ status: null, answer: '', error: '' });
  const [lastRun, setLastRun] = useState(null);
  const [modal, setModal] = useState(null);
  const [menu, setMenu] = useState(false);
  const [goto, setGoto] = useState(null);
  const [settings, setSettings] = useLocalStorage(EDITOR_KEY, { theme: 'auto', fontSize: 14, wordWrap: 'off', minimap: false });
  const { resolved: appTheme } = useTheme();
  const [layout, setLayout] = useLocalStorage('secureai.layout', { right: 460, bottom: 250, showRight: true, showBottom: true, rightTab: 'pipeline', bottomTab: 'terminal' });
  const [mobile, setMobile] = useState(window.matchMedia('(max-width: 900px)').matches);
  const [mView, setMView] = useState('editor');

  // ---------- boot: templates + restore draft
  useEffect(() => {
    api.templates().then((t) => {
      setTemplates(t);
      const draft = readLS('secureai.draft', null);
      if (draft?.files?.length && !draft.project.id) { setProject(draft.project); setFiles(draft.files); setCur(Math.min(draft.cur || 0, draft.files.length - 1)); }
      else if (draft?.project?.id) { loadProject(draft.project.id, true); }
      else loadScratch('python', t);
    }).catch((e) => toast.error(e.message));
    api.aiStatus().then((s) => setAi((a) => ({ ...a, status: s }))).catch(() => {});
    const mq = window.matchMedia('(max-width: 900px)');
    const h = (e) => setMobile(e.matches);
    mq.addEventListener('change', h);
    return () => mq.removeEventListener('change', h);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadScratch = (language, t = templates, extra) => {
    const tpl = extra || [{ name: t[language].name, content: t[language].content }];
    setProject({ id: null, name: 'Untitled', language });
    setFiles(tpl.map((f) => ({ ...f, saved: extra ? null : f.content })));
    setCur(0); setPipeline(null); setScan(null); setOpt({ result: null, error: '' }); setRevert(null); setProblemSets({ exec: [], pipeline: [], security: [] });
  };
  const loadProject = async (id, silent) => {
    try {
      const p = await api.project(id);
      setProject({ id: p.id, name: p.name, language: p.language });
      setFiles(p.files.map((f) => ({ ...f, saved: f.content })));
      setCur(0); setPipeline(null); setScan(null); setOpt({ result: null, error: '' }); setRevert(null); setProblemSets({ exec: [], pipeline: [], security: [] });
      if (!silent) toast.success(`Opened "${p.name}"`);
    } catch (e) { toast.error(e.message); if (silent) { loadScratch('python', templates || await api.templates()); } }
  };
  useEffect(() => {
    if (!openSpec || !templates) return;
    if (openSpec.projectId && openSpec.projectId !== project.id) guard(() => loadProject(openSpec.projectId));
    if (openSpec.scratch) guard(() => loadScratch(openSpec.scratch.language, templates, openSpec.scratch.files));
    if (openSpec.newLang) guard(() => { loadScratch(openSpec.newLang); history.replaceState(null, '', '#/workspace'); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openSpec, templates]);

  // ---------- derived
  const file = files[cur] || { name: '', content: '' };
  const dirty = useMemo(() => files.some((f) => f.saved === null || f.saved === undefined || f.content !== f.saved), [files]);
  const problems = useMemo(() => [...problemSets.exec, ...problemSets.pipeline, ...problemSets.security], [problemSets]);
  const markers = useMemo(() => problems.filter((p) => !p.file || p.file === file.name), [problems, file.name]);
  const aiReady = !!(ai.status?.reachable && ai.status?.configured_model);

  // persist draft (scratch and saved) so a refresh never loses work
  useEffect(() => {
    if (!files.length) return;
    const t = setTimeout(() => { try { localStorage.setItem('secureai.draft', JSON.stringify({ project, files, cur })); } catch { /* ignore */ } }, 400);
    return () => clearTimeout(t);
  }, [project, files, cur]);
  useEffect(() => { const h = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ''; } }; window.addEventListener('beforeunload', h); return () => window.removeEventListener('beforeunload', h); }, [dirty]);

  const setContent = (v) => setFiles((fs) => fs.map((f, i) => (i === cur ? { ...f, content: v } : f)));
  const log = useCallback((kind, text) => setLines((l) => [...l.slice(-600), { kind, text }]), []);
  const setSet = (k, v) => setProblemSets((s) => ({ ...s, [k]: v }));
  const openRight = (tab) => { setLayout((l) => ({ ...l, showRight: true, rightTab: tab })); setMView('tools'); };
  const needFile = () => { if (!file.name) { toast.warning('Nothing to process: the editor is empty'); return false; } return true; };

  // ---------- run / compile
  const execute = async (mode) => {
    if (running || !needFile()) return;
    setRunning(mode); setLayout((l) => ({ ...l, showBottom: true, bottomTab: 'terminal' })); if (mobile) setMView('terminal');
    log('cmd', `${mode === 'run' ? '▶ Run' : '⚙ Compile'} ${file.name} (${LANGS[project.language]})`);
    try {
      const r = await (mode === 'run' ? api.execute : api.compile)({ language: project.language, files: files.map(({ name, content }) => ({ name, content })), entry: file.name, stdin, project_id: project.id });
      if (r.compile && r.compile.status === 'success' && project.language !== 'python' && project.language !== 'minic') log('ok', `✓ Compilation succeeded (${r.compile.duration_ms} ms)`);
      if (r.stdout) log('out', r.stdout.replace(/\n$/, ''));
      if (r.stderr.trim()) log('err', r.stderr.replace(/\s+$/, ''));
      const label = { success: 'ok', compile_error: 'err', runtime_error: 'err', timeout: 'warn', output_limit: 'warn' }[r.status];
      log(label, `■ ${r.status.replace('_', ' ')} · exit code ${r.exit_code ?? '-'} · ${r.duration_ms} ms · sandbox: ${r.sandbox}`);
      setSet('exec', r.diagnostics.map((d) => ({ ...d, source: r.status === 'compile_error' ? 'compiler' : 'runtime' })));
      if (r.diagnostics.length) setLayout((l) => ({ ...l, bottomTab: 'problems' }));
      setLastRun(r);
      if (mode === 'compile' && r.status === 'success') toast.success('Compiled successfully');
    } catch (e) { log('err', e.message); toast.error(e.message); }
    finally { setRunning(null); }
  };

  // ---------- analysis tools
  const analyze = async () => {
    if (!needFile()) return;
    setBusy((b) => ({ ...b, pipeline: true })); openRight('pipeline');
    try {
      const r = await api.pipeline(project.language, file.content);
      setPipeline(r);
      const ps = [...r.lex_errors.map((e) => ({ ...e, severity: 'error', source: 'lexer' })), ...r.syntax_errors.map((e) => ({ ...e, severity: 'error', source: 'parser' })), ...r.diagnostics.map((d) => ({ ...d, source: 'semantic' }))];
      setSet('pipeline', ps.map((p) => ({ ...p, file: file.name })));
      if (r.full_pipeline) { ps.some((p) => p.severity === 'error') ? toast.warning('Analysis found errors; see Problems') : toast.success('Analysis complete'); }
    } catch (e) { toast.error(e.message); } finally { setBusy((b) => ({ ...b, pipeline: false })); }
  };
  const runScan = async () => {
    if (!needFile()) return;
    setBusy((b) => ({ ...b, scan: true })); openRight('security');
    try {
      const r = await api.scan(project.language, file.content, file.name, project.id);
      setScan(r);
      setSet('security', r.findings.map((f) => ({ file: file.name, line: f.line, column: f.column, severity: SEV_MAP[f.severity], message: `${f.name}: ${f.fix}`, source: 'security' })));
      toast[r.total ? 'warning' : 'success'](r.total ? `${r.total} security finding(s)` : 'No findings from the implemented rules');
    } catch (e) { toast.error(e.message); } finally { setBusy((b) => ({ ...b, scan: false })); }
  };
  const previewOpt = async () => {
    if (!needFile()) return;
    setBusy((b) => ({ ...b, opt: true })); openRight('optimizer');
    try { setOpt({ result: await api.optimize(project.language, file.content), error: '' }); }
    catch (e) { setOpt({ result: null, error: e.message }); } finally { setBusy((b) => ({ ...b, opt: false })); }
  };
  const applyOpt = () => setModal({ confirm: { title: 'Apply optimised source?', message: `This replaces the content of ${file.name} with the optimised version. You can undo it afterwards with "Undo apply" or Ctrl+Z.`, confirmLabel: 'Apply', onConfirm: () => {
    setRevert({ name: file.name, content: file.content }); setContent(opt.result.optimized_source); setOpt({ result: null, error: '' }); toast.success('Optimised source applied');
  } } });
  const revertOpt = () => { setFiles((fs) => fs.map((f) => (f.name === revert.name ? { ...f, content: revert.content } : f))); setRevert(null); toast.info('Reverted to the previous source'); };

  // ---------- AI
  const aiCall = async (payload) => {
    setBusy((b) => ({ ...b, ai: true })); setAi((a) => ({ ...a, error: '', answer: '' })); openRight('ai');
    try { const r = await api.ai({ language: project.language, code: file.content, ...payload }); setAi((a) => ({ ...a, answer: r.response })); }
    catch (e) { setAi((a) => ({ ...a, error: e.message })); } finally { setBusy((b) => ({ ...b, ai: false })); }
  };
  const aiRun = (action) => {
    const errText = lastRun?.stderr || problems.map((p) => `${p.line}:${p.column} ${p.message}`).join('\n');
    const context = action === 'explain_security' ? JSON.stringify((scan?.findings || []).slice(0, 15).map(({ name, severity, line, snippet, explanation }) => ({ name, severity, line, snippet, explanation }))) : errText;
    if ((action === 'explain_error' || action === 'suggest_fix') && !context.trim()) return toast.info('There are no errors to explain yet. Run or compile first.');
    if (action === 'explain_security' && !scan) return toast.info('Run a security scan first.');
    aiCall({ action, context });
  };
  const aiExplainFinding = (f) => aiCall({ action: 'explain_security', context: JSON.stringify([{ name: f.name, severity: f.severity, line: f.line, snippet: f.snippet, explanation: f.explanation }]) });

  // ---------- project actions
  const save = async (nameOverride) => {
    if (!files.length) return;
    setBusy((b) => ({ ...b, save: true }));
    try {
      const payload = files.map(({ name, content }) => ({ name, content }));
      if (project.id) {
        await api.saveProject(project.id, { files: payload, language: project.language });
      } else {
        const p = await api.createProject({ name: nameOverride, language: project.language, files: payload });
        setProject({ id: p.id, name: p.name, language: p.language });
        history.replaceState(null, '', `#/workspace/${p.id}`);
      }
      setFiles((fs) => fs.map((f) => ({ ...f, saved: f.content })));
      toast.success('Saved');
    } catch (e) { toast.error(e.message); } finally { setBusy((b) => ({ ...b, save: false })); }
  };
  const onSave = () => (project.id ? save() : setModal({ prompt: { title: 'Save project', label: 'Project name', placeholder: 'e.g. Lexer experiments', confirmLabel: 'Save', onSubmit: save } }));
  const guard = (fn) => (dirty ? setModal({ confirm: { title: 'Discard unsaved changes?', message: 'The current editor has unsaved changes that will be lost.', confirmLabel: 'Discard', danger: true, onConfirm: fn } }) : fn());
  const newScratch = (lang) => guard(() => { loadScratch(lang); history.replaceState(null, '', '#/workspace'); });
  const addFile = () => {
    if (project.language === 'minic') return toast.info('MiniC projects use a single source file');
    setModal({ prompt: { title: 'New file', label: `File name (${FILE_EXT[project.language].join(', ')})`, placeholder: `util${EXT[project.language]}`, confirmLabel: 'Create',
      validate: (v) => (!NAME_RE.test(v) ? 'Use letters, digits, _ - . (no spaces or folders)' : !FILE_EXT[project.language].some((e) => v.toLowerCase().endsWith(e)) ? `Extension must be ${FILE_EXT[project.language].join(' / ')}` : files.some((f) => f.name.toLowerCase() === v.toLowerCase()) ? 'A file with this name already exists' : ''),
      onSubmit: (name) => { setFiles((fs) => [...fs, { name, content: project.language === 'java' && name.endsWith('.java') ? javaSkeleton(name) : '', saved: null }]); setCur(files.length); } } });
  };
  const removeFile = (i) => {
    if (files.length === 1) return toast.info('A project needs at least one file');
    setModal({ confirm: { title: `Remove ${files[i].name}?`, message: project.id ? 'The file is removed from the project when you save.' : 'The file will be removed from the editor.', confirmLabel: 'Remove', danger: true,
      onConfirm: () => { setFiles((fs) => fs.filter((_, k) => k !== i)); setCur((c) => Math.max(0, c >= i ? c - 1 : c)); } } });
  };
  const renameFile = (i) => setModal({ prompt: { title: 'Rename file', label: 'New name', initial: files[i].name, confirmLabel: 'Rename',
    validate: (v) => (!NAME_RE.test(v) ? 'Invalid name' : !FILE_EXT[project.language].some((e) => v.toLowerCase().endsWith(e)) ? `Extension must be ${FILE_EXT[project.language].join(' / ')}` : files.some((f, k) => k !== i && f.name.toLowerCase() === v.toLowerCase()) ? 'Name already used' : ''),
    onSubmit: (name) => setFiles((fs) => fs.map((f, k) => (k === i ? { ...f, name, saved: null } : f))) } });
  const changeLanguage = (lang) => {
    if (lang === project.language) return;
    const apply = () => { loadScratch(lang); };
    setModal({ confirm: { title: `Switch to ${LANGS[lang]}?`, message: `The editor is replaced by the ${LANGS[lang]} starter template.`, confirmLabel: 'Switch', onConfirm: apply } });
  };
  const clearEditor = () => setModal({ confirm: { title: 'Clear editor?', message: `Remove all text from ${file.name}? (Ctrl+Z restores it in the editor.)`, confirmLabel: 'Clear', danger: true, onConfirm: () => setContent('') } });
  const copyCode = () => navigator.clipboard?.writeText(file.content).then(() => toast.success('Copied to clipboard'), () => toast.error('Clipboard access was denied'));
  const exportFile = () => { download(new Blob([file.content], { type: 'text/plain;charset=utf-8' }), file.name); setMenu(false); };
  const exportZip = async () => { setMenu(false); if (!project.id || dirty) return toast.info('Save the project first to export it as a ZIP'); try { download(await api.exportProject(project.id), `${project.name.replace(/\W+/g, '_')}.zip`); } catch (e) { toast.error(e.message); } };
  const exportPdf = async () => { setMenu(false); try { toast.info('Generating report…'); download(await api.report({ language: project.language, code: file.content, title: `${project.name} - ${file.name}`, file_name: file.name }), `${project.name.replace(/\W+/g, '_')}_report.pdf`); } catch (e) { toast.error(e.message); } };

  // ---------- keyboard (when focus is outside Monaco; Monaco has its own bindings)
  const handlers = { run: () => execute('run'), compile: () => execute('compile'), save: onSave, analyze, scan: runScan, optimize: previewOpt };
  const hRef = useRef(handlers); hRef.current = handlers;
  useEffect(() => {
    if (!active) return;
    const h = (e) => {
      if (e.target.closest?.('.monaco-editor')) return;
      const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
      if (!mod) return;
      const map = { enter: () => hRef.current.run(), s: () => (e.shiftKey ? hRef.current.scan() : hRef.current.save()), b: () => (e.shiftKey ? hRef.current.compile() : setLayout((l) => ({ ...l, showRight: !l.showRight }))), a: () => e.shiftKey && hRef.current.analyze(), o: () => e.shiftKey && hRef.current.optimize(), '`': () => setLayout((l) => ({ ...l, showBottom: !l.showBottom })) };
      if (map[k]) { const r = map[k](); if (r !== false) e.preventDefault(); }
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [active, setLayout]);
  useEffect(() => {  // Ctrl+B / Ctrl+` also while the editor has focus
    if (!active) return;
    const h = (e) => { if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.target.closest?.('.monaco-editor')) { if (e.key === '`') { e.preventDefault(); setLayout((l) => ({ ...l, showBottom: !l.showBottom })); } } };
    window.addEventListener('keydown', h, true);
    return () => window.removeEventListener('keydown', h, true);
  }, [active, setLayout]);

  // ---------- resizing
  const drag = (kind) => (e) => {
    e.preventDefault();
    const sx = e.clientX, sy = e.clientY, sr = layout.right, sb = layout.bottom;
    const mv = (ev) => setLayout((l) => (kind === 'right' ? { ...l, right: Math.min(900, Math.max(320, sr + (sx - ev.clientX))) } : { ...l, bottom: Math.min(600, Math.max(120, sb + (sy - ev.clientY))) }));
    const up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  };
  const jump = (g) => { if (g.file) { const i = files.findIndex((f) => f.name === g.file); if (i >= 0) setCur(i); } setGoto({ ...g, n: Date.now() }); if (mobile) setMView('editor'); };

  if (!templates || !files.length) return <div className="center-pad" style={{ height: '100%' }}><Loader2 className="spin" />Preparing workspace…</div>;
  const showEditor = !mobile || mView === 'editor', showRight = mobile ? mView === 'tools' : layout.showRight, showBottom = mobile ? mView === 'terminal' : layout.showBottom;
  const rt = layout.rightTab;
  const sandbox = lastRun?.sandbox;

  return (
    <div className="ws" style={{ '--right': `${layout.right}px`, '--bottom': `${layout.bottom}px` }}>
      <div className="toolbar" role="toolbar" aria-label="Editor toolbar">
        <div className="proj-name" title={project.id ? `Project #${project.id}` : 'Not saved yet'}>{dirty && <span className="unsaved-dot" title="Unsaved changes" />}<span>{project.name}</span></div>
        <select value={project.language} onChange={(e) => changeLanguage(e.target.value)} disabled={!!project.id} aria-label="Language" title={project.id ? 'The language of a saved project is fixed' : 'Language'}>
          {Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        {project.id && <Lock size={13} className="dim" />}
        <span className="sep" />
        <button className="btn btn-primary btn-sm" onClick={() => execute('run')} disabled={!!running} title="Run (Ctrl+Enter)">{running === 'run' ? <Loader2 className="spin" size={14} /> : <Play size={14} />}Run</button>
        <button className="btn btn-sm" onClick={() => execute('compile')} disabled={!!running} title="Compile only (Ctrl+Shift+B)">{running === 'compile' ? <Loader2 className="spin" size={14} /> : <Hammer size={14} />}Compile</button>
        <button className="btn btn-sm" onClick={analyze} disabled={busy.pipeline} title="Compiler pipeline (Ctrl+Shift+A)"><Workflow size={14} />Analyse</button>
        <button className="btn btn-sm" onClick={runScan} disabled={busy.scan} title="Security scan (Ctrl+Shift+S)"><ShieldAlert size={14} />Scan</button>
        <button className="btn btn-sm" onClick={previewOpt} disabled={busy.opt} title="Optimiser (Ctrl+Shift+O)"><Zap size={14} />Optimise</button>
        <button className="btn btn-sm" onClick={() => openRight('ai')} title="AI assistant"><Sparkles size={14} />AI</button>
        <span className="sep" />
        <button className="btn btn-sm" onClick={onSave} disabled={busy.save} title="Save (Ctrl+S)">{busy.save ? <Loader2 className="spin" size={14} /> : <Save size={14} />}Save</button>
        <select aria-label="New" value="" onChange={(e) => e.target.value && newScratch(e.target.value)} title="New scratch file from a template"><option value="">New…</option>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>New {v}</option>)}</select>
        <div style={{ position: 'relative' }}>
          <button className="btn btn-sm" onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu}><Download size={14} />Export</button>
          {menu && <div className="card" role="menu" style={{ position: 'absolute', top: 36, left: 0, zIndex: 30, padding: 6, minWidth: 210, display: 'grid', gap: 2 }}>
            <button className="list-item" onClick={exportFile}><FileDown size={15} />Download source file</button>
            <button className="list-item" onClick={exportZip}><FolderDown size={15} />Download project (.zip)</button>
            <button className="list-item" onClick={exportPdf}><FileText size={15} />Analysis report (.pdf)</button></div>}
        </div>
        <span className="sep" />
        <button className="icon-btn" title="Copy file" aria-label="Copy file" onClick={copyCode}><Copy size={16} /></button>
        <button className="icon-btn" title="Clear editor" aria-label="Clear editor" onClick={clearEditor}><Eraser size={16} /></button>
        <button className="icon-btn" title="Smaller font" aria-label="Smaller font" onClick={() => setSettings({ ...settings, fontSize: Math.max(10, settings.fontSize - 1) })}><Minus size={15} /></button>
        <span className="small muted mono">{settings.fontSize}</span>
        <button className="icon-btn" title="Larger font" aria-label="Larger font" onClick={() => setSettings({ ...settings, fontSize: Math.min(32, settings.fontSize + 1) })}><Plus size={15} /></button>
        <button className="icon-btn" title="Toggle word wrap" aria-label="Toggle word wrap" aria-pressed={settings.wordWrap === 'on'} style={settings.wordWrap === 'on' ? { color: 'var(--cyan)' } : null} onClick={() => setSettings({ ...settings, wordWrap: settings.wordWrap === 'on' ? 'off' : 'on' })}><WrapText size={16} /></button>
        <select value={settings.theme} onChange={(e) => setSettings({ ...settings, theme: e.target.value })} aria-label="Editor theme">{THEMES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <button className="icon-btn" title="Keyboard shortcuts" aria-label="Keyboard shortcuts" onClick={() => setModal({ keys: true })}><Keyboard size={16} /></button>
        <button className="icon-btn" title="Toggle tools panel (Ctrl+B)" aria-label="Toggle tools panel" onClick={() => setLayout({ ...layout, showRight: !layout.showRight })}><PanelRight size={16} /></button>
        <button className="icon-btn" title="Toggle terminal (Ctrl+`)" aria-label="Toggle terminal" onClick={() => setLayout({ ...layout, showBottom: !layout.showBottom })}><PanelBottom size={16} /></button>
      </div>

      {mobile && <div className="mobile-seg" role="tablist">{[['editor', 'Editor'], ['tools', 'Tools'], ['terminal', 'Terminal']].map(([id, l]) => <button key={id} role="tab" aria-selected={mView === id} className={mView === id ? 'active' : ''} onClick={() => setMView(id)}>{l}</button>)}</div>}

      <div className={`ws-body ${!showRight ? 'no-right' : ''} ${!showBottom ? 'no-bottom' : ''}`}>
        {showEditor && <div className="pane pane-editor">
          <div className="tabs" role="tablist" aria-label="Open files">
            {files.map((f, i) => (
              <button key={f.name} role="tab" aria-selected={i === cur} className={`tab ${i === cur ? 'active' : ''}`} onClick={() => setCur(i)} onDoubleClick={() => renameFile(i)} title="Double-click to rename">
                <FileText size={14} />{f.name}{(f.saved === null || f.saved === undefined || f.content !== f.saved) && <span className="unsaved-dot" title="Unsaved changes" />}
                {files.length > 1 && <span className="close" role="button" aria-label={`Remove ${f.name}`} onClick={(e) => { e.stopPropagation(); removeFile(i); }}><X size={13} /></span>}
              </button>))}
            <button className="tab" onClick={addFile} aria-label="New file" title="New file"><FilePlus size={15} /></button>
          </div>
          <div className="editor-host">
            <CodeEditor path={`${project.id || 'scratch'}/${file.name}`} language={project.language} value={file.content} onChange={setContent} markers={markers} goto={goto}
              commands={handlers} theme={editorThemeFor(settings.theme, appTheme)} options={{ fontSize: settings.fontSize, wordWrap: settings.wordWrap, minimap: { enabled: settings.minimap } }} />
          </div>
          <div className="status-bar"><span>{file.name}</span><span>{LANGS[project.language]}</span><span>{dirty ? '● unsaved changes' : project.id ? 'saved' : 'not saved'}</span><span className="grow" />
            {sandbox && <span title="Execution isolation used for the last run">sandbox: {sandbox}</span>}{problems.length > 0 && <span style={{ color: 'var(--med)' }}>{problems.length} problem(s)</span>}</div>
        </div>}

        {showRight && <div className="pane pane-right">
          {!mobile && <div className="resizer-v" onPointerDown={drag('right')} role="separator" aria-orientation="vertical" aria-label="Resize tools panel" />}
          <div className="tabs" role="tablist">{[['pipeline', 'Pipeline', Workflow], ['security', 'Security', ShieldAlert], ['optimizer', 'Optimiser', Zap], ['ai', 'AI', Sparkles]].map(([id, label, Icon]) => (
            <button key={id} role="tab" aria-selected={rt === id} className={`tab ${rt === id ? 'active' : ''}`} onClick={() => setLayout({ ...layout, rightTab: id })}><Icon size={14} />{label}{id === 'security' && scan?.total > 0 && <span className="count">{scan.total}</span>}</button>))}</div>
          {rt === 'pipeline' && <PipelinePanel result={pipeline} loading={busy.pipeline} onAnalyze={analyze} onGoto={jump} language={LANGS[project.language]} />}
          {rt === 'security' && <SecurityPanel result={scan} loading={busy.scan} onScan={runScan} onGoto={jump} onExplain={aiExplainFinding} aiReady={aiReady} />}
          {rt === 'optimizer' && <OptimizerPanel result={opt.result} error={opt.error} loading={busy.opt} language={project.language} unsupported={project.language !== 'minic'} onPreview={previewOpt} onApply={applyOpt} onRevert={revertOpt} canRevert={!!revert} />}
          {rt === 'ai' && <AIPanel status={ai.status} busy={busy.ai} answer={ai.answer} error={ai.error} onRun={aiRun} onAsk={(q) => aiCall({ action: 'ask', question: q })} onSettings={() => go('settings')} />}
        </div>}

        {showBottom && <div className="pane pane-bottom">
          {!mobile && <div className="resizer-h" onPointerDown={drag('bottom')} role="separator" aria-orientation="horizontal" aria-label="Resize terminal" />}
          <Terminal lines={lines} problems={problems} stdin={stdin} setStdin={setStdin} tab={layout.bottomTab} setTab={(t) => setLayout({ ...layout, bottomTab: t })} running={!!running}
            onClear={() => { setLines([]); setProblemSets((s) => ({ ...s, exec: [] })); }} onClose={mobile ? null : () => setLayout({ ...layout, showBottom: false })} onGoto={jump} />
        </div>}
      </div>

      {modal?.confirm && <ConfirmModal {...modal.confirm} onClose={() => setModal(null)} />}
      {modal?.prompt && <PromptModal {...modal.prompt} onClose={() => setModal(null)} />}
      {modal?.keys && <Modal title="Keyboard shortcuts" onClose={() => setModal(null)}><div className="table-wrap"><table><tbody>{SHORTCUTS.map(([a, k]) => <tr key={a}><td>{a}</td><td className="mono">{k}</td></tr>)}</tbody></table></div></Modal>}
    </div>
  );
}
