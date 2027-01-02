import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowRight, CircleAlert, CloudUpload, Film, ScanLine } from 'lucide-react';
import { uploadVideo } from './api.js';
import { readPendingAnalysis, reviewAnalysis, savePendingAnalysis } from './analysisJob.js';
import { durationError, fileError } from './videoValidation.js';
import PageTitle from './PageTitle.jsx';

export default function UploadAnalysis({ onComplete }) {
  const [file, setFile] = useState(null);
  const [job, setJob] = useState(readPendingAnalysis);
  const [hand, setHand] = useState(job?.hand ?? 'right');
  const [preview, setPreview] = useState('');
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

  function submit(event) {
    event.preventDefault();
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
    <PageTitle title="New forehand analysis" description="Upload a recording of one forehand and choose your hitting hand." />
    {import.meta.env.PROD && <p className="form-note">Demo recordings and results are temporary and may disappear on restart. Anyone with the review link can access them. Only upload videos you have permission to share.</p>}
    <div className="dashboard-grid upload-grid">
      <form className="card form-card" onSubmit={submit}>
        <h2>Forehand video</h2>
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
            <Film size={20} aria-hidden="true" /><strong>{file.name}</strong>
            <button className="button button-light" type="button" disabled={busy} onClick={() => input.current.click()}>Replace</button>
          </div>
        </div> : <button className={'drop-zone' + (dragging ? ' is-dragging' : '')} type="button" disabled={busy}
          onClick={() => input.current.click()}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => { event.preventDefault(); setDragging(false); chooseFile(event.dataTransfer.files[0]); }}>
          <span className="empty-icon"><CloudUpload size={25} aria-hidden="true" /></span>
          <strong>Choose a video or drag it here</strong><span>MP4 · Up to 50 MB and 30 seconds</span>
        </button>}
        <fieldset disabled={busy || Boolean(job)} className="hand-options">
          <legend>Hitting hand</legend>
          <label><input type="radio" name="hand" checked={hand === 'right'} onChange={() => setHand('right')} /> Right</label>
          <label><input type="radio" name="hand" checked={hand === 'left'} onChange={() => setHand('left')} /> Left</label>
        </fieldset>
        {progress && <div className="analysis-progress">
          <p role="status">{progress.message}</p>
          <progress aria-label="Analysis progress" max={100} value={progress.progress ?? undefined} />
        </div>}
        {error && <p className="form-error" role="alert"><CircleAlert size={18} aria-hidden="true" />{error}</p>}
        {storageWarning && <p className="form-note" role="status">This browser could not save the pending upload for refresh recovery.</p>}
        <div className="review-actions">
          <button type="submit" className="button button-dark" disabled={busy || (!job && (!file || validation === 'checking'))}>
            <ScanLine size={17} aria-hidden="true" />{busy ? 'Analysis in progress' : job ? 'Retry analysis' : 'Analyze forehand'}
          </button>
          {job && !busy && <button type="button" className="button button-light" onClick={discardPending}>Choose another video</button>}
        </div>
      </form>
      <section className="card tips-card">
        <span className="tips-icon"><Film size={22} aria-hidden="true" /></span>
        <h2>Check your recording</h2>
        <ul><li><span className="tip-dot" />Your full body stays visible.</li>
          <li><span className="tip-dot" />The camera stays steady.</li>
          <li><span className="tip-dot" />The clip shows one forehand.</li></ul>
        <a href="#/guide" className="text-link">Open recording guide <ArrowRight size={16} aria-hidden="true" /></a>
      </section>
    </div>
  </>;
}
