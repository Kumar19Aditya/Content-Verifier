/** Error thrown for any non-OK API response, carrying the backend's error shape. */
export class ApiError extends Error {
  constructor({ status, code, message, details = null, requestId = null }) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
export const CSRF_COOKIE = 'ha_csrf';

export function readCookie(name) {
  const prefix = `${name}=`;
  for (const part of document.cookie.split(';')) {
    const item = part.trim();
    if (item.startsWith(prefix)) return decodeURIComponent(item.slice(prefix.length));
  }
  return null;
}

async function parseBody(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { raw: text };
  }
}

/**
 * Fetch JSON from the backend (same origin, proxied by Vite in development).
 * State-changing requests carry the CSRF token from the `ha_csrf` cookie.
 * `acceptStatuses` lists non-2xx statuses whose body is still a valid result,
 * such as 503 from the readiness check.
 */
export async function apiFetch(path, { method = 'GET', body, acceptStatuses = [], signal } = {}) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (UNSAFE_METHODS.has(method)) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }
  let response;
  try {
    response = await fetch(path, {
      method,
      signal,
      credentials: 'same-origin',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (cause) {
    if (cause?.name === 'AbortError') throw cause;
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: 'Cannot reach the backend. Is it running?',
    });
  }
  const data = await parseBody(response);
  if (response.ok || acceptStatuses.includes(response.status)) return data;
  const err = data?.error ?? {};
  throw new ApiError({
    status: response.status,
    code: err.code ?? 'http_error',
    message: err.message ?? `Request failed with status ${response.status}.`,
    details: err.details ?? null,
    requestId: err.request_id ?? response.headers.get('x-request-id'),
  });
}

export function fetchReadiness({ signal } = {}) {
  return apiFetch('/health/ready', { acceptStatuses: [503], signal });
}

/** The signed-in user, or null when not signed in. */
export async function fetchMe({ signal } = {}) {
  try {
    const data = await apiFetch('/api/auth/me', { signal });
    return data.user;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export async function login(email, password) {
  const data = await apiFetch('/api/auth/login', { method: 'POST', body: { email, password } });
  return data.user;
}

export function logout() {
  return apiFetch('/api/auth/logout', { method: 'POST' });
}

export function fetchAuditEvents({ beforeSeq = null, action = '', limit = 50, signal } = {}) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (beforeSeq) params.set('before_seq', String(beforeSeq));
  if (action) params.set('action', action);
  return apiFetch(`/api/audit?${params}`, { signal });
}

export function verifyAudit() {
  return apiFetch('/api/audit/verify');
}

export function fetchProducts({ signal } = {}) {
  return apiFetch('/api/products', { signal });
}

export function createProduct({ name, description }) {
  return apiFetch('/api/products', { method: 'POST', body: { name, description } });
}

export function fetchDocumentTypes({ signal } = {}) {
  return apiFetch('/api/documents/types', { signal });
}

export function fetchDocuments({ productId = '', currentOnly = false, signal } = {}) {
  const params = new URLSearchParams();
  if (productId) params.set('product_id', productId);
  if (currentOnly) params.set('current_only', 'true');
  return apiFetch(`/api/documents?${params}`, { signal });
}

export function fetchDocument(id, { signal } = {}) {
  return apiFetch(`/api/documents/${encodeURIComponent(id)}`, { signal });
}

export function fetchChunks(id, { signal } = {}) {
  return apiFetch(`/api/documents/${encodeURIComponent(id)}/chunks`, { signal });
}

export function reprocessDocument(id, reason) {
  return apiFetch(`/api/documents/${encodeURIComponent(id)}/reprocess`, {
    method: 'POST',
    body: { reason },
  });
}

/** Multipart upload (no JSON body), with the CSRF header like other changes. */
export async function uploadDocument({ file, productId, docType, title }) {
  const form = new FormData();
  form.append('file', file);
  form.append('product_id', productId);
  form.append('doc_type', docType);
  if (title) form.append('title', title);
  const headers = {};
  const csrf = readCookie(CSRF_COOKIE);
  if (csrf) headers['X-CSRF-Token'] = csrf;
  let response;
  try {
    response = await fetch('/api/documents', {
      method: 'POST',
      body: form,
      headers,
      credentials: 'same-origin',
    });
  } catch {
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: 'Cannot reach the backend. Is it running?',
    });
  }
  const data = await parseBody(response);
  if (response.ok) return data;
  const err = data?.error ?? {};
  throw new ApiError({
    status: response.status,
    code: err.code ?? 'http_error',
    message: err.message ?? `Upload failed with status ${response.status}.`,
    details: err.details ?? null,
    requestId: err.request_id ?? null,
  });
}

export function fetchLlmUsage({ signal } = {}) {
  return apiFetch('/api/llm/usage', { signal });
}
