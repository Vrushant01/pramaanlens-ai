import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ArrowLeftRight } from 'lucide-react';

export function ScrollTable({ label, className = '', children }: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  const viewport = useRef<HTMLDivElement>(null);
  const [overflow, setOverflow] = useState(false);

  useEffect(() => {
    const el = viewport.current!;
    const observer = new ResizeObserver(() => setOverflow(el.scrollWidth > el.clientWidth));
    observer.observe(el);
    observer.observe(el.querySelector('table')!);
    return () => observer.disconnect();
  }, []);

  return (
    <div className="min-w-0">
      {overflow && (
        <p className="flex items-center gap-2 px-3 py-2 text-xs text-indigo-800 bg-indigo-50">
          <ArrowLeftRight size={16} aria-hidden="true" />
          Swipe or use arrow keys to see more columns
        </p>
      )}
      <div ref={viewport} role="region" aria-label={label} tabIndex={overflow ? 0 : undefined}
        className={`overflow-x-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo-600 ${className}`}>
        {children}
      </div>
    </div>
  );
}
