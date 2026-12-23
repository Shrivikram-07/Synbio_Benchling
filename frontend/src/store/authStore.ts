import { create } from 'zustand';
import { apiUrl } from '../services/apiBase';

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  is_admin?: boolean;
  created_at?: string | null;
}

const TOKEN_KEY = 'syndatax_access_token';

interface AuthState {
  token: string | null;
  user: AuthUser | null;
  isLoading: boolean;
  error: string | null;

  hydrate: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, displayName: string, password: string) => Promise<void>;
  logout: () => void;
  clearError: () => void;
}

async function parseErr(res: Response, fallback: string): Promise<string> {
  const body = await res.json().catch(() => null);
  return typeof body?.detail === 'string' ? body.detail : fallback;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  token: typeof window !== 'undefined' ? window.localStorage.getItem(TOKEN_KEY) : null,
  user: null,
  isLoading: false,
  error: null,

  hydrate: async () => {
    const token = get().token;
    if (!token) return;
    set({ isLoading: true });
    try {
      const res = await fetch(apiUrl('/api/auth/me'), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) {
        window.localStorage.removeItem(TOKEN_KEY);
        set({ token: null, user: null, isLoading: false });
        return;
      }
      const user = (await res.json()) as AuthUser;
      set({ user, isLoading: false });
    } catch {
      set({ isLoading: false });
    }
  },

  login: async (email, password) => {
    set({ isLoading: true, error: null });
    try {
      const res = await fetch(apiUrl('/api/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) throw new Error(await parseErr(res, 'Sign in failed'));
      const data = await res.json();
      window.localStorage.setItem(TOKEN_KEY, data.access_token);
      set({ token: data.access_token, user: data.user, isLoading: false });
    } catch (e) {
      set({ isLoading: false, error: e instanceof Error ? e.message : 'Sign in failed' });
      throw e;
    }
  },

  register: async (email, displayName, password) => {
    set({ isLoading: true, error: null });
    try {
      const res = await fetch(apiUrl('/api/auth/register'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, display_name: displayName, password }),
      });
      if (!res.ok) throw new Error(await parseErr(res, 'Registration failed'));
      const data = await res.json();
      window.localStorage.setItem(TOKEN_KEY, data.access_token);
      set({ token: data.access_token, user: data.user, isLoading: false });
    } catch (e) {
      set({ isLoading: false, error: e instanceof Error ? e.message : 'Registration failed' });
      throw e;
    }
  },

  logout: () => {
    const token = get().token;
    if (token) {
      fetch(apiUrl('/api/auth/logout'), {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {});
    }
    if (typeof window !== 'undefined') window.localStorage.removeItem(TOKEN_KEY);
    set({ token: null, user: null, error: null });
  },

  clearError: () => set({ error: null }),
}));
