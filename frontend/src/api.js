const apiOrigin = (import.meta.env.VITE_API_ORIGIN || 'http://127.0.0.1:8000').replace(/\/+$/, '');
const finished = ['completed', 'partial', 'insufficient_data'];

export function videoUrl(path) {
  return new URL(path, apiOrigin).href;
}

export function isFinished(status) {
  return finished.includes(status);
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(apiOrigin + '/api/v1' + path, options);
  } catch {
    throw new Error('Could not reach the analysis server. Check the connection and try again.');
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = Array.isArray(data?.detail)
      ? data.detail.map((item) => item.msg).join(' ')
      : data?.detail;
    const error = new Error(typeof detail === 'string' ? detail : 'The analysis server could not complete the request.');
    error.status = response.status;
    throw error;
  }
  if (!data) throw new Error('The analysis server returned an empty response.');
  return data;
}

export function uploadVideo(file) {
  const body = new FormData();
  body.append('file', file.type === 'video/mp4' ? file : file.slice(0, file.size, 'video/mp4'), file.name);
  return request('/videos/upload', { method: 'POST', body });
}

export function getStatus(id) {
  return request('/videos/' + id + '/status');
}

export async function startAnalysis(id, handedness) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      return await request('/videos/' + id + '/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ handedness }),
      });
    } catch (error) {
      if (error.status === 409) return getStatus(id);
      if (error.status !== 429 || attempt === 2) throw error;
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
  }
}

export function getSummary(id) {
  return request('/videos/' + id + '/results/summary');
}
