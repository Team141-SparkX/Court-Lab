import React from 'react';
import { CircleAlert, Play } from 'lucide-react';
import {
  additionalObservations, jumpToEvidence, measurementRows, percent, phaseNames, readable, timeLabel, valueLabel,
} from './reviewData.js';

export function DetailError({ message, retry }) {
  return <div className="detail-error">
    <p className="form-error" role="alert"><CircleAlert size={17} aria-hidden="true" />{message}</p>
    <button type="button" className="button button-light" onClick={retry}>Retry details</button>
  </div>;
}

export function Measurements({ result, error, retry }) {
  const details = result?.measurements;
  const rows = details ? measurementRows(details.statistics, details.units, result.handedness) : [];
  const measured = rows.filter(({ data }) => data.valid_frames > 0);
  const missing = rows.filter(({ data }) => data.valid_frames === 0);
  return <details className="card review-notes">
    <summary>Biomechanical measurements</summary>
    {error ? <DetailError message={error} retry={retry} /> : !details ? <p role="status">Loading measurements…</p> : <>
      <p>These are approximate measurements from your camera view. Coverage shows how often a value was available.</p>
      {measured.length ? <dl className="measurement-grid">
        {measured.map(({ name, label, unit, data }) => <div key={name}>
          <dt>{label}</dt>
          <dd>{data.aggregates_withheld || !Number.isFinite(data.median)
            ? 'Unavailable'
            : <>Median {valueLabel(data.median, unit)}
              {Number.isFinite(data.minimum) && Number.isFinite(data.maximum) &&
                <small>Low {valueLabel(data.minimum, unit)} · High {valueLabel(data.maximum, unit)}</small>}</>}</dd>
          <dd className="quiet-text">{data.valid_frames} of {details.frames_processed} frames · {valueLabel(data.coverage_percent, '%')} coverage</dd>
          {data.aggregates_withheld && <dd className="quiet-text">Summary withheld · {readable(data.aggregates_withheld)}</dd>}
        </div>)}
      </dl> : <p>No measurements are available for this recording.</p>}
      {missing.length > 0 && <details className="phase-measurements">
        <summary>Measurements with no valid frames ({missing.length})</summary>
        <ul>{missing.map(({ name, label }) => <li key={name}>{label}</li>)}</ul>
      </details>}
    </>}
  </details>;
}

export function PhaseMeasurements({ result, phase }) {
  const features = result?.evaluation.phase_summaries[phase.name];
  if (!features) return null;
  if (features.interval.start.frame_index !== phase.start.frame_index
    || features.interval.end.frame_index !== phase.end.frame_index) return null;
  const rows = measurementRows(features.statistics, result.measurements.units, result.handedness);
  return <details className="phase-measurements">
    <summary>Phase measurements</summary>
    {rows.length ? <dl className="measurement-grid">
      {rows.map(({ name, label, unit, data }) => <div key={name}>
        <dt>{label}</dt>
        <dd>Median {valueLabel(data.median, unit)}</dd>
        <dd className="quiet-text">{percent(data.measurement_reliability)} measurement reliability · {percent(data.coverage)} coverage · {data.valid_count} frames</dd>
      </div>)}
    </dl> : <p>No reliable measurements are available for this phase.</p>}
    {features.warnings.length > 0 && <p>{features.warnings.map(readable).join(' · ')}</p>}
  </details>;
}

export function ObservationJump({ item, jump, disabled }) {
  return item.start && <button type="button" className="text-link replay-link" disabled={disabled}
    onClick={() => jumpToEvidence(item, jump)}>
    <Play size={14} aria-hidden="true" />Jump to {timeLabel(item.start.timestamp_ms)}
  </button>;
}

function ObservationEvidence({ item }) {
  return <>
    <p>{item.phases.map((phase) => phaseNames[phase]).join(', ')}
      {item.phases.length > 0 && ' · '}{timeLabel(item.start.timestamp_ms)} to {timeLabel(item.end.timestamp_ms)}</p>
    <p>Measured {valueLabel(item.value, item.unit)} · {percent(item.reliability)} reliability</p>
    {item.warnings.length > 0 && <p>{item.warnings.map(readable).join(' · ')}</p>}
  </>;
}

export function CoachingDetails({ feedback, error, retry, jump, disabled, warnings, limitations }) {
  const notes = [...new Set([...warnings, ...limitations])];
  const additional = feedback ? additionalObservations(feedback, feedback.primary_observations) : [];
  return <details className="card review-notes">
    <summary>Detailed coaching feedback</summary>
    <p>Reliability describes tracking and timing quality. It is not a probability that advice is correct.</p>
    {error ? <DetailError message={error} retry={retry} /> : !feedback ? <p role="status">Loading detailed coaching…</p> : <>
      {additional.length ? <ul className="feedback-list">
        {additional.map((item) => <li key={item.id}>
          <h3>{item.title}</h3>
          <p>{item.observation}</p>
          {item.explanation && <p>{item.explanation}</p>}
          <ObservationEvidence item={item} />
          <ObservationJump item={item} jump={jump} disabled={disabled} />
        </li>)}
      </ul> : <p>No additional technique observations are available for this recording.</p>}
      {Object.keys(feedback.withheld).length > 0 && <details className="phase-measurements">
        <summary>Why some observations were withheld</summary>
        <ul>{Object.entries(feedback.withheld).map(([id, reasons]) => <li key={id}>
          {id} · {reasons.map(readable).join(', ')}
        </li>)}</ul>
      </details>}
    </>}
    {notes.length > 0 && <>
      <h3>Warnings and limitations</h3>
      <ul>{notes.map((note) => <li key={note}>{readable(note)}</li>)}</ul>
    </>}
  </details>;
}

export function PrimaryEvidence({ item }) {
  return <details className="phase-measurements">
    <summary>Supporting measurement</summary>
    {item.cue && <><p>{item.observation}</p><p>{item.explanation}</p></>}
    <ObservationEvidence item={item} />
  </details>;
}
