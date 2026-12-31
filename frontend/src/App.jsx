import React, { useCallback, useEffect, useState } from 'react';
import {
  ArrowRight, CalendarDays, ChevronRight, CircleHelp, ClipboardList, Film,
  LayoutGrid, ScanLine, Upload, Video,
} from 'lucide-react';
import { readSessions, rememberSession } from './sessions.js';
import SessionReview from './SessionReview.jsx';
import UploadAnalysis from './UploadAnalysis.jsx';
import PageTitle from './PageTitle.jsx';
import courtLabLogo from './assets/courtlab-logo.webp';
import './styles.css';

const navigation = [
  { path: '/', label: 'Overview', icon: LayoutGrid },
  { path: '/analyze', label: 'New analysis', icon: ScanLine },
  { path: '/sessions', label: 'Session history', icon: CalendarDays },
  { path: '/guide', label: 'Recording guide', icon: CircleHelp },
];

const recordingTips = [
  ['Keep your full body in frame', 'Leave space around your feet, head and racket throughout the swing.'],
  ['Set up a steady side view', 'Use a tripod or stable surface and avoid moving the camera during the stroke.'],
  ['Record one clear forehand', 'Use even lighting and leave a moment before and after the swing.'],
];

function Brand() {
  return <a className="brand" href="#/" aria-label="CourtLab overview">
    <img src={courtLabLogo} alt="" width="96" height="96" />
  </a>;
}

function Shell({ path, page, children }) {
  return <div className="shell">
    <a className="skip-link" href="#main-content" onClick={(event) => {
      event.preventDefault();
      document.getElementById('main-content').focus();
    }}>Skip to content</a>
    <aside className="sidebar">
      <Brand />
      <nav aria-label="Main navigation">
        {navigation.map(({ path: target, label, icon: Icon }) => {
          const active = path === target || (target === '/sessions' && path.startsWith('/sessions/'));
          return <a href={'#' + target} key={target} aria-current={active ? 'page' : undefined}>
            <Icon size={19} aria-hidden="true" /><span>{label}</span>
          </a>;
        })}
      </nav>
      <div className="sidebar-footer"><span className="footer-mark"><Video size={17} aria-hidden="true" /></span><span>Tennis performance<br /><small>Forehand workspace</small></span></div>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <p>CourtLab <ChevronRight size={14} aria-hidden="true" /> <strong>{page}</strong></p>
        <a className="button button-dark top-action" href="#/analyze"><Upload size={16} aria-hidden="true" /> New analysis</a>
      </header>
      <main className="content" id="main-content" tabIndex={-1}>{children}</main>
    </div>
  </div>;
}

function EmptySessions() {
  return <div className="empty-session">
    <span className="empty-icon"><Film size={24} aria-hidden="true" /></span>
    <h3>No sessions yet</h3>
    <p>Upload a forehand video to start building your session history.</p>
    <a className="text-link" href="#/analyze">Start an analysis <ArrowRight size={16} aria-hidden="true" /></a>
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
    <span className="tips-icon"><ClipboardList size={22} aria-hidden="true" /></span>
    <h2 id="tips-title">{detailed ? 'Before you record' : 'Recording tips'}</h2>
    <p>A clear clip gives you better feedback.</p>
    <ul>{recordingTips.map(([title, description]) => <li key={title}>
      <span className="tip-dot" /><div><strong>{title}</strong>{detailed && <p>{description}</p>}</div>
    </li>)}</ul>
    {!detailed && <a href="#/guide" className="text-link">Open recording guide <ArrowRight size={16} aria-hidden="true" /></a>}
  </section>;
}

function Overview({ sessions }) {
  return <>
    <PageTitle title="Performance overview" description="Review your forehand and find a focus for your next practice." />
    <section className="hero" aria-labelledby="hero-title">
      <div className="hero-copy">
        <h2 id="hero-title">Make every<br />swing count.</h2>
        <p>Upload one forehand to see your stroke phases and get drills for your next practice.</p>
        <a className="button button-lime" href="#/analyze">Analyze my forehand <ArrowRight size={18} aria-hidden="true" /></a>
      </div>
    </section>
    <div className="dashboard-grid">
      <section className="card" aria-labelledby="recent-title">
        <div className="card-heading"><h2 id="recent-title">Recent sessions</h2><a className="text-link" href="#/sessions">View history <ArrowRight size={16} aria-hidden="true" /></a></div>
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

  let page = 'Overview';
  let content = <Overview sessions={sessions} />;
  if (path === '/sessions') {
    page = 'Session history';
    content = <History sessions={sessions} />;
  } else if (path === '/guide') {
    page = 'Recording guide';
    content = <Guide />;
  } else if (path === '/analyze') {
    page = 'New analysis';
    content = null;
  } else if (/^\/sessions\/[\da-f-]{36}$/i.test(path)) {
    const id = path.split('/')[2];
    page = 'Forehand review';
    content = <SessionReview key={id} id={id}
      session={sessions.find((session) => session.id === id)}
      initialResult={latestReview?.video_id === id ? latestReview : null} />;
  }

  return <Shell path={path} page={page}>
    {storageError && <p role="status" className="form-error">This browser could not save session history. Your review is available until you leave or reload the page.</p>}
    {content}
    <div hidden={path !== '/analyze'}><UploadAnalysis onComplete={completeAnalysis} /></div>
  </Shell>;
}
