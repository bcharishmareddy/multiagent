import { useEffect, useState } from 'react'
import { ArrowRight, Plus, Trash2 } from 'lucide-react'
import type { Hypothesis, ResearchGap } from '../api/types'

interface GapsTabProps {
  gaps: ResearchGap[]
  hypotheses: Hypothesis[]
  isCheckpoint: boolean
  submitting: boolean
  onConfirmGaps: (gaps: ResearchGap[], selectedIds: string[]) => void
  onOpenPaper: (paperId: string) => void
  onOpenChunk: (chunkId: string) => void
}

export function GapsTab({
  gaps,
  hypotheses,
  isCheckpoint,
  submitting,
  onConfirmGaps,
  onOpenPaper,
  onOpenChunk,
}: GapsTabProps) {
  const [draftGaps, setDraftGaps] = useState<ResearchGap[]>(gaps)

  useEffect(() => {
    setDraftGaps(gaps)
  }, [gaps])

  if (draftGaps.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        Research gaps and hypotheses will appear here after the Analysis Agent completes.
      </div>
    )
  }

  const toggleSelect = (idx: number) => {
    setDraftGaps((prev) => prev.map((g, i) => (i === idx ? { ...g, selected: !g.selected } : g)))
  }

  const updateField = (idx: number, field: 'title' | 'description', value: string) => {
    setDraftGaps((prev) => prev.map((g, i) => (i === idx ? { ...g, [field]: value } : g)))
  }

  const removeGap = (idx: number) => {
    setDraftGaps((prev) => prev.filter((_, i) => i !== idx))
  }

  const addGap = () => {
    const nextNum = draftGaps.length + 1
    setDraftGaps((prev) => [
      ...prev,
      {
        gap_id: `G${nextNum}`,
        title: 'Custom research gap',
        description: 'Describe the gap you want the Methodology and Writer agents to address.',
        supporting_paper_ids: [],
        supporting_chunk_ids: [],
        selected: true,
      },
    ])
  }

  const selectedIds = draftGaps.filter((g) => g.selected).map((g) => g.gap_id)

  return (
    <div className="space-y-6">
      {isCheckpoint && (
        <div className="animate-soft-glow flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-700/80 dark:bg-amber-950/35">
          <div>
            <p className="text-sm font-semibold text-amber-900 dark:text-amber-200">
              Human Checkpoint — Pick or Edit Gaps
            </p>
            <p className="text-xs text-amber-800/80 dark:text-amber-300/80">
              Select at least one gap (you can edit titles/descriptions or add a custom gap), then continue.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={addGap}
              className="btn-press inline-flex items-center gap-1 rounded-lg border border-amber-400 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-100 dark:border-amber-700/80 dark:bg-[#1A1614] dark:text-amber-200 dark:hover:bg-[#241E1B]"
            >
              <Plus className="h-3.5 w-3.5" /> Add Gap
            </button>
            <button
              type="button"
              disabled={selectedIds.length === 0 || submitting}
              onClick={() => onConfirmGaps(draftGaps, selectedIds)}
              className="btn-shimmer btn-press inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-copper-700 to-copper-500 px-4 py-1.5 text-xs font-semibold text-white shadow-sm disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? 'Resuming…' : 'Continue to Methodology'}
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      <div className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          Research Gaps ({draftGaps.length})
        </h3>
        {draftGaps.map((gap, idx) => (
          <div
            key={gap.gap_id}
            style={{ animationDelay: `${idx * 60}ms` }}
            className={`animate-pop-in card-lift rounded-2xl border p-4 shadow-xs transition ${
              gap.selected
                ? 'border-copper-400/60 bg-white dark:border-copper-500/60 dark:bg-[#171412]'
                : 'border-[#E6DFD5] bg-[#FAF7F2] opacity-75 dark:border-[#2A2420] dark:bg-[#0F0D0C]'
            }`}
          >
            <div className="flex items-start gap-3">
              {isCheckpoint && (
                <input
                  type="checkbox"
                  checked={gap.selected}
                  onChange={() => toggleSelect(idx)}
                  className="mt-1 h-4 w-4 accent-copper-600"
                  aria-label={`Select gap ${gap.gap_id}`}
                />
              )}
              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-copper-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-copper-700 ring-1 ring-inset ring-copper-200 dark:bg-copper-950/60 dark:text-copper-300 dark:ring-copper-800">
                    {gap.gap_id}
                  </span>
                  {isCheckpoint && draftGaps.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeGap(idx)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-rose-500 dark:hover:bg-slate-800"
                      aria-label={`Remove ${gap.gap_id}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>

                {isCheckpoint ? (
                  <>
                    <input
                      value={gap.title}
                      onChange={(e) => updateField(idx, 'title', e.target.value)}
                      className="w-full rounded-lg border border-[#E2DAD0] bg-[#FAF7F2] px-3 py-1.5 text-sm font-semibold text-[#1E1916] focus:border-copper-500 focus:outline-none dark:border-[#322A25] dark:bg-[#0F0D0C] dark:text-[#F5F0EA] dark:focus:border-copper-400"
                    />
                    <textarea
                      rows={2}
                      value={gap.description}
                      onChange={(e) => updateField(idx, 'description', e.target.value)}
                      className="w-full rounded-lg border border-[#E2DAD0] bg-[#FAF7F2] px-3 py-1.5 text-xs text-[#1E1916] focus:border-copper-500 focus:outline-none dark:border-[#322A25] dark:bg-[#0F0D0C] dark:text-[#F5F0EA] dark:focus:border-copper-400"
                    />
                  </>
                ) : (
                  <>
                    <h4 className="text-sm font-semibold">{gap.title}</h4>
                    <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                      {gap.description}
                    </p>
                  </>
                )}

                <div className="flex flex-wrap gap-1.5">
                  {gap.supporting_paper_ids.map((pid) => (
                    <button
                      key={pid}
                      type="button"
                      onClick={() => onOpenPaper(pid)}
                      className="rounded bg-[#FAF7F2] px-2 py-0.5 font-mono text-[11px] font-medium text-copper-700 transition hover:bg-copper-100 dark:bg-[#231E1B] dark:text-copper-400"
                    >
                      [{pid}]
                    </button>
                  ))}
                  {gap.supporting_chunk_ids.map((cid) => (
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
              </div>
            </div>
          </div>
        ))}
      </div>

      {hypotheses.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Testable Hypotheses ({hypotheses.length})
          </h3>
          {hypotheses.map((h, idx) => (
            <div
              key={h.hypothesis_id}
              style={{ animationDelay: `${idx * 60}ms` }}
              className="animate-pop-in card-lift rounded-2xl border border-[#E6DFD5] bg-white/95 p-4 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95"
            >
              <div className="mb-1.5 flex items-center gap-2 text-[11px]">
                <span className="rounded bg-emerald-100 px-2 py-0.5 font-mono font-semibold text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                  {h.hypothesis_id}
                </span>
                <span className="text-slate-500 dark:text-slate-400">addresses {h.gap_id}</span>
              </div>
              <p className="text-sm font-medium">{h.statement}</p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                <span className="font-semibold">Testable prediction:</span> {h.testable_prediction}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
