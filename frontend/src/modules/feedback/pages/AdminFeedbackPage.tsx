import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Beaker,
  Bug,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  Inbox,
  Lightbulb,
  Loader2,
  MessageSquare,
  Palette,
  RefreshCw,
  Save,
  Search,
  ShieldAlert,
  Star,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { useAuthStore } from '../../../store/authStore';
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  FeedbackAdminItem,
  FeedbackAnalytics,
  FeedbackCategory,
  FeedbackStatus,
  feedbackApi,
} from '../services/feedbackApi';

const STATUS_ORDER: FeedbackStatus[] = ['new', 'in_review', 'planned', 'resolved', 'rejected'];
const CATEGORIES: FeedbackCategory[] = [
  'bug_report',
  'feature_request',
  'ui_ux',
  'scientific',
  'general',
];
const MODULES = [
  'dashboard',
  'projects',
  'registry',
  'studio',
  'notebook',
  'inventory',
  'workflows',
  'insights',
  'ai',
  'admin_feedback',
];

const STATUS_BADGE: Record<FeedbackStatus, string> = {
  new: 'border-[#D6CDEA] bg-[#F0ECFA] text-[#6D28D9]',
  in_review: 'border-amber-200 bg-amber-50 text-amber-800',
  planned: 'border-sky-200 bg-sky-50 text-sky-800',
  resolved: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  rejected: 'border-red-200 bg-red-50 text-red-700',
};

const CATEGORY_ICON: Record<FeedbackCategory, React.FC<{ className?: string }>> = {
  bug_report: Bug,
  feature_request: Lightbulb,
  ui_ux: Palette,
  scientific: Beaker,
  general: MessageSquare,
};

const PAGE_SIZE = 15;

function fmtDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function fmtShortDate(iso: string): string {
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

export const AdminFeedbackPage: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const [analytics, setAnalytics] = useState<FeedbackAnalytics | null>(null);
  const [items, setItems] = useState<FeedbackAdminItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [accessDenied, setAccessDenied] = useState(false);

  // Filters & query state
  const [searchInput, setSearchInput] = useState('');
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState<FeedbackStatus | ''>('');
  const [categoryFilter, setCategoryFilter] = useState<FeedbackCategory | ''>('');
  const [ratingFilter, setRatingFilter] = useState<number | ''>('');
  const [moduleFilter, setModuleFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sortBy, setSortBy] = useState<'created_at' | 'updated_at' | 'rating' | 'status'>('created_at');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [offset, setOffset] = useState(0);
  const [exporting, setExporting] = useState(false);

  // Detail & edit state
  const [selected, setSelected] = useState<FeedbackAdminItem | null>(null);
  const [editStatus, setEditStatus] = useState<FeedbackStatus>('new');
  const [editNotes, setEditNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadAnalytics = useCallback(async () => {
    try {
      const a = await feedbackApi.adminAnalytics();
      setAnalytics(a);
    } catch (e) {
      const err = e as Error & { status?: number };
      if (err.status === 403) {
        setAccessDenied(true);
      }
    }
  }, []);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await feedbackApi.adminList({
        q,
        status: statusFilter,
        category: categoryFilter,
        rating: ratingFilter,
        module: moduleFilter,
        date_from: dateFrom,
        date_to: dateTo,
        sort_by: sortBy,
        sort_dir: sortDir,
        limit: PAGE_SIZE,
        offset,
      });
      setItems(res.items);
      setTotal(res.total);
      setAccessDenied(false);
    } catch (e) {
      const err = e as Error & { status?: number };
      if (err.status === 403) {
        setAccessDenied(true);
      } else {
        setError(err.message || 'Failed to load feedback inbox.');
      }
    } finally {
      setLoading(false);
    }
  }, [q, statusFilter, categoryFilter, ratingFilter, moduleFilter, dateFrom, dateTo, sortBy, sortDir, offset]);

  useEffect(() => {
    if (!user?.is_admin) {
      setAccessDenied(true);
      setLoading(false);
      return;
    }
    loadAnalytics();
    loadList();
  }, [user, loadAnalytics, loadList]);

  // Debounce search input
  useEffect(() => {
    const t = window.setTimeout(() => {
      setQ(searchInput);
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(t);
  }, [searchInput]);

  const openDetail = (item: FeedbackAdminItem) => {
    setSelected(item);
    setEditStatus(item.status);
    setEditNotes(item.admin_notes || '');
    setSaveMessage(null);
    setSaveError(null);
    setConfirmDeleteId(null);
  };

  const handleSave = async (overrideStatus?: FeedbackStatus) => {
    if (!selected || saving) return;
    const nextStatus = overrideStatus ?? editStatus;
    setSaving(true);
    setSaveMessage(null);
    setSaveError(null);
    try {
      const updated = await feedbackApi.adminUpdate(selected.id, {
        status: nextStatus,
        admin_notes: editNotes,
      });
      setSelected(updated);
      setEditStatus(updated.status);
      setEditNotes(updated.admin_notes || '');
      setSaveMessage('Saved changes.');
      loadAnalytics();
      loadList();
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : 'Failed to save changes.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (deleting) return;
    setDeleting(true);
    try {
      await feedbackApi.adminDelete(id);
      setConfirmDeleteId(null);
      if (selected?.id === id) setSelected(null);
      loadAnalytics();
      loadList();
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : 'Failed to delete submission.');
    } finally {
      setDeleting(false);
    }
  };

  const handleExport = async () => {
    if (exporting) return;
    setExporting(true);
    setError(null);
    try {
      await feedbackApi.adminExportCsv({
        q,
        status: statusFilter,
        category: categoryFilter,
        rating: ratingFilter,
        module: moduleFilter,
        date_from: dateFrom,
        date_to: dateTo,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to export CSV.');
    } finally {
      setExporting(false);
    }
  };

  const clearFilters = () => {
    setSearchInput('');
    setQ('');
    setStatusFilter('');
    setCategoryFilter('');
    setRatingFilter('');
    setModuleFilter('');
    setDateFrom('');
    setDateTo('');
    setOffset(0);
  };

  if (accessDenied) {
    return (
      <div className="sx-page flex items-center justify-center p-6">
        <div className="sx-card max-w-md p-8 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full border border-red-200 bg-red-50 text-red-600">
            <ShieldAlert className="h-6 w-6" />
          </div>
          <h1 className="text-lg font-bold text-[#312E46]">Administrator Access Required</h1>
          <p className="mt-2 text-sm text-[#59556D]">
            Your account does not have administrator privileges to view the Feedback Inbox. This
            restriction is enforced on the backend server.
          </p>
        </div>
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  const kpiCards = [
    { label: 'Total Feedback', value: analytics?.total ?? '—', tone: 'text-[#312E46]', icon: Inbox, tint: 'bg-[#F0ECFA] text-[#6D28D9]' },
    { label: 'New', value: analytics?.by_status.new ?? '—', tone: 'text-[#6D28D9]', icon: MessageSquare, tint: 'bg-[#F0ECFA] text-[#6D28D9]' },
    { label: 'In Review', value: analytics?.by_status.in_review ?? '—', tone: 'text-amber-700', icon: Clock, tint: 'bg-amber-50 text-amber-600' },
    { label: 'Planned', value: analytics?.by_status.planned ?? '—', tone: 'text-sky-700', icon: Lightbulb, tint: 'bg-sky-50 text-sky-600' },
    { label: 'Resolved', value: analytics?.by_status.resolved ?? '—', tone: 'text-emerald-700', icon: CheckCircle2, tint: 'bg-emerald-50 text-emerald-600' },
    { label: 'Rejected', value: analytics?.by_status.rejected ?? '—', tone: 'text-red-700', icon: XCircle, tint: 'bg-red-50 text-red-600' },
    {
      label: 'Avg Rating',
      value: analytics?.average_rating != null ? `${analytics.average_rating.toFixed(1)} / 5` : '—',
      sub: analytics ? `${analytics.rated_count} rated` : '',
      tone: 'text-amber-700',
      icon: Star,
      tint: 'bg-amber-50 text-amber-500',
    },
  ];

  return (
    <div className="sx-page flex h-full flex-col overflow-hidden">
      {/* Header */}
      <div className="sx-header flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#D6CDEA] bg-[#F0ECFA] text-[#6D28D9]">
            <Inbox className="h-4.5 w-4.5" />
          </div>
          <div className="min-w-0">
            <h1 className="truncate text-lg font-bold tracking-tight text-[#312E46]">
              Feedback Inbox
            </h1>
            <p className="truncate text-xs text-[#77738A]">
              Administrator triage, analytics &amp; internal notes across SynDatax
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              loadAnalytics();
              loadList();
            }}
            className="sx-btn-secondary"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <button
            type="button"
            onClick={handleExport}
            disabled={exporting}
            className="sx-btn-primary"
          >
            {exporting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            Export CSV
          </button>
        </div>
      </div>

      {/* Main Split Content */}
      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        <div className="min-w-0 flex-1 overflow-y-auto p-4 sm:p-5">
          {/* Analytics Cards */}
          <div className="mb-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:grid-cols-7">
            {kpiCards.map((c) => {
              const Icon = c.icon;
              return (
                <div key={c.label} className="sx-card p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[11px] font-medium text-[#77738A]">
                      {c.label}
                    </span>
                    <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md ${c.tint}`}>
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                  </div>
                  <div className={`mt-1.5 text-lg font-bold tracking-tight ${c.tone}`}>
                    {c.value}
                  </div>
                  {c.sub && <div className="text-[10px] text-[#77738A]">{c.sub}</div>}
                </div>
              );
            })}
          </div>

          {/* Status Filter Pills */}
          <div className="mb-3 flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                setStatusFilter('');
                setOffset(0);
              }}
              className={`rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
                statusFilter === ''
                  ? 'border-[#8B5CF6] bg-[#8B5CF6] text-white'
                  : 'border-[#E8E3F0] bg-white text-[#59556D] hover:border-[#A78BFA] hover:bg-[#F3EEFC] hover:text-[#6D28D9]'
              }`}
            >
              All Feedback
            </button>
            {STATUS_ORDER.map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => {
                  setStatusFilter(st);
                  setOffset(0);
                }}
                className={`rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
                  statusFilter === st
                    ? 'border-[#8B5CF6] bg-[#8B5CF6] text-white'
                    : 'border-[#E8E3F0] bg-white text-[#59556D] hover:border-[#A78BFA] hover:bg-[#F3EEFC] hover:text-[#6D28D9]'
                }`}
              >
                {STATUS_LABELS[st]}
              </button>
            ))}
          </div>

          {/* Search & Filters */}
          <div className="sx-card mb-4 space-y-2.5 p-3">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-6">
              <div className="relative sm:col-span-2">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#77738A]" />
                <input
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search subject, message, name, or email..."
                  aria-label="Search feedback"
                  className="sx-input w-full pl-8"
                />
              </div>
              <select
                value={categoryFilter}
                onChange={(e) => {
                  setCategoryFilter(e.target.value as FeedbackCategory | '');
                  setOffset(0);
                }}
                aria-label="Filter by category"
                className="sx-input w-full"
              >
                <option value="">All categories</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {CATEGORY_LABELS[c]}
                  </option>
                ))}
              </select>
              <select
                value={ratingFilter}
                onChange={(e) => {
                  setRatingFilter(e.target.value ? Number(e.target.value) : '');
                  setOffset(0);
                }}
                aria-label="Filter by rating"
                className="sx-input w-full"
              >
                <option value="">All ratings</option>
                {[5, 4, 3, 2, 1].map((r) => (
                  <option key={r} value={r}>
                    {r} star{r > 1 ? 's' : ''}
                  </option>
                ))}
              </select>
              <select
                value={moduleFilter}
                onChange={(e) => {
                  setModuleFilter(e.target.value);
                  setOffset(0);
                }}
                aria-label="Filter by module"
                className="sx-input w-full"
              >
                <option value="">All modules</option>
                {MODULES.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <select
                value={`${sortBy}:${sortDir}`}
                onChange={(e) => {
                  const [sb, sd] = e.target.value.split(':');
                  setSortBy(sb as typeof sortBy);
                  setSortDir(sd as 'asc' | 'desc');
                  setOffset(0);
                }}
                aria-label="Sort feedback"
                className="sx-input w-full"
              >
                <option value="created_at:desc">Newest first</option>
                <option value="created_at:asc">Oldest first</option>
                <option value="rating:desc">Highest rating</option>
                <option value="rating:asc">Lowest rating</option>
                <option value="updated_at:desc">Recently updated</option>
                <option value="status:asc">Status A–Z</option>
              </select>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <label className="flex items-center gap-1.5 text-[#59556D]">
                <span>From</span>
                <input
                  type="date"
                  value={dateFrom}
                  onChange={(e) => {
                    setDateFrom(e.target.value);
                    setOffset(0);
                  }}
                  className="sx-input w-auto py-1 text-xs"
                />
              </label>
              <label className="flex items-center gap-1.5 text-[#59556D]">
                <span>To</span>
                <input
                  type="date"
                  value={dateTo}
                  onChange={(e) => {
                    setDateTo(e.target.value);
                    setOffset(0);
                  }}
                  className="sx-input w-auto py-1 text-xs"
                />
              </label>
              {(q || statusFilter || categoryFilter || ratingFilter || moduleFilter || dateFrom || dateTo) && (
                <button
                  type="button"
                  onClick={clearFilters}
                  className="ml-auto rounded-md px-2 py-1 text-xs font-medium text-[#6D28D9] hover:bg-[#F3EEFC]"
                >
                  Clear filters
                </button>
              )}
            </div>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700"
            >
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Feedback Table */}
          <div className="sx-table-wrap">
            {loading ? (
              <div className="flex items-center justify-center gap-2 py-14 text-xs text-[#77738A]">
                <Loader2 className="h-4 w-4 animate-spin text-[#8B5CF6]" />
                Loading feedback inbox...
              </div>
            ) : items.length === 0 ? (
              <div className="flex flex-col items-center py-14 text-center">
                <Inbox className="mb-2 h-7 w-7 text-[#D6CDEA]" />
                <p className="text-sm font-semibold text-[#312E46]">No feedback found</p>
                <p className="mt-1 text-xs text-[#77738A]">
                  Submissions matching your filters will appear here.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-xs">
                  <thead className="border-b border-[#E8E3F0] bg-[#F8F7FC] text-[10.5px] font-semibold uppercase tracking-wider text-[#77738A]">
                    <tr>
                      <th className="px-4 py-2.5">Subject</th>
                      <th className="px-3 py-2.5">Category</th>
                      <th className="px-3 py-2.5">Submitter</th>
                      <th className="px-3 py-2.5">Rating</th>
                      <th className="px-3 py-2.5">Module</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5">Submitted</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E8E3F0]">
                    {items.map((item) => {
                      const CatIcon = CATEGORY_ICON[item.category];
                      const active = selected?.id === item.id;
                      return (
                        <tr
                          key={item.id}
                          onClick={() => openDetail(item)}
                          className={`cursor-pointer transition-colors ${
                            active ? 'bg-[#F0ECFA]/70' : 'hover:bg-[#F8F7FC]'
                          }`}
                        >
                          <td className="max-w-[260px] px-4 py-3">
                            <div className="truncate font-semibold text-[#312E46]">
                              {item.subject}
                            </div>
                            <div className="mt-0.5 truncate text-[11px] text-[#77738A]">
                              {item.message}
                            </div>
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 text-[#423E57]">
                            <span className="inline-flex items-center gap-1.5">
                              <CatIcon className="h-3.5 w-3.5 text-[#6D28D9]" />
                              {CATEGORY_LABELS[item.category]}
                            </span>
                          </td>
                          <td className="max-w-[160px] px-3 py-3">
                            <div className="truncate font-medium text-[#312E46]">
                              {item.submitter_display}
                            </div>
                            {item.email && (
                              <div className="truncate text-[10.5px] text-[#77738A]">
                                {item.email}
                              </div>
                            )}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3">
                            {item.rating ? (
                              <span className="inline-flex items-center gap-0.5 font-semibold text-amber-700">
                                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                                {item.rating}
                              </span>
                            ) : (
                              <span className="text-[#9E99B0]">—</span>
                            )}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 text-[#59556D]">
                            {item.module || '—'}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3">
                            <span
                              className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10.5px] font-semibold ${STATUS_BADGE[item.status]}`}
                            >
                              {STATUS_LABELS[item.status]}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 text-[#59556D]">
                            {fmtShortDate(item.created_at)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Pagination */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#77738A]">
            <span>
              {total === 0
                ? 'Showing 0 submissions'
                : `Showing ${offset + 1}–${Math.min(offset + PAGE_SIZE, total)} of ${total}`}
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                className="sx-btn-secondary py-1 px-2.5 text-xs"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <span className="px-2 font-medium text-[#312E46]">
                Page {currentPage} / {totalPages}
              </span>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                className="sx-btn-secondary py-1 px-2.5 text-xs"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Detail Panel / Responsive Drawer */}
        {selected && (
          <aside className="fixed inset-0 z-40 flex flex-col border-l border-[#E8E3F0] bg-white shadow-2xl md:inset-x-auto md:right-0 md:top-0 md:w-[420px] lg:static lg:z-auto lg:w-[410px] lg:shadow-none">
            <div className="flex shrink-0 items-center justify-between border-b border-[#E8E3F0] bg-[#F8F7FC] px-4 py-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10.5px] font-semibold ${STATUS_BADGE[selected.status]}`}
                  >
                    {STATUS_LABELS[selected.status]}
                  </span>
                  <span className="truncate text-[11px] font-medium text-[#77738A]">
                    {CATEGORY_LABELS[selected.category]}
                  </span>
                </div>
                <h2 className="mt-1 truncate text-sm font-bold text-[#312E46]">
                  {selected.subject}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close detail panel"
                className="rounded-lg border border-transparent p-1.5 text-[#77738A] hover:border-[#E8E3F0] hover:bg-white hover:text-[#312E46]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {/* Message body — rendered safely as plain text */}
              <div className="rounded-xl border border-[#E8E3F0] bg-[#F8F7FC] p-3.5">
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#77738A]">
                  Description
                </div>
                <p className="whitespace-pre-wrap break-words text-xs leading-relaxed text-[#312E46]">
                  {selected.message}
                </p>
              </div>

              {/* Metadata Grid */}
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="rounded-lg border border-[#E8E3F0] p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#77738A]">
                    Submitter
                  </div>
                  <div className="mt-0.5 break-words font-semibold text-[#312E46]">
                    {selected.submitter_display}
                  </div>
                  {selected.email && (
                    <div className="mt-0.5 break-all text-[11px] text-[#6D28D9]">
                      {selected.email}
                    </div>
                  )}
                </div>
                <div className="rounded-lg border border-[#E8E3F0] p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#77738A]">
                    Rating
                  </div>
                  <div className="mt-0.5 flex items-center gap-0.5">
                    {selected.rating ? (
                      <>
                        {[1, 2, 3, 4, 5].map((s) => (
                          <Star
                            key={s}
                            className={`h-3.5 w-3.5 ${
                              s <= (selected.rating ?? 0)
                                ? 'fill-amber-400 text-amber-400'
                                : 'text-[#E8E3F0]'
                            }`}
                          />
                        ))}
                        <span className="ml-1 font-semibold text-[#312E46]">{selected.rating}</span>
                      </>
                    ) : (
                      <span className="text-[#77738A]">Not rated</span>
                    )}
                  </div>
                </div>
                <div className="rounded-lg border border-[#E8E3F0] p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#77738A]">
                    Module / Device
                  </div>
                  <div className="mt-0.5 font-medium text-[#312E46]">
                    {selected.module || '—'}
                  </div>
                  <div className="text-[10.5px] text-[#77738A]">
                    {selected.device_category || '—'}
                  </div>
                </div>
                <div className="rounded-lg border border-[#E8E3F0] p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#77738A]">
                    User ID
                  </div>
                  <div className="mt-0.5 break-all font-mono text-[11px] text-[#423E57]">
                    {selected.user_id || '—'}
                  </div>
                </div>
              </div>

              <div className="space-y-1 text-[11px] text-[#77738A]">
                <div>Submitted: {fmtDate(selected.created_at)}</div>
                <div>Last updated: {fmtDate(selected.updated_at)}</div>
                {selected.resolved_at && <div>Resolved: {fmtDate(selected.resolved_at)}</div>}
              </div>

              {/* Status & Quick Actions */}
              <div className="space-y-2 border-t border-[#E8E3F0] pt-3">
                <label
                  htmlFor="admin-feedback-status"
                  className="block text-xs font-semibold text-[#312E46]"
                >
                  Status
                </label>
                <select
                  id="admin-feedback-status"
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value as FeedbackStatus)}
                  className="sx-input w-full"
                >
                  {STATUS_ORDER.map((st) => (
                    <option key={st} value={st}>
                      {STATUS_LABELS[st]}
                    </option>
                  ))}
                </select>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => handleSave('resolved')}
                    className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-800 hover:bg-emerald-100"
                  >
                    Mark Resolved
                  </button>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => handleSave('planned')}
                    className="rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 text-[11px] font-semibold text-sky-800 hover:bg-sky-100"
                  >
                    Mark Planned
                  </button>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => handleSave('rejected')}
                    className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-100"
                  >
                    Reject
                  </button>
                </div>
              </div>

              {/* Private Admin Notes */}
              <div className="space-y-1.5">
                <label
                  htmlFor="admin-feedback-notes"
                  className="block text-xs font-semibold text-[#312E46]"
                >
                  Private Admin Notes{' '}
                  <span className="font-normal text-[#77738A]">(never visible to users)</span>
                </label>
                <textarea
                  id="admin-feedback-notes"
                  rows={4}
                  maxLength={4000}
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  placeholder="Internal triage notes, follow-up owner, or linked issue..."
                  className="sx-input w-full resize-y py-2"
                />
              </div>

              {saveError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {saveError}
                </div>
              )}
              {saveMessage && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                  {saveMessage}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleSave()}
                  className="sx-btn-primary"
                >
                  {saving ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Save className="h-3.5 w-3.5" />
                  )}
                  Save Changes
                </button>
                {confirmDeleteId === selected.id ? (
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => handleDelete(selected.id)}
                      className="sx-btn-danger py-1.5 px-2.5 text-xs"
                    >
                      {deleting ? 'Deleting...' : 'Confirm Delete'}
                    </button>
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => setConfirmDeleteId(null)}
                      className="sx-btn-secondary py-1.5 px-2 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteId(selected.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                )}
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};
