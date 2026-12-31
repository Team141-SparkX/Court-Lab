import test from 'node:test';
import assert from 'node:assert/strict';
import { activeInterval, additionalObservations, measurementRows, timeLabel, valueLabel } from '../src/reviewData.js';
import { durationError, fileError, MAX_VIDEO_BYTES } from '../src/videoValidation.js';

function phase(name, start, end) {
  return { name, start: { timestamp_ms: start }, end: { timestamp_ms: end } };
}

test('uses the contact window and handles shared phase boundaries and gaps', () => {
  const back = phase('backswing', 200, 700);
  const forward = phase('forward_swing', 700, 1000);
  const contact = phase('estimated_contact', 970, 1030);
  const unknown = phase('unclassified', 1000, 1500);
  const phases = [back, forward, unknown];
  assert.equal(activeInterval(phases, contact, 700), forward);
  assert.equal(activeInterval(phases, contact, 985), contact);
  assert.equal(activeInterval(phases, contact, 1100), undefined);
  assert.equal(activeInterval(phases, contact, 100), undefined);
});

test('uses backend units for playing-hand metrics and preserves missing and zero values', () => {
  const rows = measurementRows({ playing_elbow_angle: { median: 0 }, left_knee_flexion: { median: null } },
    { left_elbow_angle: 'degrees', left_knee_flexion: 'degrees' }, 'left');
  assert.equal(valueLabel(rows[0].data.median, rows[0].unit), '0°');
  assert.equal(valueLabel(rows[1].data.median, rows[1].unit), 'Unavailable');
  assert.equal(timeLabel(1030), '1.03 s');
});

test('excludes already highlighted and repeated observations by backend ID', () => {
  const primary = [{ id: 'UB01' }];
  const extra = { id: 'SW02' };
  assert.deepEqual(additionalObservations({ observations: [...primary, extra, extra] }, primary), [extra]);
});

test('validates video type, empty files, file size, and the exact maximum duration', () => {
  assert.match(fileError({ name: 'bad.mov', type: 'video/quicktime', size: 1 }), /MP4/);
  assert.match(fileError({ name: 'empty.mp4', size: 0 }), /empty/);
  assert.match(fileError({ name: 'large.mp4', size: MAX_VIDEO_BYTES + 1 }), /50 MB/);
  assert.equal(fileError({ name: 'limit.MP4', size: MAX_VIDEO_BYTES }), '');
  assert.equal(durationError(30), '');
  assert.match(durationError(30.001), /30 seconds/);
  assert.equal(durationError(NaN), '');
});

import { coachingGroups, jumpToEvidence } from '../src/reviewData.js';

test('shows a legacy observation once and omits unsupported coaching sections', () => {
  const old = { id: 'UB02' };
  const rhythm = { id: 'SW08', cue: { classification: 'strength' } };
  const groups = coachingGroups([old, rhythm, old]);
  assert.deepEqual(groups.map(g => g.items), [[rhythm], [old]]);
  assert.deepEqual(coachingGroups([]), []);
  assert.equal(coachingGroups([{ id: 'SW08', cue: { classification: 'improvement' } }])[0].label, 'What to improve');
});

test('coaching jumps pass exact milliseconds including zero and ignore missing evidence', () => {
  const calls = [];
  for (const timestamp_ms of [0, 1133, undefined, -1, NaN]) {
    jumpToEvidence({ start: { timestamp_ms } }, ms => calls.push(ms));
  }
  assert.deepEqual(calls, [0, 1133]);
});
