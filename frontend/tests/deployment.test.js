import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveOrigin, videoUrl, getSummary } from '../src/api.js';

test('production follows the page origin and separate API hosting takes precedence', () => {
  const site = 'https://courtlab.example';
  assert.equal(resolveOrigin('', true, site), site);
  assert.equal(resolveOrigin('https://api.example/', true, site), 'https://api.example');
  assert.equal(resolveOrigin('', false, site), 'http://127.0.0.1:8000');
  for (const mode of ['original', 'overlay']) {
    const path = '/api/v1/videos/123/' + mode;
    assert.equal(videoUrl(path), 'http://127.0.0.1:8000' + path);
  }
});

test('missing reviews explain expiry and how to recover', async t => {
  t.mock.method(globalThis, 'fetch', async () => Response.json({}, {status: 404}));
  await assert.rejects(getSummary('expired'), /expired.*Upload/);
});
