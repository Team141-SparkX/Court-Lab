import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, CircleAlert, Play, Target } from 'lucide-react';
import { getSummary, videoUrl } from './api.js';
import PageTitle from './PageTitle.jsx';

const statusLabels = {
  completed: 'Analysis complete',
  partial: 'Partial analysis',
  insufficient_data: 'A clearer recording is needed',
};

const statusMessages = {
  partial: 'Some phases or measurements could not be determined. You can still review the available feedback.',
  insufficient_data: 'There was too little visible movement for a full review. Use the recording advice below for your next clip.',
};

const phaseNames = {
  preparation: 'Preparation',
  backswing: 'Backswing',
  forward_swing: 'Forward swing',
  estimated_contact: 'Estimated contact',
  follow_through: 'Follow-through',
  recovery: 'Recovery',
  unclassified: 'Unclassified',
};

function timeLabel(milliseconds) {
  return (milliseconds / 1000).toFixed(1) + 's';
}

function ReviewContent({ result }) {
  const [mode, setMode] = useState(result.video.overlay_url ? 'overlay' : 'original');
  const [videoError, setVideoError] = useState(false);
  const player = useRef(null);
  const pendingTime = useRef(null);
  const feedback = result.feedback;
  const score = result.scoring.overall_similarity;
  const playbackUrl = mode === 'overlay' ? result.video.overlay_url : result.video.original_url;
  const pattern = result.classification;

  function seek(timestamp) {
    const seconds = timestamp / 1000;
    if (player.current.readyState > 0) {
      player.current.currentTime = seconds;
    } else {
      pendingTime.current = seconds;
    }
    player.current.focus();
  }

  function switchMode(nextMode) {
    if (nextMode === mode) return;
    pendingTime.current = pendingTime.current ?? player.current.currentTime;
    setVideoError(false);
    setMode(nextMode);
  }

  function restoreTime() {
    if (pendingTime.current !== null) {
      player.current.currentTime = pendingTime.current;
      pendingTime.current = null;
    }
  }

  return <>
    <div className="review-status">
      <strong>{statusLabels[result.status]}</strong>
      {statusMessages[result.status] && <p>{statusMessages[result.status]}</p>}
    </div>
    <div className="review-grid">
      <section className="card form-card playback-card" aria-labelledby="playback-title">
        <div className="playback-heading">
          <h2 id="playback-title">Stroke playback</h2>
          {result.video.overlay_url && <div className="view-switch" aria-label="Video view" role="group">
            <button type="button" aria-pressed={mode === 'original'} onClick={() => switchMode('original')}>Original</button>
            <button type="button" aria-pressed={mode === 'overlay'} onClick={() => switchMode('overlay')}>Pose overlay</button>
          </div>}
        </div>
        <video key={playbackUrl} ref={player} tabIndex={0} className="result-video" controls playsInline preload="metadata"
          aria-label={mode === 'overlay' ? 'Forehand pose overlay' : 'Original forehand recording'}
          src={videoUrl(playbackUrl)} onLoadedMetadata={restoreTime} onError={() => setVideoError(true)} />
        {videoError && <p className="form-error playback-error" role="alert"><CircleAlert size={18} aria-hidden="true" />This video could not be played. {mode === 'overlay' ? 'Try the original recording.' : 'Your browser may not support this MP4 codec.'}</p>}
        <div className="phase-section">
          <h3>Stroke phases</h3>
          {result.phases.length ? <ul className="phase-list">
            {result.phases.map((phase) => <li key={phase.name + phase.start.frame_index}>
              <button type="button" disabled={videoError} onClick={() => seek(phase.start.timestamp_ms)}>
                <Play size={13} aria-hidden="true" />{phaseNames[phase.name] || phase.name}
                <span>{timeLabel(phase.start.timestamp_ms)}</span>
              </button>
            </li>)}
          </ul> : <p>No stroke phases could be identified from this recording.</p>}
        </div>
      </section>
      <section className="card form-card metrics-card" aria-labelledby="metrics-title">
        <h2 id="metrics-title">Session metrics</h2>
        <dl>
          <div><dt>Reference similarity</dt><dd>{score == null ? 'Unavailable' : Math.round(score) + ' / 100'}</dd></div>
          <div><dt>Pose coverage</dt><dd>{Math.round(result.pose.coverage * 100)}%</dd></div>
          <div><dt>Hitting hand</dt><dd>{result.handedness === 'left' ? 'Left' : 'Right'}</dd></div>
          <div><dt>Video length</dt><dd>{timeLabel(result.video.duration_seconds * 1000)}</dd></div>
        </dl>
        {['beginner_pattern', 'expert_pattern'].includes(pattern.status) && <p className="pattern-note"><strong>Experimental movement pattern</strong>{pattern.message}</p>}
      </section>
    </div>

    <div className="dashboard-grid review-feedback">
      <section className="card form-card">
        <h2>Technique observations</h2>
        {feedback.primary_observations.length ? <ul className="feedback-list">
          {feedback.primary_observations.map((item) => <li key={item.id}>
            <h3>{item.title}</h3><p>{item.observation}</p>
            {item.explanation && <p>{item.explanation}</p>}
            <button type="button" className="text-link replay-link" disabled={videoError} onClick={() => seek(item.start.timestamp_ms)}>
              <Play size={14} aria-hidden="true" />Jump to {timeLabel(item.start.timestamp_ms)}
            </button>
          </li>)}
        </ul> : <p className="quiet-text">No technique observations are available for this clip.</p>}
      </section>
      <section className="card form-card practice-card">
        <span className="tips-icon"><Target size={22} aria-hidden="true" /></span>
        <h2>Practice suggestions</h2>
        {feedback.practice_suggestions.length ? <ul className="feedback-list">
          {feedback.practice_suggestions.map((drill) => <li key={drill.id}>
            <h3>{drill.name}</h3><p>{drill.purpose}</p>
            <ol>{drill.steps.map((step, index) => <li key={index}>{step}</li>)}</ol>
          </li>)}
        </ul> : <p className="quiet-text">No drills were suggested for this recording.</p>}
      </section>
    </div>

    {(feedback.recording_improvements.length > 0 || result.status === 'insufficient_data') && <section className="card form-card review-notes">
      <h2>For your next recording</h2>
      {feedback.recording_improvements.length > 0 && <ul>
        {feedback.recording_improvements.map((tip) => <li key={tip}>{tip}</li>)}
      </ul>}
      <a href="#/guide" className="text-link">Open recording guide <ArrowRight size={16} aria-hidden="true" /></a>
    </section>}
    {(result.warnings.length > 0 || result.limitations.length > 0) && <details className="card review-notes">
      <summary>Analysis notes and limitations</summary>
      <ul>{[...new Set([...result.warnings, ...result.limitations])].map((note) => <li key={note}>{note}</li>)}</ul>
    </details>}
  </>;
}

export default function SessionReview({ id, session, initialResult }) {
  const [result, setResult] = useState(initialResult);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (initialResult) return;
    let active = true;
    getSummary(id).then((data) => {
      if (active) setResult(data);
    }).catch((requestError) => {
      if (active) setError(requestError.message);
    });
    return () => { active = false; };
  }, [id, initialResult, attempt]);

  return <>
    <a className="text-link review-back" href="#/sessions"><ArrowLeft size={16} aria-hidden="true" /> Session history</a>
    <PageTitle title="Forehand review" description={session?.name || 'Review your recorded forehand.'} />
    {error ? <section className="card form-card">
      <p role="alert" className="form-error">{error}</p>
      <button type="button" className="button button-dark" onClick={() => {
        setError('');
        setAttempt(attempt + 1);
      }}>Retry</button>
    </section> : result ? <ReviewContent result={result} /> : <p role="status">Loading forehand review…</p>}
  </>;
}
