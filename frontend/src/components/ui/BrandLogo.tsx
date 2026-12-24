import React from 'react';

interface BrandLogoProps {
  className?: string;
}

/** Original geometric shield-and-lens emblem for PramaanLens AI. */
export const BrandLogo: React.FC<BrandLogoProps> = ({ className = 'w-7 h-7' }) => (
  <svg
    viewBox="0 0 32 32"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    <path
      d="M16 3.5L6.5 7.5v7.9c0 6 4 11.4 9.5 13.2 5.5-1.8 9.5-7.2 9.5-13.2V7.5L16 3.5z"
      fill="#4338CA"
      stroke="#E0E7FF"
      strokeWidth="1.5"
      strokeLinejoin="round"
    />
    <path
      d="M16 5.8L8.8 8.9v6.5c0 4.7 3.1 9 7.2 10.6"
      stroke="#A5B4FC"
      strokeWidth="1"
      strokeLinecap="round"
      opacity="0.65"
    />
    <circle cx="14.6" cy="14.4" r="4.5" fill="#15171E" stroke="#FFFFFF" strokeWidth="1.8" />
    <circle cx="13.3" cy="13.1" r="1.15" fill="#A5B4FC" opacity="0.9" />
    <path d="M17.9 17.7L21.6 21.4" stroke="#FFFFFF" strokeWidth="2.1" strokeLinecap="round" />
  </svg>
);
