import React from 'react';

interface RogersEmblemProps {
  size?: number;
  className?: string;
  animated?: boolean;
}

/**
 * Original ROGERS tactical shield-star emblem.
 * Uses Command Blue, Mission Red, and Shield White concentric geometry.
 */
export const RogersEmblem: React.FC<RogersEmblemProps> = ({
  size = 36,
  className = '',
  animated = false,
}) => {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`${animated ? 'animate-tactical-pulse' : ''} ${className}`}
      aria-hidden="true"
    >
      {/* Outer Command Blue Ring */}
      <circle cx="32" cy="32" r="30" fill="#0B1426" stroke="#2563EB" strokeWidth="2.5" />
      {/* Mission Red Tactical Ring */}
      <circle cx="32" cy="32" r="23" stroke="#DC2626" strokeWidth="3" />
      {/* Shield White Inner Ring */}
      <circle cx="32" cy="32" r="16" stroke="#F8FAFC" strokeWidth="2" strokeOpacity="0.9" />
      {/* Core Blue Field */}
      <circle cx="32" cy="32" r="13.5" fill="#1D4ED8" />
      {/* Cardinal Tactical Ticks */}
      <line x1="32" y1="2" x2="32" y2="7" stroke="#F8FAFC" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="32" y1="57" x2="32" y2="62" stroke="#F8FAFC" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="2" y1="32" x2="7" y2="32" stroke="#F8FAFC" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="57" y1="32" x2="62" y2="32" stroke="#F8FAFC" strokeWidth="1.5" strokeLinecap="round" />
      {/* Center Geometric 5-Point Star */}
      <polygon
        points="32,20 35.1,27.8 43.4,28.4 37,33.8 39,41.9 32,37.4 25,41.9 27,33.8 20.6,28.4 28.9,27.8"
        fill="#F8FAFC"
      />
    </svg>
  );
};
