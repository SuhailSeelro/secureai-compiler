import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react';
import { CheckCircle2, AlertTriangle, XCircle, Info, X } from 'lucide-react';

const Ctx = createContext(null);
const ICON = { success: CheckCircle2, error: XCircle, warning: AlertTriangle, info: Info };

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const id = useRef(0);
  const dismiss = useCallback((i) => setItems((x) => x.filter((t) => t.id !== i)), []);
  const notify = useCallback((type, message) => {
    const n = ++id.current;
    setItems((x) => [...x.slice(-3), { id: n, type, message }]);
    setTimeout(() => dismiss(n), type === 'error' ? 8000 : 4000);
  }, [dismiss]);
  const api = useMemo(() => ({
    success: (m) => notify('success', m), error: (m) => notify('error', m),
    warning: (m) => notify('warning', m), info: (m) => notify('info', m),
  }), [notify]);
  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => {
          const Icon = ICON[t.type];
          return (
            <div key={t.id} className={`toast toast-${t.type}`}>
              <Icon size={18} /><span>{t.message}</span>
              <button className="icon-btn" aria-label="Dismiss" onClick={() => dismiss(t.id)}><X size={14} /></button>
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}

export const useToasts = () => useContext(Ctx);
