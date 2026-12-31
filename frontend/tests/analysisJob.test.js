import test from 'node:test';
import assert from 'node:assert/strict';
import { readPendingAnalysis, reviewAnalysis, savePendingAnalysis } from '../src/analysisJob.js';

const id = '123e4567-e89b-12d3-a456-426614174000';
const job = { id, hand: 'left', name: 'forehand.mp4' };

function mockApi(t, responses) {
  const steps = [...responses];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    const [method, route, body, code = 200] = steps.shift() ?? [];
    assert.equal(options.method ?? 'GET', method);
    assert.equal(new URL(url).pathname, '/api/v1/videos/' + id + '/' + route);
    if (method === 'POST') assert.deepEqual(JSON.parse(options.body), { handedness: 'left' });
    if (body instanceof Error) throw body;
    return Response.json(body, { status: code });
  });
  t.after(() => assert.deepEqual(steps, []));
}

function status(state) {
  return { video_id: id, handedness: state === 'uploaded' ? null : 'left', status: state,
    progress: state === 'processing' ? 35 : 0, current_stage: state, message: state };
}

test('persists the upload ID and handedness without touching completed history', (t) => {
  const values = new Map([['courtlab.sessions', '[]']]);
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
      removeItem: (key) => values.delete(key),
    },
  });
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'localStorage', original);
    else delete globalThis.localStorage;
  });
  assert.equal(savePendingAnalysis(job), true);
  assert.deepEqual(readPendingAnalysis(), job);
  savePendingAnalysis(null);
  assert.equal(readPendingAnalysis(), null);
  assert.equal(localStorage.getItem('courtlab.sessions'), '[]');

});

test('checks status, queues an uploaded recording once, and opens the completed review', async (t) => {
  const summary = { video_id: id, handedness: 'left', status: 'completed' };
  mockApi(t, [['GET', 'status', status('uploaded')], ['POST', 'analyze', status('queued'), 202],
    ['GET', 'status', status('processing')], ['GET', 'status', status('completed')], ['GET', 'results/summary', summary]]);
  const messages = [];
  const result = await reviewAnalysis(job, new AbortController().signal, (state) => messages.push(state.status), { pollMs: 1 });
  assert.deepEqual(result, summary);
  assert.deepEqual(messages.slice(0, 2), ['queued', 'processing']);
});

test('resumes a pending analysis with no repeated analyze request and accepts partial results', async (t) => {
  const summary = { video_id: id, status: 'partial' };
  mockApi(t, [['GET', 'status', status('processing')], ['GET', 'status', status('partial')],
    ['GET', 'results/summary', summary]]);
  assert.deepEqual(await reviewAnalysis(job, new AbortController().signal, () => {}, { pollMs: 1 }), summary);
});

test('opens insufficient-data results from the existing upload', async (t) => {
  const summary = { video_id: id, status: 'insufficient_data' };
  mockApi(t, [['GET', 'status', status('insufficient_data')], ['GET', 'results/summary', summary]]);
  assert.deepEqual(await reviewAnalysis(job, new AbortController().signal, () => {}), summary);
});

test('shows the backend failure until an explicit retry', async (t) => {
  mockApi(t, [['GET', 'status', status('failed')], ['GET', 'status', status('failed')],
    ['POST', 'analyze', status('queued'), 202], ['GET', 'status', status('failed')]]);
  const signal = new AbortController().signal;
  await assert.rejects(reviewAnalysis(job, signal, () => {}), /failed/);
  await assert.rejects(reviewAnalysis(job, signal, () => {}, { retry: true, pollMs: 1 }), /failed/);
});

test('a conflict resumes polling when a separate request already queued the analysis', async (t) => {
  const summary = { video_id: id, status: 'completed' };
  mockApi(t, [['GET', 'status', status('uploaded')], ['POST', 'analyze', { detail: 'Analysis already running' }, 409],
    ['GET', 'status', status('queued')], ['GET', 'status', status('completed')], ['GET', 'results/summary', summary]]);
  assert.deepEqual(await reviewAnalysis(job, new AbortController().signal, () => {}, { pollMs: 1 }), summary);
});

test('rechecks status if connectivity is lost while requesting analysis', async (t) => {
  const summary = { video_id: id, status: 'completed' };
  mockApi(t, [['GET', 'status', status('uploaded')], ['POST', 'analyze', new TypeError('Connection reset')],
    ['GET', 'status', status('completed')], ['GET', 'results/summary', summary]]);
  const signal = new AbortController().signal;
  await assert.rejects(reviewAnalysis(job, signal, () => {}), /Could not reach/);
  assert.deepEqual(await reviewAnalysis(job, signal, () => {}, { retry: true }), summary);
});

test('recovers from a temporary status failure without an extra analyze request', async (t) => {
  const summary = { video_id: id, status: 'completed' };
  mockApi(t, [['GET', 'status', { detail: 'Unavailable' }, 503], ['GET', 'status', status('completed')],
    ['GET', 'results/summary', summary]]);
  const messages = [];
  assert.deepEqual(await reviewAnalysis(job, new AbortController().signal,
    (state) => messages.push(state.message)), summary);
  assert.match(messages[0], /Reconnecting/);
});

test('restarts a stale completed result only when the user retries and rechecks status first', async (t) => {
  const summary = { video_id: id, status: 'completed' };
  mockApi(t, [
    ['GET', 'status', status('completed')], ['GET', 'results/summary', { detail: 'Analysis inputs changed.' }, 409],
    ['GET', 'status', status('completed')], ['GET', 'results/summary', { detail: 'Analysis inputs changed.' }, 409],
    ['GET', 'status', status('completed')], ['POST', 'analyze', status('queued'), 202],
    ['GET', 'status', status('completed')], ['GET', 'results/summary', summary],
  ]);
  const signal = new AbortController().signal;
  await assert.rejects(reviewAnalysis(job, signal, () => {}), /Analysis inputs changed/);
  assert.deepEqual(await reviewAnalysis(job, signal, () => {}, { retry: true, pollMs: 1 }), summary);
});

test('propagates a missing upload as 404 so the form can clear it', async (t) => {
  mockApi(t, [['GET', 'status', { detail: 'Video not found.' }, 404]]);
  await assert.rejects(reviewAnalysis(job, new AbortController().signal, () => {}), { status: 404 });
});

test('cancels quickly and makes no extra status request when polling is aborted', async (t) => {
  mockApi(t, [['GET', 'status', status('queued')]]);
  const controller = new AbortController();
  await assert.rejects(reviewAnalysis(job, controller.signal, () => controller.abort()), { name: 'AbortError' });
});

test('times out a long-running analysis and leaves it resumable', async (t) => {
  mockApi(t, [['GET', 'status', status('queued')]]);
  await assert.rejects(reviewAnalysis(job, new AbortController().signal, () => {}, { timeoutMs: 20 }),
    /Retry analysis to resume/);
});
