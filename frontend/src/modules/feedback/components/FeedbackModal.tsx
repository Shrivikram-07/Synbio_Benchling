import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Loader2,
  MessageSquareText,
  Send,
  ShieldCheck,
  Star,
  X,
} from 'lucide-react';
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  FeedbackCategory,
  FeedbackStatus,
  FeedbackUserItem,
  detectDeviceCategory,
  feedbackApi,
} from '../services/feedbackApi';

interface FeedbackModalProps {
  isOpen: boolean;
  currentModule: string;
  onClose: () => void;
}

const CATEGORIES: FeedbackCategory[] = [
  'bug_report',
  'feature_request',
  'ui_ux',
  'scientific',
  'general',
];

const STATUS_STYLES: Record<FeedbackStatus, string> = {
  new: 'border-[#D6CDEA] bg-[#F0ECFA] text-[#6D28D9]',
  in_review: 'border-amber-200 bg-amber-50 text-amber-800',
  planned: 'border-sky-200 bg-sky-50 text-sky-800',
  resolved: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  rejected: 'border-red-200 bg-red-50 text-red-700',
};

const MAX_SUBJECT = 160;
const MAX_MESSAGE = 4000;

function formatDate(iso: string): string {
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

export const FeedbackModal: React.FC<FeedbackModalProps> = ({
  isOpen,
  currentModule,
  onClose,
}) => {
  const [tab, setTab] = useState<'submit' | 'mine'>('submit');
  const [category, setCategory] = useState<FeedbackCategory>('general');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [rating, setRating] = useState<number>(0);
  const [hoverRating, setHoverRating] = useState<number>(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submittedOk, setSubmittedOk] = useState(false);

  const [myItems, setMyItems] = useState<FeedbackUserItem[]>([]);
  const [loadingMine, setLoadingMine] = useState(false);
  const [mineError, setMineError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submitting) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, onClose, submitting]);

  useEffect(() => {
    if (isOpen && tab === 'mine') {
      loadMine();
    }
  }, [isOpen, tab]);

  const loadMine = async () => {
    setLoadingMine(true);
    setMineError(null);
    try {
      const res = await feedbackApi.listMine(50, 0);
      setMyItems(res.items);
    } catch (e) {
      setMineError(e instanceof Error ? e.message : 'Unable to load your submissions.');
    } finally {
      setLoadingMine(false);
    }
  };

  const resetForm = () => {
    setCategory('general');
    setSubject('');
    setMessage('');
    setName('');
    setEmail('');
    setRating(0);
    setHoverRating(0);
    setError(null);
    setSubmittedOk(false);
  };

  const handleClose = () => {
    if (submitting) return;
    if (submittedOk) {
      resetForm();
    }
    setError(null);
    onClose();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;

    const cleanSubject = subject.trim();
    const cleanMessage = message.trim();
    const cleanEmail = email.trim();

    if (cleanSubject.length < 3) {
      setError('Please enter a short subject (at least 3 characters).');
      return;
    }
    if (cleanMessage.length < 10) {
      setError('Please provide a description (at least 10 characters).');
      return;
    }
    if (cleanEmail && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setError('Please enter a valid email address, or leave the field blank.');
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await feedbackApi.submit({
        category,
        subject: cleanSubject,
        message: cleanMessage,
        name: name.trim() || null,
        email: cleanEmail || null,
        rating: rating > 0 ? rating : null,
        module: currentModule,
        device_category: detectDeviceCategory(),
      });
      setSubmittedOk(true);
      setMyItems([]);
      // Reset inputs only after success so errors never lose user input
      setSubject('');
      setMessage('');
      setName('');
      setEmail('');
      setRating(0);
      setCategory('general');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to send feedback right now.');
    } finally {
      setSubmitting(false);
    }
  };

  if (!isOpen) return null;

  const activeStar = hoverRating || rating;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#312E46]/40 p-3 backdrop-blur-[2px] sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="feedback-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) handleClose();
      }}
    >
      <div className="flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-[#E8E3F0] bg-white shadow-2xl">
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between border-b border-[#E8E3F0] bg-[#F8F7FC] px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#8B5CF6] text-white shadow-xs">
              <MessageSquareText className="h-4.5 w-4.5" />
            </div>
            <div>
              <h2 id="feedback-modal-title" className="text-[15px] font-bold text-[#312E46]">
                Share Feedback
              </h2>
              <p className="text-xs text-[#77738A]">
                Help us improve SynDatax &middot; Current module:{' '}
                <span className="font-medium text-[#6D28D9]">{currentModule}</span>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClose}
            aria-label="Close feedback dialog"
            className="rounded-lg border border-transparent p-1.5 text-[#77738A] transition-colors hover:border-[#E8E3F0] hover:bg-white hover:text-[#312E46]"
          >
            <X className="h-4.5 w-4.5" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex shrink-0 gap-1 border-b border-[#E8E3F0] bg-white px-5 pt-2">
          <button
            type="button"
            onClick={() => {
              setTab('submit');
              setError(null);
            }}
            className={`border-b-2 px-3 py-2 text-xs font-semibold transition-colors ${
              tab === 'submit'
                ? 'border-[#8B5CF6] text-[#6D28D9]'
                : 'border-transparent text-[#77738A] hover:text-[#312E46]'
            }`}
          >
            Submit Feedback
          </button>
          <button
            type="button"
            onClick={() => setTab('mine')}
            className={`border-b-2 px-3 py-2 text-xs font-semibold transition-colors ${
              tab === 'mine'
                ? 'border-[#8B5CF6] text-[#6D28D9]'
                : 'border-transparent text-[#77738A] hover:text-[#312E46]'
            }`}
          >
            My Submissions
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {tab === 'submit' && submittedOk ? (
            <div className="flex flex-col items-center py-8 text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full border border-emerald-200 bg-emerald-50 text-emerald-600">
                <CheckCircle2 className="h-6 w-6" />
              </div>
              <h3 className="text-base font-bold text-[#312E46]">Feedback Received</h3>
              <p className="mt-2 max-w-sm text-sm leading-relaxed text-[#59556D]">
                Thank you for your feedback! Your submission has been received and will be reviewed
                by the SynDatax team.
              </p>
              <div className="mt-6 flex flex-wrap justify-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setSubmittedOk(false)}
                  className="sx-btn-secondary"
                >
                  Send Another
                </button>
                <button type="button" onClick={handleClose} className="sx-btn-primary">
                  Close
                </button>
              </div>
            </div>
          ) : tab === 'submit' ? (
            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              {error && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <div>
                <label
                  htmlFor="feedback-category"
                  className="mb-1 block text-xs font-semibold text-[#312E46]"
                >
                  Category <span className="text-red-500">*</span>
                </label>
                <select
                  id="feedback-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value as FeedbackCategory)}
                  className="sx-input w-full"
                  required
                >
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {CATEGORY_LABELS[c]}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <div className="mb-1 flex items-center justify-between">
                  <label
                    htmlFor="feedback-subject"
                    className="text-xs font-semibold text-[#312E46]"
                  >
                    Subject <span className="text-red-500">*</span>
                  </label>
                  <span className="text-[11px] text-[#77738A]">
                    {subject.length}/{MAX_SUBJECT}
                  </span>
                </div>
                <input
                  id="feedback-subject"
                  type="text"
                  maxLength={MAX_SUBJECT}
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  placeholder="Short summary of your feedback"
                  className="sx-input w-full"
                  required
                />
              </div>

              <div>
                <div className="mb-1 flex items-center justify-between">
                  <label
                    htmlFor="feedback-message"
                    className="text-xs font-semibold text-[#312E46]"
                  >
                    Description <span className="text-red-500">*</span>
                  </label>
                  <span className="text-[11px] text-[#77738A]">
                    {message.length}/{MAX_MESSAGE}
                  </span>
                </div>
                <textarea
                  id="feedback-message"
                  rows={4}
                  maxLength={MAX_MESSAGE}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Describe the issue, feature idea, or scientific workflow improvement in detail..."
                  className="sx-input w-full resize-y py-2"
                  required
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="feedback-name"
                    className="mb-1 block text-xs font-semibold text-[#312E46]"
                  >
                    Name <span className="font-normal text-[#77738A]">(optional)</span>
                  </label>
                  <input
                    id="feedback-name"
                    type="text"
                    maxLength={120}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Leave blank for Anonymous"
                    className="sx-input w-full"
                  />
                </div>
                <div>
                  <label
                    htmlFor="feedback-email"
                    className="mb-1 block text-xs font-semibold text-[#312E46]"
                  >
                    Email <span className="font-normal text-[#77738A]">(optional)</span>
                  </label>
                  <input
                    id="feedback-email"
                    type="email"
                    maxLength={255}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="If you'd like a follow-up"
                    className="sx-input w-full"
                  />
                </div>
              </div>

              <div>
                <span className="mb-1.5 block text-xs font-semibold text-[#312E46]">
                  Experience Rating <span className="font-normal text-[#77738A]">(optional)</span>
                </span>
                <div className="flex items-center gap-1" role="group" aria-label="Rate your experience from 1 to 5 stars">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <button
                      key={star}
                      type="button"
                      onClick={() => setRating(rating === star ? 0 : star)}
                      onMouseEnter={() => setHoverRating(star)}
                      onMouseLeave={() => setHoverRating(0)}
                      aria-label={`${star} star${star > 1 ? 's' : ''}`}
                      aria-pressed={rating === star}
                      className="rounded-md p-1 transition-transform hover:scale-110 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#A78BFA]"
                    >
                      <Star
                        className={`h-5 w-5 transition-colors ${
                          star <= activeStar
                            ? 'fill-amber-400 text-amber-400'
                            : 'text-[#D6CDEA]'
                        }`}
                      />
                    </button>
                  ))}
                  {rating > 0 && (
                    <span className="ml-2 text-xs font-medium text-[#59556D]">
                      {rating} / 5
                    </span>
                  )}
                </div>
              </div>

              <div className="flex items-start gap-2 rounded-lg border border-[#E8E3F0] bg-[#F8F7FC] px-3 py-2 text-[11px] leading-relaxed text-[#59556D]">
                <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#6D28D9]" />
                <span>
                  Feedback is visible only to SynDatax administrators. Name and email are optional.
                  We automatically attach the current module, timestamp, and device category
                  (desktop/tablet/mobile)—never passwords or tokens.
                </span>
              </div>

              <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={handleClose}
                  disabled={submitting}
                  className="sx-btn-secondary"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="sx-btn-primary"
                >
                  {submitting ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Submitting...
                    </>
                  ) : (
                    <>
                      <Send className="h-3.5 w-3.5" />
                      Submit Feedback
                    </>
                  )}
                </button>
              </div>
            </form>
          ) : (
            <div className="space-y-2.5">
              {loadingMine ? (
                <div className="flex items-center justify-center gap-2 py-10 text-xs text-[#77738A]">
                  <Loader2 className="h-4 w-4 animate-spin text-[#8B5CF6]" />
                  Loading your submissions...
                </div>
              ) : mineError ? (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700">
                  {mineError}
                </div>
              ) : myItems.length === 0 ? (
                <div className="flex flex-col items-center py-10 text-center">
                  <Clock className="mb-2 h-6 w-6 text-[#D6CDEA]" />
                  <p className="text-sm font-semibold text-[#312E46]">No submissions yet</p>
                  <p className="mt-1 text-xs text-[#77738A]">
                    Feedback you send will appear here with its review status.
                  </p>
                </div>
              ) : (
                myItems.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-xl border border-[#E8E3F0] bg-white p-3.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-semibold text-[#312E46]">
                          {item.subject}
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-[#77738A]">
                          <span>{CATEGORY_LABELS[item.category]}</span>
                          <span>&middot;</span>
                          <span>{formatDate(item.created_at)}</span>
                          {item.rating && (
                            <>
                              <span>&middot;</span>
                              <span className="inline-flex items-center gap-0.5 text-amber-600">
                                <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                                {item.rating}
                              </span>
                            </>
                          )}
                        </div>
                      </div>
                      <span
                        className={`inline-flex shrink-0 items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${STATUS_STYLES[item.status]}`}
                      >
                        {STATUS_LABELS[item.status]}
                      </span>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
