import React, { useCallback, useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import {
  ArrowRight, Check, CalendarDays, ChevronRight, Play, Terminal, ScanLine, Film, History as HistoryIcon, Plus,
  Moon, Sun, X,
} from 'lucide-react';
import { readSessions, rememberSession } from './sessions.js';
import SessionReview from './SessionReview.jsx';
import UploadAnalysis from './UploadAnalysis.jsx';
import PageTitle from './PageTitle.jsx';
import CourtBackdrop from './CourtBackdrop.jsx';
import GuideButton, { openGuide } from './GuideButton.jsx';
import { MAX_VIDEO_BYTES, MAX_VIDEO_SECONDS } from './videoValidation.js';
import { videoUrl } from './api.js';
import djokovic from './assets/djokovic.jpg';
import federer from './assets/federer-match.jpg';
import nadal from './assets/nadal.jpg';
import './styles.css';

const navigation = [
  { path: '/', label: 'Overview' },
  { path: '/analyze', label: 'Analyze' },
  { path: '/sessions', label: 'Sessions' },
];

const recordingTips = [
  ['Set up a side view', 'Keep the camera steady and level.', 'Place the camera on a tripod or stable surface beside you. Use even lighting and keep the camera still.'],
  ['Check the frame', 'Keep your feet, head and racket visible.', 'Leave enough space above your racket and below your feet to keep your whole swing in view.'],
  ['Record one forehand', 'Include the full follow-through.', 'Start in your ready position. Record one swing and keep filming until you finish the follow-through and recover.'],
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
    document.querySelector('meta[name="theme-color"]').content = next === 'dark' ? '#0c0e10' : '#f6f8f5';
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

function ServerStatus() {
  const [status, setStatus] = useState('Checking');
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      if (document.hidden) return;
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]);
        const response = await fetch(videoUrl('/health'), { signal, cache: 'no-store' });
        const data = await response.json();
        setStatus(response.ok && data.status === 'healthy' ? 'Online' : 'Offline');
      } catch {
        if (!controller.signal.aborted) setStatus('Offline');
      }
    }
    check();
    const timer = setInterval(check, 30000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, []);

  return <span className="api-status" data-status={status} role="status">API {status}</span>;
}

function Shell({ path, children }) {
  useEffect(() => {
    function navigate(event) {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) return;
      if (document.querySelector('dialog[open]')) return;
      if (event.key === '4') {
        event.preventDefault();
        openGuide();
        return;
      }
      const target = navigation[Number(event.key) - 1];
      if (!target) return;
      event.preventDefault();
      window.location.hash = target.path;
    }
    window.addEventListener('keydown', navigate);
    return () => window.removeEventListener('keydown', navigate);
  }, []);

  return <div className="shell" onPointerMove={moveSpotlight}>
    <CourtBackdrop />
    <a className="skip-link" href="#main-content" onClick={(event) => {
      event.preventDefault();
      document.getElementById('main-content').focus();
    }}>Skip to content</a>
    <header className="topbar">
      <Brand />
      <span className="workspace">Motion analysis</span>
      <div className="top-actions"><ServerStatus /><ThemeButton /></div>
    </header>
    <nav className="dock" aria-label="Main navigation">
      {navigation.map(({ path: target, label }, index) => {
        const active = path === target || (target === '/sessions' && path.startsWith('/sessions/'));
        const shortcut = 'Alt+' + (index + 1);
        return <a href={'#' + target} key={target} aria-current={active ? 'page' : undefined}
          aria-keyshortcuts={shortcut} title={label + ' (' + shortcut + ')'}>
          {label}
        </a>;
      })}
    </nav>
    <main className="content" id="main-content" tabIndex={-1}>{children}</main>
  </div>;
}

function EmptySessions() {
  return <div className="empty-session">
    <Terminal size={22} aria-hidden="true" />
    <div><h3>No sessions yet</h3>
      <p>Completed reviews will appear here on this browser.</p></div>
    <a className="text-link" href="#/analyze"><Plus size={16} aria-hidden="true" /> New analysis</a>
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

function RecordingTips({ detailed = false, checks, setChecks }) {
  const completed = checks.filter(Boolean).length;

  function toggle(index) {
    setChecks(checks.map((checked, i) => i === index ? !checked : checked));
  }

  const titleId = detailed ? 'guide-title' : 'tips-title';
  return <section className="card tips-card" aria-labelledby={titleId}>
    <div className="card-heading">
      <h2 id={titleId}>{detailed ? 'Recording guide' : 'Recording checklist'}</h2>
      <span className="check-status" role="status">
        {completed === checks.length ? 'Ready' : completed + ' / ' + checks.length}
      </span>
      {detailed && <button className="tour-close" aria-label="Close recording guide" type="button"
        onClick={event => event.currentTarget.closest('dialog').close()}><X size={18} aria-hidden="true" /></button>}
    </div>
    <div className="check-meter" aria-hidden="true">
      {recordingTips.map(([title], i) => <span key={title} className={i < completed ? 'filled' : ''} />)}
    </div>
    <ol className="checklist">{recordingTips.map(([title, hint, description], i) => <li key={title}>
      <label>
        <span className="step-number" aria-hidden="true">0{i + 1}</span>
        <span><strong>{title}</strong><span className="tip-detail">{detailed ? description : hint}</span></span>
        <input type="checkbox" checked={checks[i]} onChange={() => toggle(i)} />
        <span className="check-box" aria-hidden="true">{checks[i] && <Check size={15} />}</span>
      </label>
    </li>)}</ol>
    {!detailed && <GuideButton>Recording guide</GuideButton>}
  </section>;
}

const chapters = [
  ['What is CourtLab?', 'CourtLab helps tennis players review a single forehand from a phone video. It marks parts of the swing, shows how your joints move and suggests drills when the recording supports them.'],
  ['What can replay reveal?', 'Try following your hitting hand at full speed. When does it change direction? Select Backswing, then Forward swing, and use Replay phase to watch the transition as often as you need.'],
  ['Set up your camera', 'Film from the side in even light. Leave space above your racket and below your feet, and keep recording until you return to your ready position. A steady view helps CourtLab follow your movement.'],
  ['Upload a forehand', 'Choose New analysis and add one MP4 up to 30 seconds and 50 MB. Select the hand holding the racket so CourtLab follows the correct arm. Hold the analysis button to begin.'],
  ['Read the pose overlay', 'Switch between Original and Pose overlay at the same moment to check how the markers follow your joints. CourtLab uses body movement to estimate the contact window. It cannot confirm the exact frame when the ball hits the racket.'],
  ['Understand your metrics', 'For example, 80% pose coverage means CourtLab tracked your pose in eight out of ten frames. It says nothing about your skill. If your review is incomplete, look for missing body parts or poor lighting before filming again.'],
  ['Turn feedback into a drill', 'Suppose an observation describes how your elbow angle changed during the forward swing. Replay that phase and pause at each end. Try the Slow forehands drill without a ball and watch how your arm changes shape.'],
  ['Review your next attempt', 'Pick one observation and film another swing from the same angle. Open Sessions in this browser to revisit each review. Compare the same phase in both recordings and decide what to work on next.'],
];
const chapterSeconds = 8;

function timestamp(seconds) {
  return Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
}

function playTour(video, index) {
  video.scrollIntoView({ block: 'center' });
  video.currentTime = index * chapterSeconds;
  video.play().catch(() => {
    // Native controls remain available if the browser blocks playback.
  });
}

function Walkthrough({ player, dialog }) {
  const [step, setStep] = useState(0);

  return <dialog ref={dialog} className="card walkthrough" aria-labelledby="walkthrough-title" onClose={() => player.current?.pause()}>
    <div className="card-heading">
      <h2 id="walkthrough-title">How CourtLab works</h2>
      <span className="count">{timestamp(chapters.length * chapterSeconds)}</span>
      <button type="button" className="tour-close" aria-label="Close walkthrough" onClick={() => dialog.current.close()}>
        <X size={18} aria-hidden="true" />
      </button>
    </div>
    <div className="walkthrough-body">
      <div className="tour-viewer">
        <video ref={player} controls playsInline preload="none" poster="/recording.webp"
          src="/forehand-guide.mp4" aria-label="CourtLab walkthrough with English narration"
          onTimeUpdate={event => setStep(Math.min(chapters.length - 1, Math.floor(event.currentTarget.currentTime / chapterSeconds)))}>
          <track kind="captions" src="/forehand-guide.en.vtt" srcLang="en" label="English" />
        </video>
        <h3>{chapters[step][0]}</h3>
        <p>{chapters[step][1]}</p>
      </div>
      <div className="chapters" role="group" aria-label="Play a chapter">
        {chapters.map(([title], index) =>
          <button key={title} type="button" onClick={() => playTour(player.current, index)}
            aria-current={step === index ? 'step' : undefined}>
            <span className="chapter-number">{timestamp(index * chapterSeconds)}</span>
            <strong>{title}</strong>
            <Play size={15} aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  </dialog>;
}

const photos = [
  {
    name: 'Novak Djokovic', src: djokovic, focus: 'Follow-through',
    alt: 'Novak Djokovic with his racket across his chest on a clay court',
    prompt: 'Notice where his racket finishes relative to his shoulders. Where does your hand settle on replay?',
    credit: 'JC / Tennis-Bargains.com', source: 'Djokovic_forehand_(27042968865).jpg', shareAlike: true,
  },
  {
    name: 'Roger Federer', src: federer, focus: 'Playing arm',
    alt: 'Roger Federer extending his right arm toward the ball at the US Open',
    prompt: 'Trace the line from his shoulder to his wrist. How does your elbow angle change during the forward swing?',
    credit: 'John Togasaki', source: 'Amazing_Roger_Federer_-_Flickr_-_toga.jpg', shareAlike: false,
  },
  {
    name: 'Rafael Nadal', src: nadal, focus: 'Footwork',
    alt: 'Rafael Nadal finishing a forehand with his feet wide apart at Wimbledon',
    prompt: 'Look at the space between his feet. Pause your own replay before and after the swing to see how your stance changes.',
    credit: 'Kate from UK', source: 'Rafael_Nadal_2011_Wimbledon_forehand.jpg', shareAlike: true,
  },
];

function PhotoGuide({ photo, selectPhoto, showPose }) {
  return <section className="photo-guide" aria-label="Forehands in focus">
    <div className="player-picker" role="group" aria-label="Choose a player">
      {photos.map(item =>
        <button key={item.name} type="button" aria-pressed={!showPose && photo === item}
          onClick={() => selectPhoto(item)}>
          <img src={item.src} alt="" />
          <span>{item.name}</span>
        </button>
      )}
    </div>
    <div className="focus-note" aria-live="polite">
      <h3>{showPose ? 'Pose overlay' : photo.focus}</h3>
      <p>{showPose ? 'The markers show estimated joint positions. In your review, switch between the original and the overlay to check how closely they follow you.' : photo.prompt}</p>
    </div>
    <details className="credits">
      <summary>Photo credits</summary>
      {photos.map(item => <p key={item.name}>
        <a href={'https://commons.wikimedia.org/wiki/File:' + item.source} target="_blank" rel="noreferrer">
          {item.name} &copy; {item.credit}
        </a> &middot; <a href={'https://creativecommons.org/licenses/' + (item.shareAlike ? 'by-sa' : 'by') + '/2.0/'}
          target="_blank" rel="noreferrer">{item.shareAlike ? 'CC BY-SA 2.0' : 'CC BY 2.0'}</a>
      </p>)}
      <p>Via Wikimedia Commons. Photos cropped for display.</p>
    </details>
  </section>;
}

function Overview({ sessions, checks, setChecks }) {
  const player = useRef(null);
  const dialog = useRef(null);
  const [showPose, setShowPose] = useState(false);
  const [photo, setPhoto] = useState(photos[0]);

  function selectPhoto(item) {
    setPhoto(item);
    setShowPose(false);
  }

  function openWalkthrough() {
    dialog.current.showModal();
    playTour(player.current, 0);
  }

  return <>
    <div className="page-title overview-title">
      <h1><Terminal aria-hidden="true" />Analysis console</h1>
      <p><CalendarDays size={15} aria-hidden="true" />{new Date().toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</p>
    </div>
    <div className="dashboard-grid overview-grid">
      <section className="card studio" aria-labelledby="hero-title">
        <div className="card-heading studio-bar">
          <span className="window-lights" aria-hidden="true" />
          <span className="window-path">~/analysis/forehand</span>
          <button className="pose-toggle" type="button" aria-label="Show sample pose overlay"
            aria-pressed={showPose} onClick={() => setShowPose(!showPose)}>
            <ScanLine size={15} aria-hidden="true" /> Sample pose
          </button>
        </div>
        <div className="hero">
          {showPose ? <div className="hero-photo" aria-hidden="true">
            <svg className="pose" viewBox="0 0 600 400">
              <path d="M374 183 L410 149 L439 117 L497 69 L535 88 L558 100 M439 117 L451 185 L497 69 M451 185 L509 176 L497 69 M451 185 L414 250 L353 345 M509 176 L527 210 L536 248" />
              {[[374,183], [410,149], [439,117], [497,69], [535,88], [558,100], [451,185], [509,176], [414,250], [353,345], [527,210], [536,248]].map(([x, y]) =>
                <circle key={x} cx={x} cy={y} r="3.3" />)}
            </svg>
          </div> : <img className="match-photo" src={photo.src} alt={photo.alt}
            data-player={photo.name} />}
          <div className="hero-copy">
            <span className="photo-label">{showPose ? 'Sample pose overlay' : photo.name}</span>
            <h2 id="hero-title">Forehand<br />analysis</h2>
            <p>CourtLab turns your tennis video into a phase-by-phase replay with joint tracking and drills for your next practice.</p>
            <div className="hero-actions">
              <a className="button button-lime launch-analysis" href="#/analyze">
                <ScanLine size={19} aria-hidden="true" /> New analysis <ArrowRight size={16} aria-hidden="true" />
              </a>
              <button className="watch-intro" type="button" aria-haspopup="dialog" onClick={openWalkthrough}>
                <Play size={15} aria-hidden="true" /> Watch tour
                <span>{timestamp(chapters.length * chapterSeconds)}</span>
              </button>
            </div>
            <small>MP4 &middot; 50 MB max &middot; 30 sec max</small>
          </div>
        </div>
        <PhotoGuide photo={photo} showPose={showPose} selectPhoto={selectPhoto} />
      </section>
      <RecordingTips checks={checks} setChecks={setChecks} />
      <section className="card recent" aria-labelledby="recent-title">
        <div className="card-heading">
          <h2 id="recent-title"><HistoryIcon size={19} aria-hidden="true" />Recent sessions <span className="count">{sessions.length}</span></h2>
          <a className="text-link" href="#/sessions">View all <ArrowRight size={16} aria-hidden="true" /></a>
        </div>
        <SessionList sessions={sessions.slice(0, 4)} />
      </section>
    </div>
    <Walkthrough player={player} dialog={dialog} />
  </>;
}

function History({ sessions }) {
  return <>
    <PageTitle title="Session history" description="Reopen your forehand reviews saved on this browser." />
    <section className="card"><div className="card-heading"><h2><HistoryIcon size={18} aria-hidden="true" />Forehand sessions</h2></div><SessionList sessions={sessions} /></section>
  </>;
}

function Guide({ checks, setChecks, analyzing }) {
  return <dialog id="recording-guide" className="card guide-dialog" aria-labelledby="guide-title"
    onClick={event => {
      if (event.target === event.currentTarget) event.currentTarget.close();
    }}>
    <RecordingTips detailed checks={checks} setChecks={setChecks} />
    <div className="guide-footer">
      <h3>Video requirements</h3>
      <p>MP4 &middot; Up to {MAX_VIDEO_SECONDS} seconds &middot; {MAX_VIDEO_BYTES / 1024 / 1024} MB maximum</p>
      <p>Preview the clip and select your hitting hand before you hold the analysis button.</p>
      <form method="dialog">
        <button className="button button-light">{analyzing ? 'Back to analysis' : 'Close'}</button>
        {!analyzing && <a className="button button-dark" href="#/analyze"
          onClick={event => event.currentTarget.closest('dialog').close()}>Upload a recording <ArrowRight size={17} aria-hidden="true" /></a>}
      </form>
    </div>
  </dialog>;
}

function currentPath() {
  return window.location.hash.slice(1) || '/';
}

export default function App() {
  const [checks, setChecks] = useState(() => recordingTips.map(() => false));
  const [path, setPath] = useState(() => currentPath() === '/guide' ? '/' : currentPath());
  const [sessions, setSessions] = useState(readSessions);
  const [latestReview, setLatestReview] = useState(null);
  const [storageError, setStorageError] = useState(false);

  useEffect(() => {
    function handleNavigation() {
      if (currentPath() === '/guide') {
        window.history.replaceState(null, '', '#' + path);
        openGuide();
        return;
      }
      document.getElementById('recording-guide').close();
      setPath(currentPath());
      window.scrollTo(0, 0);
      document.getElementById('main-content').focus();
    }
    if (currentPath() === '/guide') handleNavigation();
    window.addEventListener('hashchange', handleNavigation);
    return () => window.removeEventListener('hashchange', handleNavigation);
  }, [path]);

  const completeAnalysis = useCallback((session, result) => {
    setStorageError(!rememberSession(session));
    setSessions((previous) => [session, ...previous.filter((item) => item.id !== session.id)]);
    setLatestReview(result);
    if (currentPath() === '/analyze') window.location.hash = '/sessions/' + session.id;
  }, []);

  let content = <Overview sessions={sessions} checks={checks} setChecks={setChecks} />;
  if (path === '/sessions') {
    content = <History sessions={sessions} />;
  } else if (path === '/analyze') {
    content = null;
  } else if (/^\/sessions\/[\da-f-]{36}$/i.test(path)) {
    const id = path.split('/')[2];
    content = <SessionReview key={id} id={id}
      session={sessions.find((session) => session.id === id)}
      initialResult={latestReview?.video_id === id ? latestReview : null} />;
  }

  return <Shell path={path}>
    <Guide checks={checks} setChecks={setChecks} analyzing={path === '/analyze'} />
    {storageError && <p role="status" className="form-error">This browser could not save session history. Your review is available until you leave or reload the page.</p>}
    {content}
    <div hidden={path !== '/analyze'}><UploadAnalysis onComplete={completeAnalysis} /></div>
  </Shell>;
}
