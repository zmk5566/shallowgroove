/**
 * Minimal generic binary audio transfer helper for companion HTTP artifact endpoints
 * alongside a remote Streamable HTTP audio MCP server.
 *
 * Keeps Bearer credentials strictly on the local Node server process so the browser
 * never receives remote auth tokens.
 */

const SAFE_ARTIFACT_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{2,120}$/;

export function isValidArtifactId(artifactId) {
  return typeof artifactId === 'string' && SAFE_ARTIFACT_ID.test(artifactId) && !artifactId.includes('..');
}

function authHeaders(token) {
  return token ? {Authorization: `Bearer ${token}`} : {};
}

function combinedSignal(timeoutMs, externalSignal) {
  const timeoutSignal = AbortSignal.timeout(timeoutMs);
  return externalSignal ? AbortSignal.any([externalSignal, timeoutSignal]) : timeoutSignal;
}

/**
 * Upload raw audio bytes to `<artifactBaseUrl>/v1/upload` via multipart/form-data.
 */
export async function uploadRemoteAudioBuffer({
  artifactBaseUrl,
  token = '',
  buffer,
  filename = 'attached.wav',
  mimeType = 'audio/wav',
  timeoutMs = 120_000,
  signal,
  fetchImpl = globalThis.fetch,
}) {
  if (!artifactBaseUrl) {
    throw new Error('Remote audio server URL is not configured.');
  }
  const safeName = String(filename || 'attached.wav').replace(/[^A-Za-z0-9._-]/g, '_').slice(0, 100) || 'attached.wav';
  const form = new FormData();
  form.append('file', new Blob([buffer], {type: mimeType}), safeName);

  const response = await fetchImpl(`${artifactBaseUrl.replace(/\/+$/, '')}/v1/upload`, {
    method: 'POST',
    headers: authHeaders(token),
    body: form,
    signal: combinedSignal(timeoutMs, signal),
  });

  const contentType = (response.headers.get('content-type') || '').toLowerCase();
  const rawText = await response.text();
  if (!response.ok) {
    throw new Error(`Remote audio upload failed (HTTP ${response.status}): ${rawText.slice(0, 300)}`);
  }
  if (!contentType.includes('application/json')) {
    throw new Error('Remote audio upload returned non-JSON response.');
  }
  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch {
    throw new Error('Remote audio upload returned invalid JSON.');
  }
  if (!parsed || typeof parsed !== 'object') {
    throw new Error('Remote audio upload returned an unexpected payload.');
  }
  return parsed;
}

/**
 * Download an audio or MIDI artifact from `<artifactBaseUrl>/v1/artifacts/<artifactId>`.
 */
export async function downloadRemoteArtifact({
  artifactBaseUrl,
  token = '',
  artifactId,
  timeoutMs = 120_000,
  signal,
  fetchImpl = globalThis.fetch,
}) {
  if (!artifactBaseUrl) {
    throw new Error('Remote audio server URL is not configured.');
  }
  if (!isValidArtifactId(artifactId)) {
    throw new Error('Invalid artifact ID');
  }
  const response = await fetchImpl(
    `${artifactBaseUrl.replace(/\/+$/, '')}/v1/artifacts/${encodeURIComponent(artifactId)}`,
    {
      method: 'GET',
      headers: authHeaders(token),
      signal: combinedSignal(timeoutMs, signal),
    },
  );
  if (!response.ok) {
    const snippet = await response.text().catch(() => '');
    throw new Error(`Remote artifact fetch failed (HTTP ${response.status}): ${snippet.slice(0, 300)}`);
  }
  return Buffer.from(await response.arrayBuffer());
}
