import { useEffect, useRef } from 'react';
import { Trash2, Copy, ChevronDown, TerminalSquare, AlertCircle } from 'lucide-react';

export default function Terminal({ lines, problems, stdin, setStdin, tab, setTab, onClear, onClose, onGoto, running }) {
  const endRef = useRef();
  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }); }, [lines, tab]);
  const copy = () => navigator.clipboard?.writeText(lines.map((l) => l.text).join('\n'));
  return (
    <>
      <div className="tabs" role="tablist" aria-label="Output panels">
        <button role="tab" aria-selected={tab === 'terminal'} className={`tab ${tab === 'terminal' ? 'active' : ''}`} onClick={() => setTab('terminal')}><TerminalSquare size={14} />Terminal{running && <span className="badge blue">running</span>}</button>
        <button role="tab" aria-selected={tab === 'problems'} className={`tab ${tab === 'problems' ? 'active' : ''}`} onClick={() => setTab('problems')}><AlertCircle size={14} />Problems{problems.length > 0 && <span className="count">{problems.length}</span>}</button>
        <button role="tab" aria-selected={tab === 'input'} className={`tab ${tab === 'input' ? 'active' : ''}`} onClick={() => setTab('input')}>Input (stdin){stdin ? <span className="count">●</span> : null}</button>
        <span className="grow" />
        <button className="icon-btn" title="Copy output" aria-label="Copy output" onClick={copy}><Copy size={15} /></button>
        <button className="icon-btn" title="Clear terminal" aria-label="Clear terminal" onClick={onClear}><Trash2 size={15} /></button>
        {onClose && <button className="icon-btn" title="Hide terminal" aria-label="Hide terminal" onClick={onClose}><ChevronDown size={16} /></button>}
      </div>
      {tab === 'terminal' && (
        <div className="term" tabIndex={0}>
          {lines.length === 0 && <span className="l-info">Run your program with Ctrl+Enter. Output, errors and timing appear here.</span>}
          {lines.map((l, i) => <div key={i} className={`l-${l.kind || 'out'}`}>{l.text}</div>)}
          <div ref={endRef} />
        </div>
      )}
      {tab === 'problems' && (
        <div className="term" style={{ padding: 0 }}>
          {problems.length === 0 && <div className="empty" style={{ padding: 20 }}>No problems reported. Compile, analyse or scan to populate this list.</div>}
          {problems.map((p, i) => (
            <div key={i} className="problem" onClick={() => onGoto({ line: p.line, column: p.column, file: p.file })}>
              <span className={`badge ${p.severity === 'error' ? 'err' : p.severity === 'warning' ? 'warn' : 'blue'}`}>{p.severity}</span>
              <span className="grow">{p.message}</span><span className="dim mono">{p.source} {p.file ? p.file + ':' : ''}{p.line}:{p.column}</span>
            </div>
          ))}
        </div>
      )}
      {tab === 'input' && (
        <div style={{ padding: 12, flex: 1, minHeight: 0, display: 'grid' }}>
          <textarea value={stdin} onChange={(e) => setStdin(e.target.value)} placeholder="Text typed here is sent to the program's standard input on the next run (one line per input call)." style={{ height: '100%' }} aria-label="Standard input" />
        </div>
      )}
    </>
  );
}
