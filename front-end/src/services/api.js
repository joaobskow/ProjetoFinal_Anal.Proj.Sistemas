const API_BASE_URL = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:3001/api' : '');

/** Fetch helper shared by the backend service methods. */
export async function apiRequest(path, options = {}) {
  if (!API_BASE_URL) {
    throw new Error('Backend ainda não configurado. Defina VITE_API_URL no arquivo .env.local.');
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  });

  if (!response.ok) {
    let message = `Falha na API (${response.status}).`;
    if (response.headers.get('content-type')?.includes('application/json')) {
      const payload = await response.json();
      if (typeof payload?.detail === 'string') message = payload.detail;
    }
    throw new Error(message);
  }
  if (response.status === 204) return null;
  return response.json();
}
