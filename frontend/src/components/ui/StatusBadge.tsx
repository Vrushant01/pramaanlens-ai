import React from 'react';
import { formatStatusLabel } from '../../design/formatters';
import { TONE_CLASSES, toneForStatus, type SemanticTone } from '../../design/tokens';

interface StatusBadgeProps {
  /** Underlying API status or display label. Automatically formatted unless `raw` is true. */
  label: string;
  tone?: SemanticTone;
  raw?: boolean;
  className?: string;
}

const DOT_COLORS: Record<SemanticTone, string> = {
  success: 'bg-[#059669]',
  warning: 'bg-[#D97706]',
  danger: 'bg-[#DC2626]',
  teal: 'bg-[#4338CA]',
  neutral: 'bg-[#60677C]',
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  label,
  tone,
  raw = false,
  className = '',
}) => {
  const resolved = tone ?? toneForStatus(label);
  const displayLabel = raw ? label : formatStatusLabel(label);
  return (
    <span
      title={label}
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[12px] font-medium leading-4 whitespace-nowrap ${TONE_CLASSES[resolved]} ${className}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${DOT_COLORS[resolved]}`} aria-hidden="true" />
      <span>{displayLabel}</span>
    </span>
  );
};
