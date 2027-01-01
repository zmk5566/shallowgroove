import {mkdir, readFile, rename, unlink, writeFile} from 'node:fs/promises';
import {dirname} from 'node:path';
import {randomBytes} from 'node:crypto';

const MCP_PROTOCOL_VERSION = '2025-03-26';

/**
 * Normalize a user-supplied remote audio MCP server URL.
 * - Accepts `http://` or `https://` URLs.
 * - Rejects embedded credentials (`user:pass@host`) and non-HTTP schemes.
 * - Strips trailing slashes; preserves explicit paths such as `/mcp` or `/api/mcp`.
 */
export function normalizeComputeUrl(raw) {
  const trimmed = String(raw ?? '').trim();
  if (!trimmed) return '';
  let parsed;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error('Invalid remote server URL; expected http://host:port or https://domain/mcp');
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Remote server URL must use http:// or https://');
  }
  if (parsed.username || parsed.password) {
    throw new Error('Do not put credentials in the URL; enter the Bearer token in the token field.');
  }
  const pathname = parsed.pathname.replace(/\/+$/, '');
  return `${parsed.origin}${pathname}`;
}

/**
 * Derive the Streamable HTTP MCP endpoint URL and companion binary artifact base URL
 * from a normalized server URL.
 * - `http://host:8790`      -> mcpUrl: `http://host:8790/mcp`, artifactBaseUrl: `http://host:8790`
 * - `http://host:8790/mcp`  -> mcpUrl: `http://host:8790/mcp`, artifactBaseUrl: `http://host:8790`
 * - `https://a.example/x/y` -> mcpUrl: `https://a.example/x/y` (explicit non-root path kept if probed),
 *                              defaultMcpUrl: `https://a.example/x/y/mcp`
 */
export function deriveRemoteEndpoints(rawUrl) {
  const normalized = normalizeComputeUrl(rawUrl);
  if (!normalized) return {url: '', mcpUrl: '', artifactBaseUrl: ''};
  const parsed = new URL(normalized);
  const pathname = parsed.pathname.replace(/\/+$/, '');
  if (!pathname) {
    return {
      url: normalized,
      mcpUrl: `${normalized}/mcp`,
      artifactBaseUrl: normalized,
    };
  }
  if (/\/mcp$/i.test(pathname)) {
    const basePath = pathname.slice(0, -4).replace(/\/+$/, '');
    return {
      url: normalized,
      mcpUrl: normalized,
      artifactBaseUrl: `${parsed.origin}${basePath}`,
    };
  }
  return {
    url: normalized,
    mcpUrl: normalized,
    artifactBaseUrl: normalized,
  };
}

/**
 * Parse a JSON-RPC payload from either `application/json` or `text/event-stream` (SSE).
 */
async function parseMcpResponse(response) {
  const contentType = (response.headers.get('content-type') || '').toLowerCase();
  const text = await response.text();
  if (contentType.includes('text/event-stream')) {
    const messages = [];
    let dataLines = [];
    for (const line of text.split(/\r?\n/)) {
      if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart());
      } else if (line.trim() === '' && dataLines.length) {
        const joined = dataLines.join('\n').trim();
        dataLines = [];
        if (joined && joined !== '[DONE]') {
          try {
            messages.push(JSON.parse(joined));
          } catch {
            // Skip non-JSON SSE comments/keepalives
          }
        }
      }
    }
    if (dataLines.length) {
      const joined = dataLines.join('\n').trim();
      if (joined && joined !== '[DONE]') {
        try {
          messages.push(JSON.parse(joined));
        } catch {
          // Ignore trailing non-JSON SSE fragment
        }
      }
    }
    if (!messages.length) {
      throw new Error('MCP SSE response did not contain a JSON-RPC payload.');
    }
    return messages[messages.length - 1];
  }
  if (!text.trim()) return null;
  try {
    return JSON.parse(text);
  } catch {
    throw new Error('Endpoint did not return valid MCP JSON-RPC output.');
  }
}

async function probeMcpEndpoint({mcpUrl, token, fetchImpl, signal}) {
  const baseHeaders = {
    'Content-Type': 'application/json',
    Accept: 'application/json, text/event-stream',
    ...(token ? {Authorization: `Bearer ${token}`} : {}),
  };

  const initRes = await fetchImpl(mcpUrl, {
    method: 'POST',
    headers: baseHeaders,
    body: JSON.stringify({
      jsonrpc: '2.0',
      id: 1,
      method: 'initialize',
      params: {
        protocolVersion: MCP_PROTOCOL_VERSION,
        capabilities: {},
        clientInfo: {name: 'shallowgroove', version: '1.0.0'},
      },
    }),
    signal,
  });

  if (initRes.status === 401 || initRes.status === 403) {
    return {
      ok: false,
      reason: 'auth',
      status: initRes.status,
      mcpUrl,
      error: `Access token rejected by remote MCP server (HTTP ${initRes.status}). Check your Bearer token.`,
    };
  }
  if (!initRes.ok) {
    return {
      ok: false,
      reason: 'network',
      status: initRes.status,
      mcpUrl,
      error: `MCP initialize failed (HTTP ${initRes.status})`,
    };
  }

  let initPayload;
  try {
    initPayload = await parseMcpResponse(initRes);
  } catch (err) {
    return {ok: false, reason: 'invalid', mcpUrl, error: String(err?.message || err)};
  }
  if (!initPayload || initPayload.error || !initPayload.result?.protocolVersion) {
    const rpcMsg = initPayload?.error?.message || 'Endpoint responded, but does not look like a Streamable HTTP MCP server.';
    return {ok: false, reason: 'invalid', mcpUrl, error: rpcMsg};
  }

  const sessionId = initRes.headers.get('mcp-session-id') || '';
  const sessionHeaders = {
    ...baseHeaders,
    ...(sessionId ? {'Mcp-Session-Id': sessionId} : {}),
  };

  try {
    // Best-effort initialized notification per MCP spec
    await fetchImpl(mcpUrl, {
      method: 'POST',
      headers: sessionHeaders,
      body: JSON.stringify({jsonrpc: '2.0', method: 'notifications/initialized'}),
      signal,
    }).catch(() => {});

    // Discover available tools when server advertises tools capability
    let toolCount = 0;
    let toolNames = [];
    if (initPayload.result?.capabilities?.tools !== undefined) {
      const listRes = await fetchImpl(mcpUrl, {
        method: 'POST',
        headers: sessionHeaders,
        body: JSON.stringify({jsonrpc: '2.0', id: 2, method: 'tools/list', params: {}}),
        signal,
      });
      if (listRes.status === 401 || listRes.status === 403) {
        return {
          ok: false,
          reason: 'auth',
          status: listRes.status,
          mcpUrl,
          error: `Access token rejected during tool discovery (HTTP ${listRes.status}).`,
        };
      }
      if (!listRes.ok) {
        return {
          ok: false,
          reason: 'network',
          status: listRes.status,
          mcpUrl,
          error: `MCP tools/list failed (HTTP ${listRes.status})`,
        };
      }
      const listPayload = await parseMcpResponse(listRes);
      if (listPayload?.error) {
        return {ok: false, reason: 'invalid', mcpUrl, error: listPayload.error.message || 'MCP tools/list returned an error'};
      }
      const tools = Array.isArray(listPayload?.result?.tools) ? listPayload.result.tools : [];
      toolCount = tools.length;
      toolNames = tools.slice(0, 64).map(t => String(t?.name ?? '')).filter(Boolean);
    }

    const info = initPayload.result.serverInfo ?? {};
    return {
      ok: true,
      mcpUrl,
      protocolVersion: String(initPayload.result.protocolVersion),
      serverName: typeof info.name === 'string' && info.name ? info.name : 'remote-mcp',
      serverVersion: typeof info.version === 'string' ? info.version : '',
      toolCount,
      toolNames,
    };
  } finally {
    if (sessionId) {
      await fetchImpl(mcpUrl, {
        method: 'DELETE',
        headers: {
          ...(token ? {Authorization: `Bearer ${token}`} : {}),
          'Mcp-Session-Id': sessionId,
        },
        signal,
      }).catch(() => {});
    }
  }
}

export function createComputeConfigStore(filePath, baseEnv = {}) {
  let revision = 0;

  async function readSaved() {
    try {
      const raw = await readFile(filePath, 'utf8');
      const data = JSON.parse(raw);
      if (data && typeof data.url === 'string' && data.url.trim()) {
        const endpoints = deriveRemoteEndpoints(data.url);
        return {
          ...endpoints,
          token: typeof data.token === 'string' ? data.token.trim() : '',
          updatedAt: Number(data.updatedAt || 0),
        };
      }
    } catch (err) {
      if (err?.code !== 'ENOENT') {
        // Ignore corrupted config safely and fall back to environment variables
      }
    }
    return null;
  }

  function envConfig() {
    const rawUrl = (
      baseEnv.SHALLOWGROOVE_COMPUTE_URL ??
      process.env.SHALLOWGROOVE_COMPUTE_URL ??
      ''
    ).trim();
    const token = (
      baseEnv.SHALLOWGROOVE_COMPUTE_TOKEN ??
      process.env.SHALLOWGROOVE_COMPUTE_TOKEN ??
      ''
    ).trim();
    if (!rawUrl) return {url: '', mcpUrl: '', artifactBaseUrl: '', token: '', source: 'none'};
    try {
      return {...deriveRemoteEndpoints(rawUrl), token, source: 'environment'};
    } catch {
      return {url: '', mcpUrl: '', artifactBaseUrl: '', token: '', source: 'none'};
    }
  }

  async function resolve() {
    const saved = await readSaved();
    if (saved && saved.url) {
      return {
        url: saved.url,
        mcpUrl: saved.mcpUrl,
        artifactBaseUrl: saved.artifactBaseUrl,
        token: saved.token,
        hasToken: Boolean(saved.token),
        source: 'user',
        revision,
      };
    }
    const env = envConfig();
    return {
      url: env.url,
      mcpUrl: env.mcpUrl,
      artifactBaseUrl: env.artifactBaseUrl,
      token: env.token,
      hasToken: Boolean(env.token),
      source: env.source,
      revision,
    };
  }

  async function save({url, token, keepExistingToken = false} = {}) {
    const trimmed = url == null ? '' : String(url).trim();
    if (!trimmed) {
      try {
        await unlink(filePath);
      } catch (err) {
        if (err?.code !== 'ENOENT') throw err;
      }
      revision += 1;
      return resolve();
    }
    const endpoints = deriveRemoteEndpoints(trimmed);
    const current = await resolve();
    const nextToken = keepExistingToken
      ? current.token
      : token == null
        ? ''
        : String(token).trim();

    await mkdir(dirname(filePath), {recursive: true});
    const tmp = `${filePath}.tmp.${randomBytes(6).toString('hex')}`;
    const payload = JSON.stringify({url: endpoints.mcpUrl, token: nextToken, updatedAt: Date.now()}, null, 2);
    await writeFile(tmp, payload, {encoding: 'utf8', mode: 0o600});
    await rename(tmp, filePath);
    revision += 1;
    return resolve();
  }

  async function testConnection({url, token, useSavedToken = false, fetchImpl = globalThis.fetch, timeoutMs = 10_000} = {}) {
    const current = await resolve();
    const targetRaw = url != null && String(url).trim() ? String(url) : current.url;
    if (!targetRaw) {
      return {ok: false, reason: 'invalid', error: 'Enter a remote MCP server URL (e.g. https://audio.example.com/mcp).'};
    }
    let endpoints;
    try {
      endpoints = deriveRemoteEndpoints(targetRaw);
    } catch (err) {
      return {ok: false, reason: 'invalid', error: String(err.message || err)};
    }

    const effectiveToken = useSavedToken
      ? current.token
      : token != null
        ? String(token).trim()
        : '';

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      // Candidate MCP URLs: if user supplied a custom non-/mcp path, try `/mcp` suffix fallback on 404/405.
      const candidates = [endpoints.mcpUrl];
      if (!/\/mcp$/i.test(endpoints.mcpUrl)) {
        candidates.push(`${endpoints.mcpUrl}/mcp`);
      }
      let lastFailure = null;
      for (const candidateUrl of candidates) {
        const result = await probeMcpEndpoint({
          mcpUrl: candidateUrl,
          token: effectiveToken,
          fetchImpl,
          signal: controller.signal,
        });
        if (result.ok) {
          return {
            ...result,
            normalizedUrl: result.mcpUrl,
            artifactBaseUrl: deriveRemoteEndpoints(result.mcpUrl).artifactBaseUrl,
          };
        }
        lastFailure = result;
        if (result.reason === 'auth') return result;
        if (result.status !== 404 && result.status !== 405) break;
      }
      return lastFailure ?? {ok: false, reason: 'network', error: 'Could not reach remote MCP server.'};
    } catch (err) {
      const msg = err?.name === 'AbortError' ? `Connection timed out after ${timeoutMs / 1000}s` : String(err?.message || err);
      return {ok: false, reason: 'network', normalizedUrl: endpoints.mcpUrl, error: msg};
    } finally {
      clearTimeout(timer);
    }
  }

  return {
    filePath,
    resolve,
    save,
    testConnection,
    getRevision: () => revision,
  };
}
