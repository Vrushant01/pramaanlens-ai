import React from 'react';

interface PanelProps {
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  noPadding?: boolean;
}

export const Panel: React.FC<PanelProps> = ({
  title,
  subtitle,
  action,
  children,
  className = '',
  noPadding = false,
}) => (
  <section
    className={`surface overflow-hidden ${className}`}
  >
    {(title || action) && (
      <div className="px-5 py-4 bg-white border-b border-[#E6E5EF] flex flex-wrap items-center justify-between gap-2.5">
        <div className="min-w-0">
          {title && (
            <h2 className="text-base font-semibold tracking-[-0.01em] text-[#1C2030] leading-tight">
              {title}
            </h2>
          )}
          {subtitle && <p className="text-[13px] text-[#60677C] mt-1 leading-snug">{subtitle}</p>}
        </div>
        {action && <div className="max-w-full">{action}</div>}
      </div>
    )}
    <div className={noPadding ? '' : 'p-4 sm:p-5'}>{children}</div>
  </section>
);
