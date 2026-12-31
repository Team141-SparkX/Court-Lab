import React from 'react';
import { Play } from 'lucide-react';
import { PhaseMeasurements } from './ReviewDetails.jsx';
import {
  intervalKey, keyframeLabels, measurementRows, percent, phaseNames, timeLabel, valueLabel,
} from './reviewData.js';

function Keyframes({ frames, result, jump, disabled }) {
  return <ul className="keyframe-list">
    {frames.map(([name, frame]) => {
      const rows = measurementRows(frame.measurements, result.measurements.units, result.handedness)
        .filter(({ data }) => Number.isFinite(data));
      return <li key={name}>
        <strong>{keyframeLabels[name][1]}</strong>
        <p>{timeLabel(frame.timestamp_ms)} · {percent(frame.reliability)} detection reliability</p>
        <button className="text-link replay-link" type="button" disabled={disabled}
          onClick={() => jump(frame.timestamp_ms)}>
          <Play size={14} aria-hidden="true" />Inspect frame {frame.frame_index + 1}
        </button>
        {rows.length > 0 && <details>
          <summary>Measurements at this frame</summary>
          <dl className="measurement-grid">
            {rows.map(({ name: metric, label, unit, data }) => <div key={metric}>
              <dt>{label}</dt><dd>{valueLabel(data, unit)}</dd>
            </div>)}
          </dl>
        </details>}
      </li>;
    })}
  </ul>;
}

export default function StrokePhases({ phases, contactWindow, result, active, selected, select, jump, replay, disabled }) {
  const timeline = phases.filter((phase) => phase.name !== 'unclassified');
  if (contactWindow && !timeline.some((phase) => intervalKey(phase) === intervalKey(contactWindow))) {
    timeline.push(contactWindow);
    timeline.sort((first, second) => first.start.timestamp_ms - second.start.timestamp_ms);
  }
  const frames = Object.keys(keyframeLabels).flatMap((name) => {
    const frame = result?.keyframes[name];
    return frame ? [[name, frame]] : [];
  });
  const selectedFrames = selected ? frames.filter(([name]) => keyframeLabels[name][0] === selected.name) : [];
  const otherFrames = frames.filter(([name]) => !timeline.some((phase) => phase.name === keyframeLabels[name][0]));

  return <div className="phase-section">
    <h3>Stroke phases</h3>
    {timeline.length ? <>
      <ul className="phase-list">
        {timeline.map((phase) => {
          const key = intervalKey(phase);
          const isActive = active && intervalKey(active) === key;
          return <li key={key}>
            <button type="button" onClick={() => select(phase)} aria-pressed={Boolean(selected && intervalKey(selected) === key)}
              aria-current={isActive ? 'step' : undefined}>
              {phaseNames[phase.name]} <span>{timeLabel(phase.start.timestamp_ms)}</span>
            </button>
          </li>;
        })}
      </ul>
      {active && <p className="phase-current">At playhead · {phaseNames[active.name]}</p>}
    </> : <p>No stroke phases could be identified from this recording.</p>}
    {contactWindow && <p className="contact-note">
      Estimated contact window · {timeLabel(contactWindow.start.timestamp_ms)} to {timeLabel(contactWindow.end.timestamp_ms)}.
      CourtLab estimates the window from movement. Racket–ball contact is unobserved.
    </p>}
    {selected && <div className="phase-detail">
      <h3>{phaseNames[selected.name]}</h3>
      <p>{timeLabel(selected.start.timestamp_ms)} to {timeLabel(selected.end.timestamp_ms)} · {timeLabel(selected.duration_ms)} duration</p>
      <p>{percent(selected.reliability)} detection reliability</p>
      <div className="review-actions">
        <button type="button" className="button button-light" disabled={disabled} onClick={() => jump(selected.start.timestamp_ms)}>Jump to start</button>
        <button type="button" className="button button-light" disabled={disabled || selected.duration_ms <= 0} onClick={() => replay(selected)}>
          <Play size={14} aria-hidden="true" />Replay phase
        </button>
      </div>
      <PhaseMeasurements result={result} phase={selected} />
      {selectedFrames.length ? <Keyframes frames={selectedFrames} result={result} jump={jump} disabled={disabled} />
        : result && <p>No keyframes are available for this phase.</p>}
    </div>}
    {otherFrames.length > 0 && <details className="phase-measurements">
      <summary>Other detected keyframes</summary>
      <Keyframes frames={otherFrames} result={result} jump={jump} disabled={disabled} />
    </details>}
  </div>;
}
