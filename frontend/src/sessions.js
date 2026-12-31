const storageKey = 'courtlab.sessions';

export function readSessions() {
  try {
    const sessions = JSON.parse(localStorage.getItem(storageKey) ?? '[]');
    return Array.isArray(sessions) ? sessions : [];
  } catch {
    return [];
  }
}

export function rememberSession(session) {
  const updated = [session, ...readSessions().filter((item) => item.id !== session.id)];
  try {
    localStorage.setItem(storageKey, JSON.stringify(updated));
  } catch {
    return false;
  }
  return true;
}
