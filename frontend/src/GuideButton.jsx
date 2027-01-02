import React from 'react';
import { ArrowRight } from 'lucide-react';

export function openGuide() {
  const guide = document.getElementById('recording-guide');
  guide.showModal();
  guide.scrollTop = 0;
}

export default function GuideButton({ children = 'Open recording guide' }) {
  return <button type="button" className="text-link guide-link" aria-haspopup="dialog" onClick={openGuide}>
    {children} <ArrowRight size={16} aria-hidden="true" />
  </button>;
}
