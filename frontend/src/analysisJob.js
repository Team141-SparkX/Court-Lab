import { getStatus, getSummary, isFinished, startAnalysis } from './api.js';

const storageKey = 'courtlab.pendingAnalysis';

export function readPendingAnalysis() {
  try {
    const job = JSON.parse(localStorage.getItem(storageKey));
    if (/^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(job?.id)
      && ['left', 'right'].includes(job.hand) && typeof job.name === 'string') return job;
  } catch {
    // The current tab can still analyze a video when storage is unavailable.
  }
  return null;
}

export function savePendingAnalysis(job) {
  try {
    if (job) localStorage.setItem(storageKey, JSON.stringify(job));
    else localStorage.removeItem(storageKey);
    return true;
  } catch {
    return false;
  }
}

function wait(milliseconds, signal) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', cancel);
      resolve();
    }, milliseconds);
    function cancel() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    signal.addEventListener('abort', cancel, { once: true });
  });
}

export async function reviewAnalysis(job, signal, update, { retry = false, pollMs = 750, timeoutMs = 3 * 60_000 } = {}) {
  const deadline = AbortSignal.timeout(timeoutMs);
  const polling = AbortSignal.any([signal, deadline]);

  async function read(operation) {
    for (let attempt = 0; ; attempt++) {
      try {
        return await operation(job.id, polling);
      } catch (error) {
        polling.throwIfAborted();
        if (!(error.temporary || [429, 502, 503, 504].includes(error.status)) || attempt >= 3) throw error;
        update({ message: 'Connection interrupted. Reconnecting…' });
        await wait(1500 * (attempt + 1), polling);
      }
    }
  }

  try {
    let status = await read(getStatus);
    let canRetry = retry;
    let busyRetries = 0;
    let stale = false;
    while (true) {
      if (isFinished(status.status) && !stale) {
        update({ message: 'Opening your review…', progress: 100 });
        try {
          return await read(getSummary);
        } catch (error) {
          if (error.status !== 409) throw error;
          if (!canRetry) throw new Error(error.message + ' Select Retry analysis to check again.');
          status = await read(getStatus);
          // Another tab may already have started an analysis of the updated inputs.
          stale = isFinished(status.status);
          continue;
        }
      }
      if (status.status === 'uploaded' || (canRetry && (status.status === 'failed' || stale))) {
        try {
          status = await startAnalysis(job.id, job.hand, polling);
          canRetry = false;
          stale = false;
        } catch (error) {
          polling.throwIfAborted();
          if (error.status === 409) {
            canRetry = false;
            stale = false;
          } else if (error.status === 429 && busyRetries < 3) {
            busyRetries++;
            update({ message: 'The server is busy. Waiting for an analysis slot…' });
            await wait(1500, polling);
          } else {
            throw error;
          }
          status = await read(getStatus);
          stale = stale && isFinished(status.status);
          if (error.status === 409 && status.status === 'uploaded') {
            throw new Error('Another request is starting this analysis. Select Retry analysis to resume.');
          }
        }
        continue;
      }
      if (status.status !== 'queued' && status.status !== 'processing') {
        throw new Error(status.message || 'Analysis could not read this recording. Try again.');
      }
      canRetry = false;
      update(status);
      await wait(pollMs, polling);
      status = await read(getStatus);
    }
  } catch (error) {
    signal.throwIfAborted();
    if (deadline.aborted) throw new Error('Analysis is taking longer than expected. Select Retry analysis to resume checking.');
    throw error;
  }
}
