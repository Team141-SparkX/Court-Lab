export function resolveOrigin(override, production, origin) {
  return (override || (production ? origin : 'http://127.0.0.1:8000')).replace(/\/+$/, '');
}

const apiOrigin = resolveOrigin(import.meta.env?.VITE_API_ORIGIN, import.meta.env?.PROD, globalThis.location?.origin ?? '');
const finished = ['completed', 'partial', 'insufficient_data'];

export function videoUrl(path) {
  return new URL(path, apiOrigin).href;
}

export function isFinished(status) {
  return finished.includes(status);
}

async function request(path, options = {}) {
  const timeout = AbortSignal.timeout(path === '/videos/upload' ? 90_000 : 15_000);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  let response;
  let data;
  try {
    response = await fetch(apiOrigin + '/api/v1' + path, { ...options, signal });
    data = await response.json().catch((error) => {
      if (signal.aborted) throw error;
      return null;
    });
  } catch {
    options.signal?.throwIfAborted();
    const error = new Error(timeout.aborted
      ? 'The server took too long to respond. Try again.'
      : 'Could not reach the analysis server. Check the connection and try again.');
    error.temporary = true;
    throw error;
  }

  if (!response.ok) {
    const detail = Array.isArray(data?.detail)
      ? data.detail.map((item) => item.msg).join(' ')
      : data?.detail;
    const error = new Error(response.status === 404 && path.startsWith('/videos/')
      ? 'This session is unavailable or has expired. Upload the recording again.'
      : typeof detail === 'string' ? detail : 'The analysis server could not complete the request.');
    error.status = response.status;
    throw error;
  }
  if (!data) throw new Error('The analysis server returned an empty response.');
  return data;
}

export function uploadVideo(file, signal) {
  const body = new FormData();
  body.append('file', file.type === 'video/mp4' ? file : file.slice(0, file.size, 'video/mp4'), file.name);
  return request('/videos/upload', { method: 'POST', body, signal });
}

export function getStatus(id, signal) {
  return request('/videos/' + id + '/status', { signal });
}

export function startAnalysis(id, handedness, signal) {
  return request('/videos/' + id + '/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ handedness }),
    signal,
  });
}

export function getSummary(id, signal) {
  return request('/videos/' + id + '/results/summary', { signal });
}

export function getResults(id, signal) {
  return request('/videos/' + id + '/results', { signal });
}

export function getFeedback(id, signal) {
  return request('/videos/' + id + '/feedback', { signal });
}
