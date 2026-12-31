import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, CircleAlert, CircleCheck, Target } from 'lucide-react';
import { getFeedback, getResults, getSummary, videoUrl } from './api.js';
import PageTitle from './PageTitle.jsx';
import { CoachingDetails, Measurements, ObservationJump, PrimaryEvidence } from './ReviewDetails.jsx';
import { activeInterval, coachingGroups, percent, readable, timeLabel } from './reviewData.js';
import StrokePhases from './StrokePhases.jsx';

const statusLabels = {
  completed: 'Analysis complete',
  partial: 'Partial analysis',
  insufficient_data: 'A clearer recording is needed',
};

const statusMessages = {
  partial: 'Some phases or measurements could not be determined. You can still review the available feedback.',
  insufficient_data: 'There was too little visible movement for a full review. Use the recording advice below for your next clip.',
};

const patterns = { beginner_pattern: 'Beginner pattern', expert_pattern: 'Expert pattern' };

function useReviewData(load, id, initial) {
  const [data, setData] = useState(initial);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!id || initial) return;
    const controller = new AbortController();
    load(id, controller.signal).then((value) => {
      if (!controller.signal.aborted) setData(value);
    }).catch((requestError) => {
      if (!controller.signal.aborted) setError(requestError.message);
    });
    return () => controller.abort();
  }, [id, initial, attempt, load]);

  function retry() {
    setError('');
    setAttempt((previous) => previous + 1);
  }

  return { data: initial ?? data, error, retry };
}

function ReviewContent({ result }) {
  const detailed = useReviewData(getResults, result.video_id);
  const coaching = useReviewData(getFeedback, result.video_id);
  const [mode, setMode] = useState(result.video.overlay_url ? 'overlay' : 'original');
  const [videoError, setVideoError] = useState(false);
  const [selected, setSelected] = useState(null);
  const [playhead, setPlayhead] = useState(0);
  const player = useRef(null);
  const pending = useRef(null);
  const replayFrame = useRef(0);
  const playbackRequest = useRef(0);

  const fullFeedback = coaching.data ?? detailed.data?.feedback;
  const feedback = fullFeedback ?? result.feedback;
  const score = result.scoring.overall_similarity;
  const playbackUrl = mode === 'overlay' ? result.video.overlay_url : result.video.original_url;
  const pattern = result.classification;
  const active = activeInterval(result.phases, result.contact_window, playhead);

  useEffect(() => () => cancelAnimationFrame(replayFrame.current), []);

  function stopReplay() {
    playbackRequest.current++;
    cancelAnimationFrame(replayFrame.current);
    replayFrame.current = 0;
  }

  function seek(seconds, end = null) {
    const video = player.current;
    stopReplay();
    pending.current = null;
    video.pause();
    if (!video.readyState) {
      pending.current = { seconds, end };
      return;
    }
    video.currentTime = seconds;
    setPlayhead(video.currentTime * 1000);
    if (end === null) return;

    const monitor = () => {
      if (video.currentTime >= end) {
        video.pause();
        video.currentTime = end;
        setPlayhead(video.currentTime * 1000);
      } else if (!video.paused) {
        replayFrame.current = requestAnimationFrame(monitor);
      }
    };
    const request = playbackRequest.current;
    video.play().then(() => {
      if (playbackRequest.current === request && player.current === video && !video.paused) {
        replayFrame.current = requestAnimationFrame(monitor);
      }
    }).catch(() => {});
  }

  function jump(timestamp, focus = true) {
    seek(timestamp / 1000);
    if (focus) player.current.focus();
  }

  function select(phase) {
    setSelected(phase);
    if (!videoError) jump(phase.start.timestamp_ms, false);
  }

  function switchMode(nextMode) {
    if (nextMode === mode) return;
    stopReplay();
    pending.current = { seconds: pending.current?.seconds ?? player.current.currentTime };
    setVideoError(false);
    setMode(nextMode);
  }

  function restorePosition() {
    if (pending.current) seek(pending.current.seconds, pending.current.end ?? null);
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
          src={videoUrl(playbackUrl)} onLoadedMetadata={restorePosition}
          onTimeUpdate={(event) => setPlayhead(event.currentTarget.currentTime * 1000)}
          onError={() => setVideoError(true)} />
        {videoError && <p className="form-error playback-error" role="alert"><CircleAlert size={18} aria-hidden="true" />This video could not be played. {mode === 'overlay' ? 'Try the original recording.' : 'Your browser may not support this MP4 codec.'}</p>}
        <StrokePhases phases={result.phases} contactWindow={result.contact_window} result={detailed.data}
          active={active} selected={selected} select={select} jump={jump} disabled={videoError}
          replay={(phase) => seek(phase.start.timestamp_ms / 1000, phase.end.timestamp_ms / 1000)} />
      </section>
      <section className="card form-card metrics-card" aria-labelledby="metrics-title">
        <h2 id="metrics-title">Session metrics</h2>
        <dl>
          {Number.isFinite(score) && <div><dt>Reference similarity</dt><dd>{Math.round(score)} / 100</dd></div>}
          <div><dt>Pose coverage</dt><dd>{percent(result.pose.coverage)}</dd></div>
          <div><dt>Hitting hand</dt><dd>{result.handedness === 'left' ? 'Left' : 'Right'}</dd></div>
          <div><dt>Video length</dt><dd>{timeLabel(result.video.duration_seconds * 1000)}</dd></div>
        </dl>
        {pattern.experimental && patterns[pattern.status] && <div className="pattern-note">
          <strong>Experimental movement pattern · {patterns[pattern.status]}</strong>
          <p>{pattern.message}</p>
          {pattern.warnings.length > 0 && <p>{pattern.warnings.map(readable).join(' · ')}</p>}
        </div>}
      </section>
    </div>

    <h2 className="coaching-title">Your personalised coaching</h2>
    <p className="quiet-text">Even with 100% pose coverage, some joints or parts of your swing can be hard to see.</p>
    <div className="dashboard-grid review-feedback">
      <section className="card form-card">
        {coachingGroups(feedback.primary_observations).map(({ label, items, kind }) =>
          <div key={kind} className="cue-group">
            <h3>{kind === 'strength' && <CircleCheck size={18} aria-hidden="true" />}{label}</h3>
            <ul className="feedback-list">
              {items.map((item) => <li key={item.id}>
                <strong>{item.cue?.title ?? item.title}</strong>
                <p>{item.cue?.noticed ?? item.observation}</p>
                {item.cue ? <>
                  <p><strong>Why it matters</strong> {item.cue.why}</p>
                  <p><strong>{kind === 'strength' ? 'Keep doing' : 'Try this'}</strong> {item.cue.action}</p>
                  <p>{item.cue.limitation}</p>
                </> : <p>{item.explanation}</p>}
                <ObservationJump item={item} jump={jump} disabled={videoError} />
                <PrimaryEvidence item={item} />
              </li>)}
            </ul>
          </div>)}
        {!feedback.primary_observations.length && <p>We couldn't track enough of your swing for a reliable practice tip. Check the recording advice below.</p>}
      </section>
      <section className="card form-card practice-card">
        <span className="tips-icon"><Target size={22} aria-hidden="true" /></span>
        {feedback.practice_suggestions.length > 0 && <>
          <h2>Your next practice focus</h2>
          <p>{feedback.practice_suggestions[0].purpose}</p>
        </>}
        <h3>Recommended practice drills</h3>
        {feedback.practice_suggestions.length ? <ul className="feedback-list">
          {feedback.practice_suggestions.map((drill) => <li key={drill.id}>
            <strong>{drill.name}</strong>
            <ol>{drill.steps.map((step, index) => <li key={index}>{step}</li>)}</ol>
          </li>)}
        </ul> : <p className="quiet-text">No drills were suggested for this recording.</p>}
      </section>
    </div>

    {(feedback.recording_improvements.length > 0 || result.status === 'insufficient_data') && <section className="card form-card review-notes">
      <h2>For your next recording</h2>
      {feedback.recording_improvements.length > 0 && <ul>
        {[...new Set(feedback.recording_improvements)].map((tip) => <li key={tip}>{tip}</li>)}
      </ul>}
      <a href="#/guide" className="text-link">Open recording guide <ArrowRight size={16} aria-hidden="true" /></a>
    </section>}
    <Measurements result={detailed.data} error={detailed.error} retry={detailed.retry} />
    <CoachingDetails feedback={fullFeedback} error={fullFeedback ? '' : coaching.error} retry={coaching.retry}
      jump={jump} disabled={videoError} warnings={result.warnings} limitations={result.limitations} />
  </>;
}

export default function SessionReview({ id, session, initialResult }) {
  const { data: result, error, retry } = useReviewData(getSummary, id, initialResult);
  return <>
    <a className="text-link review-back" href="#/sessions"><ArrowLeft size={16} aria-hidden="true" /> Session history</a>
    <PageTitle title="Forehand review" description={session?.name || 'Review your recorded forehand.'} />
    {error ? <section className="card form-card">
      <p role="alert" className="form-error">{error}</p>
      <button type="button" className="button button-dark" onClick={retry}>Retry</button>
    </section> : result ? <ReviewContent result={result} /> : <p role="status">Loading forehand review…</p>}
  </>;
}
