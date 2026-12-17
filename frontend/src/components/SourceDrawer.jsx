import { useEffect } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { useQuery } from '@tanstack/react-query';
import { ExternalLink, FileText, X } from 'lucide-react';
import { fetchDocument, fetchPageChunks } from '../lib/api.js';
import { Badge } from './ui/Badge.jsx';
import { LoadingState, ErrorState } from './States.jsx';

const squash = (t) => t.replace(/\s+/g, ' ').trim();

/** Highlight `quote` inside `text` (whitespace-insensitive); returns React nodes. */
function highlight(text, quote) {
  const flat = squash(text);
  if (!quote) return flat;
  const q = squash(quote);
  const at = flat.toLowerCase().indexOf(q.toLowerCase());
  if (at < 0) return flat;
  return [
    flat.slice(0, at),
    <mark key="q" className="rounded bg-amber-200 px-0.5 text-slate-900 ring-2 ring-amber-300">
      {flat.slice(at, at + q.length)}
    </mark>,
    flat.slice(at + q.length),
  ];
}

/**
 * Side panel showing a source document at a page, with the cited passage highlighted and
 * the exact quote (if any) marked inside it.
 */
export function SourceDrawer({ source, onClose }) {
  const open = Boolean(source);
  const page = source?.page ?? 1;
  const doc = useQuery({
    queryKey: ['document', source?.documentId],
    queryFn: ({ signal }) => fetchDocument(source.documentId, { signal }),
    enabled: open,
  });
  const chunks = useQuery({
    queryKey: ['pageChunks', source?.documentId, page],
    queryFn: ({ signal }) => fetchPageChunks(source.documentId, page, { signal }),
    enabled: open,
  });
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  useEffect(() => {
    if (chunks.data && source?.chunkId) {
      document
        .getElementById(`src-${source.chunkId}`)
        ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [chunks.data, source]);

  const d = doc.data?.document;
  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            className="fixed inset-0 z-40 bg-slate-900/30 backdrop-blur-[2px]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.aside
            role="dialog"
            aria-modal="true"
            aria-label="Source document"
            className="fixed top-0 right-0 z-50 flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl"
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', stiffness: 320, damping: 34 }}
          >
            <header className="flex items-start justify-between gap-4 border-b border-slate-100 p-5">
              <div className="flex items-start gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700">
                  <FileText className="h-5 w-5" aria-hidden="true" />
                </span>
                <div>
                  <h2 className="font-semibold text-slate-900">{d?.title ?? 'Loading…'}</h2>
                  {d && (
                    <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
                      Version {d.version} {d.is_current && <Badge tone="green">current</Badge>}
                      <span>· page {page}</span>
                      {d.page_numbers_estimated && <span>(estimated)</span>}
                    </p>
                  )}
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Close source"
              >
                <X className="h-5 w-5" />
              </button>
            </header>
            <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50/60 p-5">
              {chunks.isPending ? (
                <LoadingState label="Loading page…" rows={3} />
              ) : chunks.isError ? (
                <ErrorState error={chunks.error} />
              ) : (
                chunks.data.chunks.map((c) => {
                  const cited = c._id === source.chunkId;
                  return (
                    <motion.section
                      key={c._id}
                      id={`src-${c._id}`}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      className={`rounded-xl border p-4 text-sm leading-relaxed ${
                        cited
                          ? 'border-amber-300 bg-amber-50/70 shadow-sm ring-2 ring-amber-100'
                          : 'border-slate-200 bg-white text-slate-600'
                      }`}
                    >
                      <p className="mb-1.5 text-[11px] font-semibold tracking-wide text-slate-400 uppercase">
                        {c.section_path.join(' › ')}
                        {cited && <span className="ml-2 text-amber-700">cited passage</span>}
                      </p>
                      <p className="whitespace-pre-wrap text-slate-800">
                        {cited ? highlight(c.text, source.quote) : squash(c.text)}
                      </p>
                    </motion.section>
                  );
                })
              )}
            </div>
            {d && d.file_kind === 'pdf' && (
              <footer className="border-t border-slate-100 p-4">
                <a
                  href={`/api/documents/${d.id}/file#page=${page}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline"
                >
                  <ExternalLink className="h-4 w-4" aria-hidden="true" /> Open the original PDF at
                  page {page}
                </a>
              </footer>
            )}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
