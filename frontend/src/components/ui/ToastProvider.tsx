import React, { createContext, useCallback, useContext, useState } from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

export type ToastTone = 'success' | 'info' | 'warning' | 'error';

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

interface ToastContextValue {
  pushToast: (message: string, tone?: ToastTone) => void;
}

const ToastContext = createContext<ToastContextValue>({
  pushToast: () => undefined,
});

export function useToast(): ToastContextValue {
  return useContext(ToastContext);
}

const STYLE_MAP: Record<ToastTone, string> = {
  success: 'bg-white border-[#A7F3D0] text-[#047857]',
  info: 'bg-white border-[#C7D2FE] text-[#3730A3]',
  warning: 'bg-white border-[#FDE68A] text-[#B45309]',
  error: 'bg-white border-[#FECACA] text-[#B91C1C]',
};

const ICON_MAP: Record<ToastTone, React.ComponentType<{ className?: string }>> = {
  success: CheckCircle2,
  info: Info,
  warning: AlertCircle,
  error: AlertCircle,
};

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((message: string, tone: ToastTone = 'info') => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev.slice(-2), { id, message, tone }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 2600);
  }, []);

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        aria-label="Workstation notifications"
        className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm w-[calc(100vw-2rem)] pointer-events-none"
      >
        {toasts.map((item) => {
          const Icon = ICON_MAP[item.tone];
          return (
            <div
              key={item.id}
              role="status"
              className={`pointer-events-auto animate-pl-fade-up rounded-xl border shadow-lg px-4 py-3 text-xs flex items-start justify-between gap-2.5 ${STYLE_MAP[item.tone]}`}
            >
              <div className="flex items-start gap-2 min-w-0">
                <Icon className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span className="font-medium leading-snug text-[#1C2030]">{item.message}</span>
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="p-0.5 rounded-lg text-[#60677C] hover:text-[#1C2030] cursor-pointer shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
};
