const storageKey = 'courtlab.sessions';

export function readSessions() {
  try {
    const sessions = JSON.parse(localStorage.getItem(storageKey) ?? '[]');
    return Array.isArray(sessions) ? sessions : [];
  } catch {
    return [];
  }
}
