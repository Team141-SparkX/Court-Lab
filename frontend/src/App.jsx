import React, { useCallback, useEffect, useState } from 'react';
import { flushSync } from 'react-dom';
import {
  ArrowRight, CalendarDays, ChevronRight, CircleHelp, Lightbulb, Film, History as HistoryIcon, Plus, Frame, Camera,
  LayoutGrid, Moon, Sun, Video,
} from 'lucide-react';
import { readSessions, rememberSession } from './sessions.js';
import SessionReview from './SessionReview.jsx';
import UploadAnalysis from './UploadAnalysis.jsx';
import PageTitle from './PageTitle.jsx';
import './styles.css';

const navigation = [
  { path: '/', label: 'Overview', icon: LayoutGrid },
  { path: '/sessions', label: 'Session history', icon: HistoryIcon },
  { path: '/guide', label: 'Recording guide', icon: CircleHelp },
];

const recordingTips = [
  [Frame, 'Keep your full body in frame', 'Leave space around your feet, head and racket throughout the swing.'],
  [Camera, 'Set up a steady side view', 'Use a tripod or stable surface and avoid moving the camera during the stroke.'],
  [Video, 'Record one clear forehand', 'Use even lighting and leave a moment before and after the swing.'],
];

function Brand() {
  return <a className="brand" href="#/" aria-label="CourtLab overview">
    <span className="tennis-ball" aria-hidden="true" />CourtLab
  </a>;
}

function moveSpotlight(event) {
  const button = event.target.closest('.button, button, .hand-options label');
  if (!button || button.disabled) return;
  const bounds = button.getBoundingClientRect();
  button.style.setProperty('--spot-x', (event.clientX - bounds.left) + 'px');
  button.style.setProperty('--spot-y', (event.clientY - bounds.top) + 'px');
}

function ThemeButton() {
  const root = document.documentElement;
  const [theme, setTheme] = useState(root.dataset.theme);
  const next = theme === 'dark' ? 'light' : 'dark';
  const label = 'Switch to ' + next + ' mode';
  const Icon = next === 'light' ? Sun : Moon;

  function applyTheme() {
    root.dataset.theme = next;
    document.querySelector('meta[name="theme-color"]').content = next === 'dark' ? '#0d1612' : '#f6f8f5';
    setTheme(next);
    try {
      localStorage.setItem('courtlab-theme', next);
    } catch {
      // Switching still works for this visit.
    }
  }

  function toggleTheme(event) {
    if (!document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      applyTheme();
      return;
    }
    const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
    root.style.setProperty('--theme-origin', `${left + width / 2}px ${top + height / 2}px`);
    document.startViewTransition(() => flushSync(applyTheme));
  }

  return <button className="theme-toggle" type="button" onClick={toggleTheme} aria-label={label} title={label}>
    <Icon size={20} aria-hidden="true" />
  </button>;
}

function Shell({ path, children }) {
  return <div className="shell" onPointerMove={moveSpotlight}>
    <a className="skip-link" href="#main-content" onClick={(event) => {
      event.preventDefault();
      document.getElementById('main-content').focus();
    }}>Skip to content</a>
    <header className="topbar">
      <Brand />
      <nav aria-label="Main navigation">
        {navigation.map(({ path: target, label, icon: Icon }) => {
          const active = path === target || (target === '/sessions' && path.startsWith('/sessions/'));
          return <a href={'#' + target} key={target} aria-current={active ? 'page' : undefined}>
            <Icon size={19} aria-hidden="true" /><span>{label}</span>
          </a>;
        })}
      </nav>
      <div className="top-actions">
        <a className="button button-dark top-action" href="#/analyze" aria-label="New analysis" aria-current={path === '/analyze' ? 'page' : undefined}>
          <Plus size={18} aria-hidden="true" /><span>New analysis</span>
        </a>
        <ThemeButton />
      </div>
    </header>
    <main className="content" id="main-content" tabIndex={-1}>{children}</main>
  </div>;
}

function EmptySessions() {
  return <div className="empty-session">
    <span className="empty-icon"><Film size={24} aria-hidden="true" /></span>
    <h3>No sessions yet</h3>
    <p>Your completed forehand reviews will appear here.</p>
    <a className="button button-light" href="#/analyze"><Plus size={16} aria-hidden="true" /> New analysis</a>
  </div>;
}

function SessionList({ sessions }) {
  if (!sessions.length) return <EmptySessions />;

  return <ul className="session-list">
    {sessions.map((session) => <li key={session.id}>
      <a href={'#/sessions/' + session.id}>
        <span className="empty-icon"><Film size={20} aria-hidden="true" /></span>
        <span className="session-name"><strong>{session.name}</strong><small>{new Date(session.date).toLocaleDateString(undefined, { dateStyle: 'medium' })} · {session.hand} hand</small></span>
        <ChevronRight size={18} aria-hidden="true" />
      </a>
    </li>)}
  </ul>;
}

function RecordingTips({ detailed = false }) {
  return <section className="card tips-card" aria-labelledby="tips-title">
    <span className="tips-icon"><Lightbulb size={22} aria-hidden="true" /></span>
    <h2 id="tips-title">{detailed ? 'Before you record' : 'Recording tips'}</h2>
    <ul>{recordingTips.map(([Icon, title, description]) => <li key={title}>
      <Icon size={18} aria-hidden="true" /><div><strong>{title}</strong>{detailed && <p>{description}</p>}</div>
    </li>)}</ul>
    {!detailed && <a href="#/guide" className="text-link">Open recording guide <ArrowRight size={16} aria-hidden="true" /></a>}
  </section>;
}

function Overview({ sessions }) {
  return <>
    <div className="page-title overview-title">
      <h1>Performance overview</h1>
      <p><CalendarDays size={17} aria-hidden="true" />{new Date().toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric', year: 'numeric' })}</p>
    </div>
    <section className="hero" aria-labelledby="hero-title">
      <div className="hero-photo" aria-hidden="true">
        <svg className="pose" viewBox="0 0 600 400">
          <path d="M374 183 L410 149 L439 117 L497 69 L535 88 L558 100 M439 117 L451 185 L497 69 M451 185 L509 176 L497 69 M451 185 L414 250 L353 345 M509 176 L527 210 L536 248" />
          {[[374,183], [410,149], [439,117], [497,69], [535,88], [558,100], [451,185], [509,176], [414,250], [353,345], [527,210], [536,248]].map(([x, y]) =>
            <circle key={x} cx={x} cy={y} r="3.3" />)}
        </svg>
      </div>
      <div className="hero-copy">
        <h2 id="hero-title">Make every<br /><em>swing count.</em></h2>
        <p>See your stroke in phases and get drills tailored to your forehand.</p>
        <a className="button button-lime" href="#/analyze">Analyze my forehand <ArrowRight size={18} aria-hidden="true" /></a>
      </div>
    </section>
    <div className="dashboard-grid overview-grid">
      <section className="card" aria-labelledby="recent-title">
        <div className="card-heading"><h2 id="recent-title"><HistoryIcon size={21} aria-hidden="true" />Recent sessions</h2><a className="text-link" href="#/sessions">View all <ArrowRight size={16} aria-hidden="true" /></a></div>
        <SessionList sessions={sessions.slice(0, 4)} />
      </section>
      <RecordingTips />
    </div>
  </>;
}

function History({ sessions }) {
  return <>
    <PageTitle title="Session history" description="Reopen your forehand reviews saved on this browser." />
    <section className="card"><div className="card-heading"><h2>Forehand sessions</h2></div><SessionList sessions={sessions} /></section>
  </>;
}

function Guide() {
  return <>
    <PageTitle title="Recording guide" description="Set up your camera so CourtLab can follow the full stroke." />
    <div className="dashboard-grid">
      <RecordingTips detailed />
      <section className="card tips-card file-guide">
        <span className="tips-icon"><Film size={22} aria-hidden="true" /></span>
        <h2>Video requirements</h2>
        <ul><li>MP4 format</li><li>Up to 50 MB and 30 seconds</li><li>One forehand per clip</li></ul>
        <a className="button button-dark" href="#/analyze">Upload a recording <ArrowRight size={17} aria-hidden="true" /></a>
      </section>
    </div>
  </>;
}

function currentPath() {
  return window.location.hash.slice(1) || '/';
}

export default function App() {
  const [path, setPath] = useState(currentPath);
  const [sessions, setSessions] = useState(readSessions);
  const [latestReview, setLatestReview] = useState(null);
  const [storageError, setStorageError] = useState(false);

  useEffect(() => {
    function handleNavigation() {
      setPath(currentPath());
      window.scrollTo(0, 0);
      document.getElementById('main-content').focus();
    }
    window.addEventListener('hashchange', handleNavigation);
    return () => window.removeEventListener('hashchange', handleNavigation);
  }, []);

  const completeAnalysis = useCallback((session, result) => {
    setStorageError(!rememberSession(session));
    setSessions((previous) => [session, ...previous.filter((item) => item.id !== session.id)]);
    setLatestReview(result);
    if (currentPath() === '/analyze') window.location.hash = '/sessions/' + session.id;
  }, []);

  let content = <Overview sessions={sessions} />;
  if (path === '/sessions') {
    content = <History sessions={sessions} />;
  } else if (path === '/guide') {
    content = <Guide />;
  } else if (path === '/analyze') {
    content = null;
  } else if (/^\/sessions\/[\da-f-]{36}$/i.test(path)) {
    const id = path.split('/')[2];
    content = <SessionReview key={id} id={id}
      session={sessions.find((session) => session.id === id)}
      initialResult={latestReview?.video_id === id ? latestReview : null} />;
  }

  return <Shell path={path}>
    {storageError && <p role="status" className="form-error">This browser could not save session history. Your review is available until you leave or reload the page.</p>}
    {content}
    <div hidden={path !== '/analyze'}><UploadAnalysis onComplete={completeAnalysis} /></div>
  </Shell>;
}
