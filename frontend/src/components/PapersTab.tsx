import { ExternalLink, FileText, LockOpen, Upload } from 'lucide-react'
import type { PaperRecord } from '../api/types'

interface PapersTabProps {
  papers: PaperRecord[]
  onInspectPaper: (paperId: string) => void
}

export function PapersTab({ papers, onInspectPaper }: PapersTabProps) {
  if (papers.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        No papers loaded yet. Run the pipeline to search arXiv, OpenAlex, PubMed, and Semantic Scholar.
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {papers.map((p, idx) => (
        <article
          key={p.paper_id}
          style={{ animationDelay: `${Math.min(idx, 8) * 45}ms` }}
          className="animate-pop-in card-lift rounded-2xl border border-[#E6DFD5] bg-white/95 p-4 shadow-xs hover:border-copper-400/60 hover:shadow-md dark:border-[#2A2420] dark:bg-[#171412]/95 dark:hover:border-copper-500/50"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 flex-1">
              <div className="mb-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="rounded-md bg-gradient-to-r from-copper-700 to-copper-500 px-2 py-0.5 font-mono font-semibold text-white">
                  {p.paper_id}
                </span>
                <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium capitalize text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  {p.source.replace('_', ' ')}
                </span>
                {p.year && (
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    {p.year}
                  </span>
                )}
                {p.is_open_access && (
                  <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2 py-0.5 font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                    <LockOpen className="h-3 w-3" /> Open Access
                  </span>
                )}
                {p.is_user_upload && (
                  <span className="inline-flex items-center gap-1 rounded-md bg-violet-100 px-2 py-0.5 font-medium text-violet-700 dark:bg-violet-950/60 dark:text-violet-300">
                    <Upload className="h-3 w-3" /> Uploaded PDF
                  </span>
                )}
                <span className="text-slate-400">score {p.relevance_score.toFixed(2)}</span>
              </div>

              <h3 className="text-sm font-semibold leading-snug text-slate-900 dark:text-slate-100">
                {p.title}
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {p.authors.length > 0 ? p.authors.slice(0, 4).join(', ') : 'Unknown authors'}
                {p.authors.length > 4 ? ' et al.' : ''}
                {p.venue ? ` • ${p.venue}` : ''}
              </p>
              {p.abstract && (
                <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                  {p.abstract}
                </p>
              )}
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
            {p.url && (
              <a
                href={p.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-700 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-300"
              >
                Source Link <ExternalLink className="h-3 w-3" />
              </a>
            )}
            {p.doi && (
              <a
                href={`https://doi.org/${p.doi}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                DOI: {p.doi}
              </a>
            )}
            {p.pdf_url && p.is_open_access && (
              <a
                href={p.pdf_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
              >
                OA PDF <ExternalLink className="h-3 w-3" />
              </a>
            )}
            <button
              type="button"
              onClick={() => onInspectPaper(p.paper_id)}
              className="ml-auto inline-flex items-center gap-1 rounded-lg border border-copper-200 bg-copper-50 px-2.5 py-1 text-xs font-medium text-copper-700 transition hover:bg-copper-100 dark:border-copper-800/80 dark:bg-copper-950/50 dark:text-copper-300"
            >
              <FileText className="h-3 w-3" /> Chunks ({p.ingested_chunks})
            </button>
          </div>
        </article>
      ))}
    </div>
  )
}
