import React, { useCallback, useEffect, useRef, useState } from 'react';
import { CircleAlert, CloudUpload, Film, ScanLine, SlidersHorizontal } from 'lucide-react';
import GuideButton from './GuideButton.jsx';
import { uploadVideo } from './api.js';
import { readPendingAnalysis, reviewAnalysis, savePendingAnalysis } from './analysisJob.js';
import { durationError, fileError } from './videoValidation.js';
import PageTitle from './PageTitle.jsx';

const holdDuration = 900;

function HoldButton({ disabled, onAnalyze }) {
  const timer = useRef(null);
  const [holding, setHolding] = useState(false);

  function cancel() {
    clearTimeout(timer.current);
    timer.current = null;
    setHolding(false);
  }

  useEffect(() => {
    if (disabled) cancel();
    window.addEventListener('blur', cancel);
    window.addEventListener('hashchange', cancel);
    return () => {
      clearTimeout(timer.current);
      window.removeEventListener('blur', cancel);
      window.removeEventListener('hashchange', cancel);
    };
  }, [disabled]);

  function start() {
    if (disabled || timer.current !== null) return;
    setHolding(true);
    timer.current = setTimeout(() => {
      cancel();
      onAnalyze();
    }, holdDuration);
  }

  return <button type="button" className="button button-dark hold-button" disabled={disabled}
    data-holding={holding} style={{ '--hold-duration': holdDuration + 'ms' }}
    onPointerDown={(event) => {
      if (event.isPrimary && event.button === 0) start();
    }}
    onPointerMove={(event) => {
      if (!holding) return;
      const box = event.currentTarget.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom) cancel();
    }}
    onPointerUp={cancel} onPointerLeave={cancel} onPointerCancel={cancel} onBlur={cancel}
    onKeyDown={(event) => {
      if (event.key === 'Escape') cancel();
      if (event.key === ' ' || event.key === 'Enter') {
        event.preventDefault();
        if (!event.repeat) start();
      }
    }}
    onKeyUp={(event) => {
      if (event.key === ' ' || event.key === 'Enter') cancel();
    }}
    onClick={(event) => {
      // Assistive technologies can activate a button without pointer or key events.
      if (event.detail === 0 && !holding) onAnalyze();
    }}>
    <ScanLine size={18} aria-hidden="true" /> {holding ? 'Keep holding…' : 'Hold to analyze forehand'}
  </button>;
}

export default function UploadAnalysis({ onComplete }) {
  const [file, setFile] = useState(null);
  const [job, setJob] = useState(readPendingAnalysis);
  const [hand, setHand] = useState(job?.hand ?? 'right');
  const [preview, setPreview] = useState('');
  const [seconds, setSeconds] = useState(null);
  const [validation, setValidation] = useState('idle');
  const [storageWarning, setStorageWarning] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState('');
  const input = useRef(null);
  const active = useRef(null);

  useEffect(() => {
    if (!file) {
      setPreview('');
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    const timer = setTimeout(() => {
      setValidation((status) => status === 'checking' ? 'unknown' : status);
    }, 8000);
    return () => {
      clearTimeout(timer);
      URL.revokeObjectURL(url);
    };
  }, [file]);

  function chooseFile(selected) {
    if (active.current || job || !selected) return;
    const problem = fileError(selected);
    setSeconds(null);
    setError(problem);
    setPreview('');
    setValidation(problem ? 'idle' : 'checking');
    setFile(problem ? null : selected);
  }

  function checkDuration(event) {
    const duration = event.currentTarget.duration;
    const problem = durationError(duration);
    if (problem) {
      setError(problem);
      setFile(null);
      setValidation('idle');
    } else {
      setSeconds(Number.isFinite(duration) ? duration : null);
      setValidation(Number.isFinite(duration) ? 'ready' : 'unknown');
    }
  }

  const run = useCallback(async (pending, selected, selectedHand, retry) => {
    if (active.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    active.current = controller;
    setBusy(true);
    setError('');
    try {
      if (!pending) {
        setProgress({ message: 'Uploading your recording…' });
        const uploaded = await uploadVideo(selected, signal);
        pending = { id: uploaded.video_id, hand: selectedHand, name: selected.name };
        setStorageWarning(!savePendingAnalysis(pending));
        setJob(pending);
        setFile(null);
      }

      setProgress({ message: 'Checking your analysis status…' });
      const result = await reviewAnalysis(pending, signal, setProgress, { retry });
      signal.throwIfAborted();
      onComplete({ ...pending, hand: result.handedness, date: new Date().toISOString() }, result);
      savePendingAnalysis(null);
      setJob(null);
      setStorageWarning(false);
    } catch (error) {
      if (signal.aborted) return;
      if (pending && (error.status === 404 || error.status === 422)) {
        savePendingAnalysis(null);
        setJob(null);
        setStorageWarning(false);
        setError('This upload is no longer available. Choose a recording to upload again.');
      } else {
        setError(error.message);
      }
    } finally {
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
        setProgress(null);
      }
    }
  }, [onComplete]);

  useEffect(() => {
    const saved = readPendingAnalysis();
    if (saved) void run(saved);
    return () => {
      const controller = active.current;
      active.current = null;
      controller?.abort();
    };
  }, [run]);

  function analyze() {
    if (!job && (!file || validation === 'checking')) return;
    void run(job, file, hand, Boolean(job));
  }

  function discardPending() {
    savePendingAnalysis(null);
    setJob(null);
    setStorageWarning(false);
    setError('');
  }

  return <>
    <PageTitle title="New forehand analysis" description="Preview one swing, choose your hitting hand and hold to start." />
    {import.meta.env.PROD && <p className="form-note">Demo recordings and results are temporary and may disappear on restart. Anyone with the review link can access them. Only upload videos you have permission to share.</p>}
    <div className="dashboard-grid upload-grid">
      <section className="card form-card recording-panel">
        <h2><Film size={18} aria-hidden="true" />Forehand video
          <span className="count" role="status">
            {job ? 'Uploaded' : !file ? 'No clip' : validation === 'checking' ? 'Checking' : 'Selected'}
          </span>
        </h2>
        <input ref={input} type="file" accept=".mp4,video/mp4" hidden onChange={(event) => {
          chooseFile(event.target.files[0]);
          event.target.value = '';
        }} />
        {job ? <p className="quiet-text">Uploaded recording <strong>{job.name}</strong></p> : file ? <div className="file-preview">
          {preview && <video key={preview} controls playsInline preload="metadata" src={preview}
            aria-label="Selected recording" onLoadedMetadata={checkDuration} onDurationChange={checkDuration}
            onError={() => setValidation('unknown')} />}
          {validation === 'checking' && <p className="form-note" role="status">Checking recording length…</p>}
          {validation === 'unknown' && <p className="form-note">The browser could not check the recording length. The server will validate the file.</p>}
          <div className="file-info">
            <Film size={20} aria-hidden="true" />
            <div><strong>{file.name}</strong>
              <small>{(file.size / 1024 / 1024).toFixed(2)} MB{seconds !== null && ' · ' + seconds.toFixed(1) + ' sec'}</small>
            </div>
            <button className="button button-light" type="button" disabled={busy} onClick={() => input.current.click()}>Replace</button>
          </div>
        </div> : <button className={'drop-zone' + (dragging ? ' is-dragging' : '')} type="button" disabled={busy}
          onClick={() => input.current.click()}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => { event.preventDefault(); setDragging(false); chooseFile(event.dataTransfer.files[0]); }}>
          <span className="empty-icon"><CloudUpload size={30} aria-hidden="true" /></span>
          <strong>{dragging ? 'Release to preview' : 'Drop your forehand video here'}</strong>
          <span className="clip-limits">MP4 · Up to 50 MB · 30 seconds max</span>
          <span className="browse-video">Choose video</span>
        </button>}
        {error && <p className="form-error" role="alert"><CircleAlert size={18} aria-hidden="true" />{error}</p>}
        <GuideButton />
      </section>
      <section className="card form-card analysis-setup">
        <h2><SlidersHorizontal size={18} aria-hidden="true" />Analysis settings</h2>
        <figure className="camera-example">
          <img src="/recording.webp" alt="A phone on a tripod framing a player's entire forehand from the side" />
          <figcaption>Side view · Full body in frame</figcaption>
        </figure>
        <fieldset disabled={busy || Boolean(job)} className="hand-options">
          <legend>Hitting hand</legend>
          <label><input type="radio" name="hand" checked={hand === 'right'} onChange={() => setHand('right')} /> Right</label>
          <label><input type="radio" name="hand" checked={hand === 'left'} onChange={() => setHand('left')} /> Left</label>
        </fieldset>
        {progress && <div className="analysis-progress">
          <p role="status">{progress.message}</p>
          <progress aria-label="Analysis progress" max={100} value={progress.progress ?? undefined} />
        </div>}
        {storageWarning && <p className="form-note" role="status">This browser could not save the pending upload for refresh recovery.</p>}
        <div className="review-actions">
          {busy || job ? <button type="button" className="button button-dark" disabled={busy} onClick={analyze}>
            <ScanLine size={17} aria-hidden="true" />{busy ? 'Analysis in progress' : 'Retry analysis'}
          </button> : <HoldButton disabled={!file || validation === 'checking'} onAnalyze={analyze} />}
          {job && !busy && <button type="button" className="button button-light" onClick={discardPending}>Choose another video</button>}
        </div>
        {!busy && !job && !file && <p className="setup-hint">Choose a video to enable analysis.</p>}
      </section>
    </div>
  </>;
}
