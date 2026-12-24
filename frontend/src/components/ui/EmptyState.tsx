import React from 'react';
import type { LucideIcon } from 'lucide-react';

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: React.ReactNode;
}

export const EmptyState: React.FC<EmptyStateProps> = ({ icon: Icon, title, description, action }) => (
  <div className="py-10 px-6 text-center flex flex-col items-center justify-center gap-2.5">
    <div className="w-10 h-10 rounded-xl bg-[#F8F8FC] border border-[#E6E5EF] flex items-center justify-center text-[#60677C]">
      <Icon className="w-4.5 h-4.5" aria-hidden="true" />
    </div>
    <h3 className="text-xs font-semibold text-[#1C2030] mt-0.5">{title}</h3>
    <p className="text-[12px] text-[#60677C] max-w-md leading-relaxed">{description}</p>
    {action && <div className="mt-2">{action}</div>}
  </div>
);
