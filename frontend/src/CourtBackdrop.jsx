import React from 'react';

export default function CourtBackdrop() {
  return <svg className="court-backdrop" viewBox="0 0 1600 900" preserveAspectRatio="none" aria-hidden="true">
    <defs>
      <linearGradient id="contour-ink" x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="currentColor" stopOpacity="0" />
        <stop offset=".45" stopColor="currentColor" stopOpacity=".32" />
        <stop offset="1" stopColor="currentColor" stopOpacity=".04" />
      </linearGradient>
      <pattern id="court-dots" width="18" height="18" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r="1" fill="currentColor" opacity=".18" />
      </pattern>
      <g id="bounce">
        <circle r="34" fill="currentColor" opacity=".045" />
        <circle r="21" stroke="currentColor" strokeDasharray="3 5" opacity=".5" />
        <circle r="10" stroke="currentColor" opacity=".35" />
        <circle r="4" fill="currentColor" />
      </g>
    </defs>
    <rect width="1600" height="900" fill="url(#court-dots)" />
    <g fill="none">
      <g stroke="url(#contour-ink)" strokeWidth=".85">
        {Array.from({ length: 26 }, (_, i) =>
          <path key={i} d={`M -80 ${90 + i * 14} C 240 ${300 + i * 6}, -80 ${640 + i * 8}, 500 ${850 + i * 12}
            M 1680 ${-180 + i * 12} C 1040 ${260 + i * 6}, 1780 ${480 + i * 9}, 1160 ${900 + i * 14}`} />
        )}
      </g>
      <g stroke="currentColor" strokeWidth="2" opacity=".19">
        <path d="M-140 932 450 240H1150L1740 932Z M100 932 540 240 M1500 932 1060 240" />
        <path d="M-20 790H1620 M155 500H1445 M800 500V790" />
      </g>
      <g opacity=".68">
        <path d="M-100 410 Q 25 468 118 776 Q 780 -550 1482 605 Q 1590 318 1720 357"
          stroke="currentColor" strokeWidth="1.6" strokeDasharray="6 8" />
        <use href="#bounce" x="118" y="776" />
        <use href="#bounce" x="1482" y="605" />
      </g>
    </g>
  </svg>;
}
