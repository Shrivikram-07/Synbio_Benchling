import { useAuthStore } from '../store/authStore';

/**
 * Authenticated fetch wrapper that attaches the active JWT Bearer token
 * and clears expired sessions on HTTP 401.
 */
export async function authFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const token = useAuthStore.getState().token;
  const headers = new Headers(init.headers || undefined);
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const res = await fetch(input, { ...init, headers });
  if (res.status === 401 && token) {
    useAuthStore.getState().logout();
  }
  return res;
}

/**
 * Trigger a browser download from an authenticated API endpoint using a Blob URL
 * (avoids passing JWTs in query strings or using unauthenticated window.open).
 */
export async function downloadAuthenticatedFile(url: string, fallbackFilename: string): Promise<void> {
  const res = await authFetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => null);
    throw new Error(err?.detail || 'Download failed');
  }
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match?.[1] || fallbackFilename;
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}
