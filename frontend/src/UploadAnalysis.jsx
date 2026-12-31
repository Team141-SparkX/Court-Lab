import React, { useEffect, useRef, useState } from 'react';
import { ArrowRight, CircleAlert, CloudUpload, Film, ScanLine } from 'lucide-react';
import { getStatus, getSummary, isFinished, startAnalysis, uploadVideo } from './api.js';
import PageTitle from './PageTitle.jsx';

export default function UploadAnalysis({ onComplete }) {
  const [file, setFile] = useState(null);
  const [hand, setHand] = useState('right');
  const [preview, setPreview] = useState('');
  const [previewError, setPreviewError] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState('');
  const input = useRef(null);
  const job = useRef(null);

  useEffect(() => {
    if (!file) {
      setPreview('');
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function chooseFile(selected) {
    if (busy || !selected) return;
    setError('');
    setPreviewError(false);
    setProgress(null);
    setFile(null);
    job.current = null;

    if (!/\.mp4$/i.test(selected.name) && selected.type !== 'video/mp4') {
      setError('Choose an MP4 video.');
    } else if (selected.size === 0) {
      setError('This file is empty. Choose another video.');
    } else if (selected.size > 50 * 1024 * 1024) {
      setError('Choose a video no larger than 50 MB.');
    } else {
      setFile(selected);
    }
  }

  function changeHand(nextHand) {
    setHand(nextHand);
    setProgress(null);
    setError('');
    if (job.current) job.current.started = false;
  }

  async function submit(event) {
    event.preventDefault();
    if (!file || busy) return;
    setBusy(true);
    setError('');
    try {
      if (!job.current) {
        setProgress({ message: 'Uploading your recording…', progress: null });
        const upload = await uploadVideo(file);
        job.current = { id: upload.video_id, started: false };
      }

      const { id, started } = job.current;
      setProgress({ message: 'Connecting to the analysis server…', progress: null });
      let status = started ? await getStatus(id) : await startAnalysis(id, hand);
      job.current.started = true;

      while (status.status === 'queued' || status.status === 'processing') {
        setProgress(status);
        await new Promise((resolve) => setTimeout(resolve, 750));
        status = await getStatus(id);
      }

      if (!isFinished(status.status)) {
        job.current.started = false;
        throw new Error(status.message || 'Analysis could not read this recording. Try again.');
      }
      if (status.handedness && status.handedness !== hand) {
        job.current.started = false;
        throw new Error('A review for the other hitting hand finished. Try again to use your current selection.');
      }
      setProgress({ message: 'Opening your review…', progress: 100 });
      const result = await getSummary(id);
      onComplete({ id, name: file.name, hand, date: new Date().toISOString() }, result);
      job.current = null;
      setFile(null);
    } catch (requestError) {
      if (requestError.status === 404) job.current = null;
      setError(requestError.message);
    } finally {
      setBusy(false);
      setProgress(null);
    }
  }

  return <>
    <PageTitle title="New forehand analysis" description="Upload a recording of one forehand and choose your hitting hand." />
    <div className="dashboard-grid upload-grid">
      <form className="card form-card" onSubmit={submit}>
        <h2>Forehand video</h2>
        <input ref={input} type="file" accept=".mp4,video/mp4" hidden onChange={(event) => {
          chooseFile(event.target.files[0]);
          event.target.value = '';
        }} />
        {file ? <div className="file-preview">
          {preview && !previewError && <video key={preview} controls playsInline preload="metadata" src={preview}
            aria-label="Selected recording" onError={() => setPreviewError(true)} />}
          {previewError && <p className="form-note">Preview is unavailable in this browser. You can still submit the file for analysis.</p>}
          <div className="file-info">
            <Film size={20} aria-hidden="true" /><strong>{file.name}</strong>
            <button className="button button-light" type="button" disabled={busy} onClick={() => input.current.click()}>Replace</button>
          </div>
        </div> : <button className={'drop-zone' + (dragging ? ' is-dragging' : '')} type="button"
          onClick={() => input.current.click()}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => { event.preventDefault(); setDragging(false); chooseFile(event.dataTransfer.files[0]); }}>
          <span className="empty-icon"><CloudUpload size={25} aria-hidden="true" /></span>
          <strong>Choose a video or drag it here</strong><span>MP4 · Up to 50 MB and 30 seconds</span>
        </button>}
        <fieldset disabled={busy} className="hand-options">
          <legend>Hitting hand</legend>
          <label><input type="radio" name="hand" checked={hand === 'right'} onChange={() => changeHand('right')} /> Right</label>
          <label><input type="radio" name="hand" checked={hand === 'left'} onChange={() => changeHand('left')} /> Left</label>
        </fieldset>
        {progress && <div className="analysis-progress">
          <p role="status">{progress.message}</p>
          <progress aria-label="Analysis progress" max={100} value={progress.progress ?? undefined} />
        </div>}
        {error && <p className="form-error" role="alert"><CircleAlert size={18} aria-hidden="true" />{error}</p>}
        <button type="submit" className="button button-dark" disabled={!file || busy}>
          <ScanLine size={17} aria-hidden="true" />{busy ? 'Analysis in progress' : 'Analyze forehand'}
        </button>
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
