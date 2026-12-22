import React, { useEffect, useState } from 'react';
import { Lock, Loader2 } from 'lucide-react';
import { useAuthStore } from '../../../store/authStore';

export const AuthGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, login, register, isLoading, error, clearError } = useAuthStore();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');

  // Clear credentials from component state and return to login mode on auth transition (e.g. sign out).
  useEffect(() => {
    if (!user) {
      setMode('login');
      setPassword('');
      setDisplayName('');
    } else {
      setPassword('');
    }
  }, [user]);

  if (user) return <>{children}</>;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register(email, displayName, password);
      }
    } catch {
      // error already stored in authStore
    }
  };

  return (
    <div className="flex h-full w-full items-center justify-center bg-slate-50/60 p-6">
      <div className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-200 bg-blue-50 text-blue-700">
            <Lock className="h-4.5 w-4.5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-slate-900">
              {mode === 'login' ? 'Sign in to SynDatax' : 'Create Researcher Account'}
            </h1>
            <p className="text-[11px] text-slate-500">
              Authenticated identity is required for project access, provenance &amp; audit logs.
            </p>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3 text-xs">
          {mode === 'register' && (
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Full Name</label>
              <input
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Dr. Jane Researcher"
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-slate-800"
              />
            </div>
          )}
          <div>
            <label className="mb-1 block font-semibold text-slate-700">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="researcher@lab.org"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-slate-800"
            />
          </div>
          <div>
            <label className="mb-1 block font-semibold text-slate-700">Password</label>
            <input
              type="password"
              required
              minLength={mode === 'register' ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter password'}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-slate-800"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="flex w-full items-center justify-center gap-1.5 rounded-md bg-blue-700 py-2 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
          >
            {isLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        <div className="mt-4 border-t border-slate-100 pt-3 text-center text-xs text-slate-600">
          {mode === 'login' ? (
            <>
              New researcher?{' '}
              <button
                type="button"
                onClick={() => { clearError(); setMode('register'); }}
                className="font-semibold text-blue-700 hover:underline"
              >
                Create account
              </button>
            </>
          ) : (
            <>
              Already have an account?{' '}
              <button
                type="button"
                onClick={() => { clearError(); setMode('login'); }}
                className="font-semibold text-blue-700 hover:underline"
              >
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
