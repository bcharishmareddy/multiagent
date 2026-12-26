import { BookOpen, ExternalLink, Loader2, X } from 'lucide-react'
import type { ChunkRecord, PaperRecord } from '../api/types'

interface CitationDrawerProps {
  open: boolean
  loading: boolean
  error: string | null
  paper: PaperRecord | null
  chunks: ChunkRecord[]
  highlightChunkId?: string | null
  onClose: () => void
}

export function CitationDrawer({
  open,
  loading,
  error,
  paper,
  chunks,
  highlightChunkId,
  onClose,
}: CitationDrawerProps) {
  if (!open) return null

  return (
    <div className="animate-fade-in fixed inset-0 z-50 flex justify-end bg-[#0F0D0C]/50 backdrop-blur-[2px]">
      <div className="animate-slide-in-right flex h-full w-full max-w-lg flex-col border-l border-[#E6DFD5] bg-white shadow-2xl dark:border-[#2A2420] dark:bg-[#171412]">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-copper-600 dark:text-copper-400" />
            <h3 className="text-sm font-semibold">
              {paper ? `Source Evidence — [${paper.paper_id}]` : 'Source Evidence'}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Close citation drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {loading && (
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-copper-600" />
              Loading supporting text chunks…
            </div>
          )}

          {!loading && error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
              {error}
            </div>
          )}

          {!loading && !error && paper && (
            <div className="mb-5 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950">
              <p className="text-sm font-semibold leading-snug">{paper.title}</p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {paper.authors.length ? paper.authors.slice(0, 4).join(', ') : 'Unknown authors'}
                {paper.year ? ` (${paper.year})` : ''}
                {paper.venue ? ` • ${paper.venue}` : ''}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {paper.url && (
                  <a
                    href={paper.url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-shimmer inline-flex items-center gap-1 rounded-md bg-gradient-to-r from-copper-700 to-copper-500 px-2.5 py-1 text-xs font-medium text-white"
                  >
                    Open paper <ExternalLink className="h-3 w-3" />
                  </a>
                )}
                {paper.doi && (
                  <a
                    href={`https://doi.org/${paper.doi}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                  >
                    DOI: {paper.doi}
                  </a>
                )}
              </div>
            </div>
          )}

          {!loading && !error && chunks.length === 0 && (
            <p className="text-xs text-slate-500">No text chunks stored for this citation.</p>
          )}

          {!loading && !error && chunks.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Retrieved Knowledge Base Chunks ({chunks.length})
              </h4>
              {chunks.map((ch) => {
                const active = highlightChunkId && ch.chunk_id === highlightChunkId
                return (
                  <div
                    key={ch.chunk_id}
                    className={`rounded-xl border p-3.5 text-xs leading-relaxed ${
                      active
                        ? 'border-copper-500 bg-copper-50/70 dark:border-copper-500 dark:bg-copper-950/35'
                        : 'border-[#E6DFD5] bg-[#FAF7F2]/60 dark:border-[#2A2420] dark:bg-[#0F0D0C]/70'
                    }`}
                  >
                    <div className="mb-1.5 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                      <span className="font-mono font-semibold text-copper-700 dark:text-copper-400">
                        {ch.chunk_id}
                      </span>
                      <span>
                        {ch.source_type === 'abstract' ? 'Abstract' : `Page ${ch.page}`}
                      </span>
                    </div>
                    <p className="whitespace-pre-wrap text-slate-700 dark:text-slate-200">{ch.text}</p>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
