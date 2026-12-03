import { useMemo, useState } from 'react';
import { ShieldCheck, ShieldAlert, Loader2, Sparkles } from 'lucide-react';
import { Empty, SevBadge } from './ui';

const ORDER = ['critical', 'high', 'medium', 'low', 'info'];
const EVIDENCE = {
  ast: ['AST match', 'Structural match found in the parsed syntax tree'],
  'ast+taint': ['AST + taint', 'AST match whose argument is derived from an input source (input, sys.argv, request.*)'],
  heuristic: ['Heuristic', 'Text pattern match: may be a false positive'],
};

export default function SecurityPanel({ result, loading, onScan, onGoto, onExplain, aiReady }) {
  const [sev, setSev] = useState(null);
  const list = useMemo(() => (result?.findings || []).filter((f) => !sev || f.severity === sev), [result, sev]);
  if (!result) return (
    <div className="panel-body">
      <Empty icon={ShieldCheck} title="Security analysis">Detects risky patterns such as SQL injection, hardcoded credentials, unsafe C/C++ functions, command execution, XSS and weak crypto.</Empty>
      <button className="btn btn-primary" onClick={onScan} disabled={loading}>{loading ? <Loader2 className="spin" size={15} /> : <ShieldAlert size={15} />}Scan current file</button>
    </div>
  );
  return (
    <div className="panel-body">
      <div className="row spread"><b>{result.total} finding{result.total === 1 ? '' : 's'}</b><button className="btn btn-sm" onClick={onScan} disabled={loading}>{loading && <Loader2 className="spin" size={14} />}Re-scan</button></div>
      <div className="sev-chips">
        {ORDER.map((s) => <button key={s} className={`badge chip-btn sev-${s} ${sev === s ? 'on' : ''}`} onClick={() => setSev(sev === s ? null : s)} aria-pressed={sev === s}>{s} {result.counts[s]}</button>)}
      </div>
      <div className="note warn small">{result.disclaimer}</div>
      {result.total === 0 && <div className="note">No findings from the implemented rules. This does not prove the code is secure.</div>}
      {list.map((f) => (
        <div key={f.id} className={`finding ${f.severity}`}>
          <div className="row spread"><div className="row"><SevBadge sev={f.severity} /><b>{f.name}</b></div>
            <button className="btn btn-sm btn-ghost mono" onClick={() => onGoto({ line: f.line, column: f.column })} title="Go to line">line {f.line}</button></div>
          <div className="row small">
            <span className={`badge ${f.evidence === 'heuristic' ? 'warn' : 'ok'}`} title={EVIDENCE[f.evidence][1]}>{EVIDENCE[f.evidence][0]}</span>
            <span className="badge">confidence: {f.confidence}</span>{f.cwe && <span className="badge">{f.cwe}</span>}
          </div>
          <pre>{f.snippet}</pre>
          <div className="why">{f.explanation}</div>
          <div className="fix"><b>Fix: </b>{f.fix}</div>
          <div><button className="btn btn-sm" onClick={() => onExplain(f)} disabled={!aiReady} title={aiReady ? '' : 'Configure Ollama in Settings to enable'}><Sparkles size={13} />Explain with AI</button></div>
        </div>
      ))}
    </div>
  );
}
