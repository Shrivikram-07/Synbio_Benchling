/**
 * Centralized API URL resolver for SynDatax.
 *
 * - In local development (VITE_API_URL unset), returns relative paths so the Vite dev proxy handles `/api`.
 * - In production (e.g. Vercel -> Railway), set VITE_API_URL to the backend HTTPS origin (no trailing slash).
 */
const rawApiOrigin = (import.meta.env.VITE_API_URL ?? '').trim().replace(/\/+$/, '');

export const API_ORIGIN = rawApiOrigin;

export function apiUrl(path: string): string {
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return rawApiOrigin ? `${rawApiOrigin}${normalized}` : normalized;
}
