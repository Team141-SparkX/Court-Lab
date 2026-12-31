import React, { useEffect, useState } from 'react';
import { getSummary, videoUrl } from './api.js';
import PageTitle from './PageTitle.jsx';

const statusLabels = {
  completed: 'Analysis complete',
  partial: 'Partial analysis',
  insufficient_data: 'A clearer recording is needed',
};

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
    <PageTitle title="Forehand review" description={session?.name || 'Review your recorded forehand.'} />
    {error ? <section className="card form-card">
      <p role="alert" className="form-error">{error}</p>
      <button type="button" className="button button-dark" onClick={() => {
        setError('');
        setAttempt(attempt + 1);
      }}>Retry</button>
    </section> : result ? <section className="card form-card">
      <h2>{statusLabels[result.status]}</h2>
      <video className="result-video" controls playsInline preload="metadata" aria-label="Forehand recording"
        src={videoUrl(result.video.overlay_url || result.video.original_url)} />
      {result.feedback.recording_improvements.length > 0 && <ul>
        {result.feedback.recording_improvements.map((tip) => <li key={tip}>{tip}</li>)}
      </ul>}
    </section> : <p role="status">Loading forehand review…</p>}
  </>;
}
