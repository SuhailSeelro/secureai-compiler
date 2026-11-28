import { useState } from 'react';
import { Zap, Loader2, Eye, Check, Undo2 } from 'lucide-react';
import DiffView from './DiffView';
import { Empty } from './ui';

export default function OptimizerPanel({ result, error, loading, language, onPreview, onApply, onRevert, canRevert, unsupported }) {
  const [view, setView] = useState('source');
  if (unsupported) return <div className="panel-body"><div className="note warn">The optimiser works on the MiniC language only (the subset the compiler pipeline fully supports). Create a MiniC project from the Dashboard or change the editor language to MiniC to try it.</div></div>;
  return (
    <div className="panel-body">
      <div className="row">
        <button className="btn btn-primary" onClick={onPreview} disabled={loading}>{loading ? <Loader2 className="spin" size={15} /> : <Eye size={15} />}Preview optimised output</button>
        <button className="btn" onClick={onApply} disabled={!result?.source_changed || loading}><Check size={15} />Apply to editor</button>
        {canRevert && <button className="btn btn-ghost" onClick={onRevert}><Undo2 size={15} />Undo apply</button>}
      </div>
      <div className="small muted">Preview never changes your code. Applying asks for confirmation first.</div>
      {error && <div className="err-box">{error}</div>}
      {!result && !error && <Empty icon={Zap} title="No preview yet">Constant folding, propagation, algebraic simplification, dead and unreachable code detection, and common subexpression elimination (on IR).</Empty>}
      {result && <>
        {!result.source_changed && <div className="note">No source-level changes were found: the program is already optimal for the implemented passes.</div>}
        <div className="row">{Object.entries(result.techniques).map(([k, v]) => <span key={k} className="badge blue">{k} × {v}</span>)}</div>
        <div className="table-wrap"><table><thead><tr><th>Metric (structural count)</th><th>Before</th><th>After</th></tr></thead><tbody>
          {Object.entries(result.metrics).map(([k, [a, b]]) => <tr key={k}><td>{k.replace(/_/g, ' ')}</td><td className="mono">{a}</td><td className="mono">{b}</td></tr>)}</tbody></table></div>
        <div className="small dim">{result.note}</div>
        <div className="subtabs"><button className={`subtab ${view === 'source' ? 'active' : ''}`} onClick={() => setView('source')}>Source</button><button className={`subtab ${view === 'ir' ? 'active' : ''}`} onClick={() => setView('ir')}>Three-address code</button></div>
        {view === 'source' ? <DiffView before={result.original_source.trimEnd().split('\n')} after={result.optimized_source.trimEnd().split('\n')} />
          : <DiffView before={result.ir_before} after={result.ir_after} leftTitle="IR before" rightTitle="IR after" />}
        <b>Applied transformations ({view === 'source' ? result.source_changes.length : result.ir_changes.length})</b>
        <div>{(view === 'source' ? result.source_changes : result.ir_changes).slice(0, 120).map((c, i) => (
          <div key={i} className="change"><div className="row"><span className="badge blue">{c.technique}</span>{c.line && <span className="dim mono small">line {c.line}</span>}</div>
            <div><code>{c.before}</code> → <code>{c.after}</code></div><div className="small muted">{c.explanation}</div></div>))}</div>
      </>}
    </div>
  );
}
