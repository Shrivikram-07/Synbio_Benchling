import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  Boxes,
  CheckCircle2,
  Clock,
  Database,
  Dna,
  Eye,
  EyeOff,
  GitMerge,
  Loader2,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useAuthStore } from '../../../store/authStore';

const PLATFORM_PILLARS = [
  { icon: Dna, title: 'DNA Studio', desc: 'Circular & linear plasmid maps, sequence editor, Primer3 PCR & pydna assembly.' },
  { icon: Database, title: 'Biological Registry', desc: 'Stable construct IDs, canonical sequence links & cycle-guarded lineage.' },
  { icon: BookOpen, title: 'ELN & Protocols', desc: 'Versioned SOPs, immutable revisions, results & exact sequence pinning.' },
  { icon: Boxes, title: 'Sample Inventory', desc: 'Storage hierarchies, aliquot lineage & atomic transaction ledger.' },
  { icon: GitMerge, title: 'Workflow Engine', desc: 'DAG-orchestrated scientific pipelines wired to live bioinformatics engines.' },
  { icon: Sparkles, title: 'Insights & Grounded AI', desc: 'Cross-module search, provenance graphs & citation-backed retrieval.' },
];

export const AuthGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, login, register, isLoading, error, clearError } = useAuthStore();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Clear credentials from component state and return to login mode on auth transition (e.g. sign out).
  useEffect(() => {
    if (!user) {
      setMode('login');
      setPassword('');
      setDisplayName('');
      setShowPassword(false);
    } else {
      setPassword('');
      setShowPassword(false);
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
    <div className="flex h-full w-full overflow-auto bg-white">
      {/* Left Brand Showcase Panel — Soft Lavender Mist */}
      <aside className="relative hidden w-[46%] max-w-[600px] shrink-0 flex-col justify-between overflow-hidden border-r border-[#E8E3F0] bg-[#F8F7FC] p-10 text-[#312E46] lg:flex">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[#A78BFA]/20 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-16 h-72 w-72 rounded-full bg-[#8B5CF6]/12 blur-3xl"
        />

        <div className="relative z-10">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#8B5CF6] text-white shadow-sm">
              <Dna className="h-5 w-5" />
            </div>
            <div>
              <div className="text-lg font-bold tracking-tight text-[#312E46]">
                Syn<span className="text-[#6D28D9]">Datax</span>
              </div>
              <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-[#77738A]">
                Molecular Biology Research Platform
              </div>
            </div>
          </div>

          <h2 className="mt-10 text-3xl font-bold leading-tight tracking-tight text-[#312E46]">
            Connected DNA design, biological records &amp; lab traceability.
          </h2>
          <p className="mt-3 max-w-md text-sm leading-relaxed text-[#59556D]">
            One unified workspace linking plasmid engineering, registry lineage, electronic lab
            notebooks, physical sample inventory, and reproducible scientific workflows.
          </p>

          <div className="mt-8 grid grid-cols-1 gap-3 xl:grid-cols-2">
            {PLATFORM_PILLARS.map((p) => (
              <div
                key={p.title}
                className="rounded-xl border border-[#E8E3F0] bg-white p-3.5 shadow-[0_1px_2px_rgba(49,46,70,0.03)]"
              >
                <div className="flex items-center gap-2 text-xs font-semibold text-[#312E46]">
                  <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#F0ECFA] text-[#6D28D9]">
                    <p.icon className="h-3.5 w-3.5" />
                  </span>
                  <span>{p.title}</span>
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-[#77738A]">{p.desc}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="relative z-10 mt-8 flex flex-wrap items-center gap-4 border-t border-[#E8E3F0] pt-5 text-[11px] font-medium text-[#59556D]">
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-[#059669]" />
            Project-scoped RBAC &amp; JWT revocation
          </span>
          <span className="flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-[#8B5CF6]" />
            Exact sequence revision pinning
          </span>
        </div>
      </aside>

      {/* Right Authentication Form Panel */}
      <main className="flex flex-1 flex-col items-center justify-center bg-white px-4 py-8 sm:px-8">
        <div className="w-full max-w-md">
          {/* Mobile Brand Mark */}
          <div className="mb-6 flex items-center justify-center gap-2.5 lg:hidden">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#8B5CF6] text-white shadow-sm">
              <Dna className="h-4.5 w-4.5" />
            </div>
            <div className="leading-tight">
              <div className="text-base font-bold tracking-tight text-[#312E46]">
                Syn<span className="text-[#6D28D9]">Datax</span>
              </div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-[#77738A]">
                Research Platform
              </div>
            </div>
          </div>

          <div className="rounded-2xl border border-[#E8E3F0] bg-white p-6 shadow-[0_6px_24px_-8px_rgba(109,40,217,0.1)] sm:p-8">
            <div className="space-y-1">
              <h1 className="text-lg font-bold tracking-tight text-[#312E46]">
                {mode === 'login' ? 'Sign in to SynDatax' : 'Create Researcher Account'}
              </h1>
              <p className="text-xs leading-relaxed text-[#77738A]">
                {mode === 'login'
                  ? 'Authenticated identity is required for project access, provenance & audit logs.'
                  : 'Register a local researcher account to access collaborative projects and scientific records.'}
              </p>
            </div>

            {error && (
              <div
                role="alert"
                className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700"
              >
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-5 space-y-4 text-xs">
              {mode === 'register' && (
                <div>
                  <label
                    htmlFor="auth-display-name"
                    className="mb-1.5 block text-[11px] font-semibold text-[#423E57]"
                  >
                    Full Name <span className="text-red-600">*</span>
                  </label>
                  <input
                    id="auth-display-name"
                    type="text"
                    required
                    autoComplete="name"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Dr. Jane Researcher"
                    className="sx-input py-2.5"
                  />
                </div>
              )}

              <div>
                <label
                  htmlFor="auth-email"
                  className="mb-1.5 block text-[11px] font-semibold text-[#423E57]"
                >
                  Email <span className="text-red-600">*</span>
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="researcher@lab.org"
                  className="sx-input py-2.5"
                />
              </div>

              <div>
                <label
                  htmlFor="auth-password"
                  className="mb-1.5 block text-[11px] font-semibold text-[#423E57]"
                >
                  Password <span className="text-red-600">*</span>
                </label>
                <div className="relative">
                  <input
                    id="auth-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    minLength={mode === 'register' ? 8 : 1}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter password'}
                    className="sx-input py-2.5 pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-[#77738A] hover:bg-[#F3EEFC] hover:text-[#6D28D9]"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className="sx-btn-primary w-full py-2.5 text-[13px]"
              >
                {isLoading && <Loader2 className="h-4 w-4 animate-spin" />}
                {mode === 'login' ? 'Sign In' : 'Create Account'}
              </button>

              <p className="flex items-start justify-center gap-1.5 pt-0.5 text-center text-[11px] leading-relaxed text-[#77738A]">
                <Clock className="mt-[2px] h-3.5 w-3.5 shrink-0 text-[#A78BFA]" aria-hidden="true" />
                <span>
                  {mode === 'login'
                    ? 'First login after inactivity may take 20–30 seconds while our server wakes up. Thanks for your patience!'
                    : 'Registration may take a few seconds while our server wakes up. Please wait until your account is created.'}
                </span>
              </p>
            </form>

            <div className="mt-5 border-t border-[#E8E3F0] pt-4 text-center text-xs text-[#77738A]">
              {mode === 'login' ? (
                <>
                  New researcher?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      clearError();
                      setMode('register');
                    }}
                    className="font-semibold text-[#6D28D9] hover:text-[#5B21B6] hover:underline"
                  >
                    Create account
                  </button>
                </>
              ) : (
                <>
                  Already have an account?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      clearError();
                      setMode('login');
                    }}
                    className="font-semibold text-[#6D28D9] hover:text-[#5B21B6] hover:underline"
                  >
                    Sign in
                  </button>
                </>
              )}
            </div>
          </div>

          <p className="mt-5 text-center text-[11px] text-[#77738A]">
            SynDatax v2.5.0 · Protected by PBKDF2-HMAC-SHA256 &amp; shared-state JWT security
          </p>
        </div>
      </main>
    </div>
  );
};
