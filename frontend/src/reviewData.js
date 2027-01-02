export const phaseNames = {
  preparation: 'Preparation', backswing: 'Backswing', forward_swing: 'Forward swing',
  estimated_contact: 'Estimated contact', follow_through: 'Follow-through',
  recovery: 'Recovery', unclassified: 'Unclassified',
};

export const keyframeLabels = {
  preparation_reference: ['preparation', 'Ready position'],
  backswing_start: ['backswing', 'Start of backswing'],
  maximum_backswing: ['backswing', 'Furthest take-back'],
  forward_swing_start: ['forward_swing', 'Start of forward swing'],
  peak_wrist_speed: ['forward_swing', 'Peak wrist speed'],
  estimated_contact: ['estimated_contact', 'Estimated contact moment'],
  follow_through_end: ['follow_through', 'End of follow-through'],
  recovery_reference: ['recovery', 'Return to ready position'],
};

const metricLabels = {
  left_elbow_angle: 'Left elbow angle', right_elbow_angle: 'Right elbow angle',
  left_knee_angle: 'Left knee angle', right_knee_angle: 'Right knee angle',
  left_knee_flexion: 'Left knee bend', right_knee_flexion: 'Right knee bend',
  torso_inclination: 'Torso lean', shoulder_tilt: 'Shoulder tilt', hip_tilt: 'Hip tilt',
  stance_width_normalised: 'Ankle spacing', stance_width_pixels: 'Ankle spacing in the image',
  left_wrist_displacement: 'Left wrist movement', right_wrist_displacement: 'Right wrist movement',
  left_wrist_speed_px_s: 'Left wrist speed', right_wrist_speed_px_s: 'Right wrist speed',
  playing_elbow_angle: 'Hitting-arm elbow angle', playing_wrist_speed_px_s: 'Hitting-hand wrist speed',
  bilateral_flexion: 'Average left and right knee bend', knee_difference: 'Difference in knee bend',
  relative_speed: 'Wrist speed relative to body', relative_speed_torso_s: 'Wrist speed relative to body',
};

const derivedUnits = {
  bilateral_flexion: 'degrees', knee_difference: 'degrees',
  relative_speed: 'torso lengths/s', relative_speed_torso_s: 'torso lengths/s',
};

export function timeLabel(milliseconds) {
  return (milliseconds / 1000).toFixed(3).replace(/\.?0+$/, '') + ' s';
}

export function percent(fraction) {
  return Math.round(fraction * 100) + '%';
}

export function valueLabel(value, unit) {
  if (!Number.isFinite(value)) return 'Unavailable';
  const formatted = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
  if (unit === 'degrees') return formatted + '°';
  if (unit === '%') return formatted + '%';
  return unit ? formatted + ' ' + unit : formatted;
}

export function readable(code) {
  return code.replaceAll('_', ' ');
}

export function intervalKey(interval) {
  return interval.name + ':' + interval.start.frame_index;
}

export function activeInterval(phases, contactWindow, milliseconds) {
  const within = (interval) => milliseconds >= interval.start.timestamp_ms && milliseconds <= interval.end.timestamp_ms;
  if (contactWindow && within(contactWindow)) return contactWindow;
  // Adjacent phases can share a boundary. Prefer the phase that starts there.
  return phases.findLast((interval) => interval.name !== 'unclassified' && within(interval));
}

export function measurementRows(entries, units, hand) {
  return Object.entries(entries).flatMap(([name, data]) => {
    const source = name.replace(/^playing_/, hand + '_');
    const unit = units[source] ?? derivedUnits[name];
    return metricLabels[name] && unit ? [{ name, label: metricLabels[name], unit, data }] : [];
  });
}

export function additionalObservations(feedback, primary) {
  const displayed = new Set(primary.map((item) => item.id));
  return feedback.observations.filter((item) => {
    if (displayed.has(item.id)) return false;
    displayed.add(item.id);
    return true;
  });
}

export function coachingGroups(cards) {
  const labels = {
    strength: "What you're doing well",
    improvement: 'What to improve',
    observation: 'What we noticed',
  };
  const unique = [...new Map(cards.map(card => [card.id, card])).values()];
  return Object.entries(labels).map(([kind, label]) => ({
    kind, label, items: unique.filter(card => (card.cue?.classification ?? 'observation') === kind),
  })).filter(group => group.items.length);
}

export function jumpToEvidence(item, jump) {
  const ms = item.start?.timestamp_ms;
  if (Number.isFinite(ms) && ms >= 0) jump(ms);
}
