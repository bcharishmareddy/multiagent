import { useState } from 'react'
import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react'
import type { ClaimVerdict, CriticIssue } from '../api/types'

interface FactCheckTabProps {
  issues: CriticIssue[]
  onOpenChunk: (chunkId: string) => void
  onOpenPaper: (paperId: string) => void
}

export function FactCheckTab({ issues, onOpenChunk, onOpenPaper }: FactCheckTabProps) {
  const [filter, setFilter] = useState<'all' | ClaimVerdict>('all')

  if (issues.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        Fact-check results from the Critic Agent will appear here after drafting completes.
      </div>
    )
  }

  const counts = {
    supported: issues.filter((i) => i.verdict === 'supported').length,
    partly_supported: issues.filter((i) => i.verdict === 'partly_supported').length,
    unsupported: issues.filter((i) => i.verdict === 'unsupported').length,
    code: issues.filter((i) => i.kind === 'code').length,
  }

  const total = Math.max(1, issues.length)
  const visible = filter === 'all' ? issues : issues.filter((i) => i.verdict === filter)

  return (
    <div className="space-y-4">
      {/* Animated Ratio Bar */}
      <div className="rounded-2xl border border-[#E6DFD5] bg-white/95 p-4 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
        <div className="mb-2 flex items-center justify-between text-[11px] font-medium text-[#7D7166] dark:text-[#9E9084]">
          <span>Claim Verification Breakdown</span>
          <span className="font-mono">{issues.length} checked</span>
        </div>
        <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-[#EFE9E1] dark:bg-[#2A2420]">
          {counts.supported > 0 && (
            <div
              style={{ width: `${(counts.supported / total) * 100}%` }}
              className="animate-bar-grow bg-emerald-500 transition-all duration-700"
            />
          )}
          {counts.partly_supported > 0 && (
            <div
              style={{ width: `${(counts.partly_supported / total) * 100}%`, animationDelay: '100ms' }}
              className="animate-bar-grow bg-amber-500 transition-all duration-700"
            />
          )}
          {counts.unsupported > 0 && (
            <div
              style={{ width: `${(counts.unsupported / total) * 100}%`, animationDelay: '200ms' }}
              className="animate-bar-grow bg-rose-500 transition-all duration-700"
            />
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 dark:border-emerald-900 dark:bg-emerald-950/30">
          <p className="text-xs text-emerald-700 dark:text-emerald-300">Supported</p>
          <p className="text-xl font-bold text-emerald-800 dark:text-emerald-200">{counts.supported}</p>
        </div>
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/30">
          <p className="text-xs text-amber-700 dark:text-amber-300">Partly Supported</p>
          <p className="text-xl font-bold text-amber-800 dark:text-amber-200">{counts.partly_supported}</p>
        </div>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 dark:border-rose-900 dark:bg-rose-950/30">
          <p className="text-xs text-rose-700 dark:text-rose-300">Unsupported</p>
          <p className="text-xl font-bold text-rose-800 dark:text-rose-200">{counts.unsupported}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">Code Checks Failed</p>
          <p className="text-xl font-bold">{counts.code}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {(['all', 'unsupported', 'partly_supported', 'supported'] as const).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            className={`rounded-full px-3 py-1 text-xs font-medium capitalize transition ${
              filter === key
                ? 'bg-gradient-to-r from-copper-700 to-copper-500 text-white shadow-xs'
                : 'bg-[#F0E9E0] text-[#544A41] hover:bg-[#E6DCD0] dark:bg-[#231E1B] dark:text-[#CFC3B7]'
            }`}
          >
            {key.replace('_', ' ')}
          </button>
        ))}
      </div>

      <div className="space-y-2.5">
        {visible.map((item, idx) => {
          const isBad = item.verdict === 'unsupported'
          const isPartial = item.verdict === 'partly_supported'
          return (
            <div
              key={item.issue_id}
              style={{ animationDelay: `${Math.min(idx, 8) * 45}ms` }}
              className="animate-pop-in card-lift rounded-2xl border border-[#E6DFD5] bg-white/95 p-4 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95"
            >
              <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[11px]">
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold uppercase ${
                    isBad
                      ? 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
                      : isPartial
                        ? 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                        : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                  }`}
                >
                  {isBad ? (
                    <ShieldAlert className="h-3 w-3" />
                  ) : isPartial ? (
                    <AlertTriangle className="h-3 w-3" />
                  ) : (
                    <CheckCircle2 className="h-3 w-3" />
                  )}
                  {item.verdict.replace('_', ' ')}
                </span>
                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                  {item.kind}
                </span>
                {item.route_to !== 'none' && (
                  <span className="text-slate-400">route → {item.route_to}</span>
                )}
              </div>

              <p className="text-sm font-medium">“{item.claim_text}”</p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">{item.reason}</p>

              {(item.cited_paper_ids.length > 0 || item.supporting_chunk_ids.length > 0) && (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {item.cited_paper_ids.map((pid) => (
                    <button
                      key={pid}
                      type="button"
                      onClick={() => onOpenPaper(pid)}
                      className="rounded bg-[#FAF7F2] px-2 py-0.5 font-mono text-[11px] font-medium text-copper-700 transition hover:bg-copper-100 dark:bg-[#231E1B] dark:text-copper-400"
                    >
                      [{pid}]
                    </button>
                  ))}
                  {item.supporting_chunk_ids.map((cid) => (
                    <button
                      key={cid}
                      type="button"
                      onClick={() => onOpenChunk(cid)}
                      className="rounded border border-[#E2DAD0] px-2 py-0.5 font-mono text-[10px] text-[#7D7166] transition hover:border-copper-500 hover:text-copper-700 dark:border-[#322A25] dark:text-[#A99B8E]"
                    >
                      {cid}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
