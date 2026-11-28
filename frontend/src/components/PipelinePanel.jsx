import { useMemo, useState } from 'react';
import { CheckCircle2, XCircle, MinusCircle, ChevronRight, ChevronDown, Search, Loader2, Workflow } from 'lucide-react';
import { Empty } from './ui';

const ICON = { ok: CheckCircle2, error: XCircle, skipped: MinusCircle, unsupported: MinusCircle };

function Tree({ node, depth = 0, label }) {
  const [open, setOpen] = useState(depth < 3);
  const kids = node.children || [];
  const attrs = Object.entries(node.attrs || {}).filter(([k]) => k !== 'type' && k !== 'resolved_sym');
  return (
    <li>
      <div className="node">
        <span className="caret" onClick={() => kids.length && setOpen(!open)}>{kids.length ? (open ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : ''}</span>
        {label && <span className="lbl">{label}:</span>}<span className="k">{node.kind}</span>
        {attrs.map(([k, v]) => <span key={k} className="attr">{k}={JSON.stringify(v)}</span>)}
        {node.attrs?.type && <span className="ty">: {node.attrs.type}</span>}
        <span className="dim">@{node.line}:{node.column}</span>
      </div>
      {open && kids.length > 0 && <ul>{kids.map((c, i) => <Tree key={i} node={c.node} label={c.label} depth={depth + 1} />)}</ul>}
    </li>
  );
}

export default function PipelinePanel({ result, loading, onAnalyze, onGoto, language }) {
  const [tab, setTab] = useState('tokens');
  const [filter, setFilter] = useState('ALL');
  const [q, setQ] = useState('');
  const tokens = useMemo(() => (result?.tokens || []).filter((t) => (filter === 'ALL' || t.type === filter) && (!q || t.value.toLowerCase().includes(q.toLowerCase()))), [result, filter, q]);
  if (!result) return (
    <div className="panel-body">
      <Empty icon={Workflow} title="Compiler pipeline">Lexical analysis, parsing, AST, semantic analysis, symbol table, three-address code and optimisation.</Empty>
      <button className="btn btn-primary" onClick={onAnalyze} disabled={loading}>{loading ? <Loader2 className="spin" size={15} /> : <Workflow size={15} />}Analyse current file</button>
    </div>
  );
  const full = result.full_pipeline;
  const errors = [...result.lex_errors.map((e) => ({ ...e, kind: 'Lexical' })), ...result.syntax_errors.map((e) => ({ ...e, kind: 'Syntax' })), ...result.diagnostics.map((d) => ({ ...d, kind: d.severity }))];
  const tabs = [['tokens', `Tokens (${result.tokens.length})`], ...(full ? [['ast', 'AST'], ['semantic', `Semantic (${errors.length})`], ['symbols', `Symbols (${result.symbols.length})`], ['ir', 'IR']] : [])];
  return (
    <div className="panel-body">
      <div className="row spread"><b>Pipeline for {language}</b><button className="btn btn-sm" onClick={onAnalyze} disabled={loading}>{loading ? <Loader2 className="spin" size={14} /> : null}Re-analyse</button></div>
      <div className="stepper" aria-label="Compiler pipeline stages">
        {result.stages.map((s) => { const I = ICON[s.status] || MinusCircle; return (
          <div key={s.id} className={`step ${s.status}`}><b><I size={14} />{s.name}</b><small>{s.summary}</small></div>); })}
      </div>
      {result.notes.map((n, i) => <div key={i} className="note warn">{n}</div>)}
      <div className="subtabs">{tabs.map(([id, label]) => <button key={id} className={`subtab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>{label}</button>)}</div>

      {tab === 'tokens' && <>
        <div className="row">
          <select value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: 'auto' }} aria-label="Token type filter">
            <option value="ALL">All types</option>{Object.entries(result.token_counts).map(([k, v]) => <option key={k} value={k}>{k} ({v})</option>)}</select>
          <div className="grow" style={{ position: 'relative' }}><Search size={14} style={{ position: 'absolute', left: 10, top: 11, color: 'var(--dim)' }} /><input style={{ paddingLeft: 30 }} placeholder="Search value" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        </div>
        {result.lex_errors.length > 0 && <div className="err-box">{result.lex_errors.length} invalid token(s): {result.lex_errors.map((e) => `${e.line}:${e.column} ${e.message}`).join(' • ')}</div>}
        <div className="table-wrap" style={{ maxHeight: 420 }}><table><thead><tr><th>#</th><th>Type</th><th>Value</th><th>Line</th></tr></thead><tbody>
          {tokens.slice(0, 600).map((t, i) => <tr key={i} className="click" onClick={() => onGoto({ line: t.line, column: t.column })}><td className="dim">{i + 1}</td><td><span className={`tok tok-${t.type}`}>{t.type}</span></td><td className="mono" style={{ overflowWrap: 'anywhere' }}>{t.value.length > 60 ? t.value.slice(0, 60) + '…' : t.value}</td><td className="mono">{t.line}:{t.column}</td></tr>)}
        </tbody></table></div>
        {tokens.length > 600 && <div className="small dim">Showing the first 600 of {tokens.length} tokens.</div>}
      </>}

      {tab === 'ast' && (result.ast ? <div className="tree card" style={{ overflow: 'auto', padding: 12 }}><ul><Tree node={result.ast} /></ul></div>
        : <div className="note warn">No AST: {result.syntax_errors.length ? 'the source has syntax errors.' : 'the source has lexical errors.'}</div>)}

      {tab === 'semantic' && (errors.length === 0 ? <div className="note">No diagnostics. The program passed semantic analysis.</div> :
        <div className="list">{errors.map((e, i) => (
          <button key={i} className="list-item" onClick={() => onGoto({ line: e.line, column: e.column })}>
            <span className={`badge ${e.kind === 'error' || e.kind === 'Lexical' || e.kind === 'Syntax' ? 'err' : e.kind === 'warning' ? 'warn' : 'blue'}`}>{e.kind}</span>
            <span className="grow">{e.message}</span><span className="dim mono">{e.line}:{e.column}</span></button>))}</div>)}

      {tab === 'symbols' && (result.symbols.length === 0 ? <div className="note">The symbol table is empty (no declarations, or earlier stages failed).</div> :
        <div className="table-wrap"><table><thead><tr><th>Name</th><th>Type</th><th>Scope</th><th>Line</th><th>Initial value</th></tr></thead><tbody>
          {result.symbols.map((s) => <tr key={s.id}><td className="mono">{s.name}</td><td><span className="badge blue">{s.type}</span></td><td className="mono small">{s.scope}</td><td className="mono">{s.line}</td>
            <td className="mono">{s.initial_value ?? <span className="dim">{s.init_expr ? `= ${s.init_expr}` : 'uninitialised'}</span>}</td></tr>)}</tbody></table></div>)}

      {tab === 'ir' && (result.ir ? <div className="irbox">{result.ir.lines.map((l, i) => <div key={i} className={`irline ${l.endsWith(':') ? 'label' : ''}`}><i>{i + 1}</i><span style={{ paddingLeft: l.endsWith(':') ? 0 : 12 }}>{l}</span></div>)}</div>
        : <div className="note warn">IR was not generated because an earlier stage reported errors.</div>)}
    </div>
  );
}
