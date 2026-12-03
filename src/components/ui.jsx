import { useEffect, useRef, useState } from 'react';
import { X, Loader2, Inbox } from 'lucide-react';

export const LANGS = { python: 'Python', cpp: 'C++', java: 'Java', minic: 'MiniC' };
export const EXT = { python: '.py', cpp: '.cpp', java: '.java', minic: '.mc' };
export const SHORT = { python: 'Py', cpp: 'C++', java: 'Jv', minic: 'Mc' };

export const LangChip = ({ lang }) => <span className={`lang-chip lang-${lang}`}>{SHORT[lang] || '?'}</span>;
export const SevBadge = ({ sev }) => <span className={`badge sev-${sev}`}>{sev}</span>;
export const Spinner = ({ label }) => <div className="center-pad"><Loader2 className="spin" size={18} />{label || 'Loading…'}</div>;
export const Empty = ({ icon: Icon = Inbox, title, children }) => (
  <div className="empty"><Icon size={34} /><b style={{ color: 'var(--text)' }}>{title}</b>{children && <div className="small">{children}</div>}</div>
);
export const ErrorBox = ({ error, retry }) => (
  <div className="err-box">{error?.message || String(error)} {retry && <button className="btn btn-sm" style={{ marginLeft: 8 }} onClick={retry}>Retry</button>}</div>
);

export function StatusBadge({ status }) {
  const map = { success: ['ok', 'success'], compile_error: ['err', 'compile error'], runtime_error: ['err', 'runtime error'], timeout: ['warn', 'timeout'], output_limit: ['warn', 'output limit'] };
  const [cls, label] = map[status] || ['', status];
  return <span className={`badge ${cls}`}>{label}</span>;
}

export function Modal({ title, onClose, children, footer, wide }) {
  useEffect(() => {
    const h = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? 'wide' : ''}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head"><h2>{title}</h2><button className="icon-btn" aria-label="Close" onClick={onClose}><X size={18} /></button></div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function ConfirmModal({ title, message, confirmLabel = 'Confirm', danger, onConfirm, onClose }) {
  return (
    <Modal title={title} onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className={`btn ${danger ? 'btn-danger' : 'btn-primary'}`} autoFocus onClick={() => { onConfirm(); onClose(); }}>{confirmLabel}</button></>}>
      <div className="muted" style={{ whiteSpace: 'pre-wrap' }}>{message}</div>
    </Modal>
  );
}

export function PromptModal({ title, label, initial = '', placeholder, confirmLabel = 'OK', validate, onSubmit, onClose, children }) {
  const [v, setV] = useState(initial);
  const [err, setErr] = useState('');
  const ref = useRef();
  useEffect(() => { ref.current?.focus(); ref.current?.select(); }, []);
  const submit = () => {
    const msg = validate ? validate(v) : (v.trim() ? '' : 'Required');
    if (msg) return setErr(msg);
    onSubmit(v.trim());
    onClose();
  };
  return (
    <Modal title={title} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn btn-primary" onClick={submit}>{confirmLabel}</button></>}>
      <label>{label}<input ref={ref} value={v} placeholder={placeholder} onChange={(e) => { setV(e.target.value); setErr(''); }} onKeyDown={(e) => e.key === 'Enter' && submit()} /></label>
      {err && <div className="small" style={{ color: 'var(--crit)' }}>{err}</div>}
      {children}
    </Modal>
  );
}

export function Busy({ busy, children, ...p }) {
  return <button {...p} disabled={busy || p.disabled}>{busy ? <Loader2 className="spin" size={15} /> : null}{children}</button>;
}
