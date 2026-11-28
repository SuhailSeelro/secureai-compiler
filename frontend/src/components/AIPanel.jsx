import { useState } from 'react';
import { Sparkles, Loader2, Send, Settings as Cog } from 'lucide-react';

const ACTIONS = [['explain_code', 'Explain code'], ['explain_error', 'Explain error'], ['suggest_fix', 'Suggest fix'], ['explain_security', 'Explain findings'], ['suggest_optimization', 'Suggest optimisation'], ['generate_docs', 'Generate docs']];

function Answer({ text }) {
  const parts = text.split(/```(\w*)\n?([\s\S]*?)```/g);
  return <div className="ai-answer">{parts.map((p, i) => (i % 3 === 0 ? <span key={i}>{p}</span> : i % 3 === 2 ? <pre key={i}><code>{p}</code></pre> : null))}</div>;
}

export default function AIPanel({ status, busy, answer, error, onRun, onAsk, onSettings }) {
  const [q, setQ] = useState('');
  return (
    <div className="panel-body">
      {status && !status.reachable && <div className="note warn">Ollama is not reachable at <code>{status.endpoint}</code>. The AI assistant is optional: everything else keeps working. <button className="btn btn-sm" style={{ marginTop: 8 }} onClick={onSettings}><Cog size={13} />AI settings</button></div>}
      {status?.reachable && !status.configured_model && <div className="note warn">Ollama is running, but no model is selected. <button className="btn btn-sm" onClick={onSettings}>Choose a model</button></div>}
      {status?.reachable && status.configured_model && <div className="small muted">Model: <span className="mono">{status.configured_model}</span>. Responses can be wrong: verify before relying on them.</div>}
      <div className="ai-actions">{ACTIONS.map(([id, label]) => <button key={id} className="btn btn-sm" disabled={busy} onClick={() => onRun(id)}><Sparkles size={13} />{label}</button>)}</div>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (q.trim()) onAsk(q.trim()); }}>
        <input className="grow" placeholder="Ask a programming or compiler question…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Ask the assistant" />
        <button className="btn btn-primary" disabled={busy || !q.trim()} type="submit"><Send size={15} />Ask</button>
      </form>
      {busy && <div className="center-pad"><Loader2 className="spin" size={18} />Waiting for the local model…</div>}
      {error && <div className="err-box">{error}</div>}
      {answer && !busy && <Answer text={answer} />}
    </div>
  );
}
