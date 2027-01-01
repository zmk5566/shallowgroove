import test from 'node:test';
import assert from 'node:assert/strict';
import {
  downloadRemoteArtifact,
  isValidArtifactId,
  uploadRemoteAudioBuffer,
} from '../server/remote-audio.mjs';

test('isValidArtifactId accepts safe artifact IDs and rejects traversal or invalid input', () => {
  assert.equal(isValidArtifactId('clip_1234.wav'), true);
  assert.equal(isValidArtifactId('mix-stem-01.mid'), true);
  assert.equal(isValidArtifactId('../etc/passwd'), false);
  assert.equal(isValidArtifactId('foo..bar.wav'), false);
  assert.equal(isValidArtifactId('dir/file.wav'), false);
  assert.equal(isValidArtifactId('a'), false);
  assert.equal(isValidArtifactId(''), false);
});

test('uploadRemoteAudioBuffer posts multipart audio with Bearer auth and rejects non-JSON 2xx', async () => {
  let seenAuth = '';
  let seenUrl = '';
  const okRes = await uploadRemoteAudioBuffer({
    artifactBaseUrl: 'https://audio.example.com/',
    token: 'tok-123',
    buffer: Buffer.from('RIFFdemo'),
    filename: 'my track!.wav',
    fetchImpl: async (url, init) => {
      seenUrl = String(url);
      seenAuth = init?.headers?.Authorization ?? '';
      assert.ok(init?.body instanceof FormData);
      return new Response(JSON.stringify({artifact_id: 'up_001.wav'}), {
        status: 200,
        headers: {'Content-Type': 'application/json'},
      });
    },
  });
  assert.equal(seenUrl, 'https://audio.example.com/v1/upload');
  assert.equal(seenAuth, 'Bearer tok-123');
  assert.equal(okRes.artifact_id, 'up_001.wav');

  await assert.rejects(
    () =>
      uploadRemoteAudioBuffer({
        artifactBaseUrl: 'https://audio.example.com',
        buffer: Buffer.from('RIFFdemo'),
        fetchImpl: async () => new Response('<html>oops</html>', {status: 200, headers: {'Content-Type': 'text/html'}}),
      }),
    /non-JSON/i,
  );
});

test('downloadRemoteArtifact fetches bytes with Bearer auth and rejects unsafe artifact IDs', async () => {
  const bytes = await downloadRemoteArtifact({
    artifactBaseUrl: 'https://audio.example.com',
    token: 'tok-456',
    artifactId: 'out_001.wav',
    fetchImpl: async (url, init) => {
      assert.equal(String(url), 'https://audio.example.com/v1/artifacts/out_001.wav');
      assert.equal(init?.headers?.Authorization, 'Bearer tok-456');
      return new Response(Uint8Array.from([1, 2, 3, 4]), {status: 200});
    },
  });
  assert.deepEqual([...bytes], [1, 2, 3, 4]);

  await assert.rejects(
    () =>
      downloadRemoteArtifact({
        artifactBaseUrl: 'https://audio.example.com',
        artifactId: '../secret',
        fetchImpl: async () => new Response('nope', {status: 200}),
      }),
    /Invalid artifact ID/i,
  );
});
