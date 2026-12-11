import { createContext, useCallback, useMemo, useRef, useState } from 'react';
import Icon from '../components/Icon';

export const ToastContext = createContext(null);

const ICONS = { success: 'check', error: 'alert', info: 'info', warning: 'alert' };

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const counter = useRef(0);

  const dismiss = useCallback((id) => {
    setToasts((list) => list.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 220);
  }, []);

  const notify = useCallback(
    (type, message, duration = 3800) => {
      counter.current += 1;
      const id = counter.current;
      setToasts((list) => [...list.slice(-3), { id, type, message }]);
      setTimeout(() => dismiss(id), duration);
    },
    [dismiss],
  );

  const toast = useMemo(
    () => ({
      success: (m) => notify('success', m),
      error: (m) => notify('error', m, 5500),
      info: (m) => notify('info', m),
      warning: (m) => notify('warning', m),
    }),
    [notify],
  );

  return (
    <ToastContext.Provider value={toast}>
      {children}
      <div className="toast-stack" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.type} ${t.leaving ? 'toast-leave' : ''}`}>
            <span className="toast-icon">
              <Icon name={ICONS[t.type]} size={16} />
            </span>
            <span className="toast-message">{t.message}</span>
            <button className="toast-close" onClick={() => dismiss(t.id)} aria-label="Dismiss">
              <Icon name="x" size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
