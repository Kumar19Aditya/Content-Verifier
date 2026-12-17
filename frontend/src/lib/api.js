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
 * `acceptStatuses` lists non-2xx statuses whose body is still a valid result,
 * such as 503 from the readiness check.
 */
export async function apiFetch(path, { method = 'GET', body, acceptStatuses = [], signal } = {}) {
  let response;
  try {
    response = await fetch(path, {
      method,
      signal,
      credentials: 'same-origin',
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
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
