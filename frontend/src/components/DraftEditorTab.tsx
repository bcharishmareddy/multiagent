import { useEffect, useRef, useState } from 'react'
import { Check, Edit3, Eye, Loader2 } from 'lucide-react'
import type { DraftReport } from '../api/types'

interface DraftEditorTabProps {
  draft: DraftReport | null
  onSaveDraft: (markdown: string) => Promise<void>
  onClickCitation: (paperId: string) => void
}

/**
 * Simple student-readable renderer turning inline [P1] citations into clickable buttons
 * while preserving headings, warnings, bullets, and reference lines safely without raw HTML injection.
 */
function LinkedMarkdownPreview({
  markdown,
  onClickCitation,
}: {
  markdown: string
  onClickCitation: (paperId: string) => void
}) {
  const renderWithCitations = (line: string, keyPrefix: string) => {
    const parts = line.split(/(\[P\d+\])/g)
    return parts.map((part, idx) => {
      const match = part.match(/^\[(P\d+)\]$/)
      if (match) {
        return (
          <button
            key={`${keyPrefix}-${idx}`}
            type="button"
            onClick={() => onClickCitation(match[1])}
            className="mx-0.5 inline-flex items-center rounded bg-copper-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-copper-700 ring-1 ring-inset ring-copper-200 transition hover:-translate-y-0.5 hover:bg-copper-100 dark:bg-copper-950/60 dark:text-copper-300 dark:ring-copper-800 dark:hover:bg-copper-900"
          >
            {part}
          </button>
        )
      }
      return <span key={`${keyPrefix}-${idx}`}>{part}</span>
    })
  }

  const lines = markdown.split('\n')
  return (
    <div className="space-y-2.5 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
      {lines.map((line, i) => {
        if (line.startsWith('# ')) {
          return (
            <h1 key={i} className="pt-2 font-serif text-2xl font-bold tracking-tight text-[#1E1916] dark:text-[#F5F0EA]">
              {line.slice(2)}
            </h1>
          )
        }
        if (line.startsWith('## ')) {
          return (
            <h2 key={i} className="border-b border-[#E6DFD5] pt-5 pb-1 font-serif text-lg font-semibold text-[#1E1916] dark:border-[#2A2420] dark:text-[#F5F0EA]">
              {line.slice(3)}
            </h2>
          )
        }
        if (line.startsWith('### ')) {
          return (
            <h3 key={i} className="pt-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {line.slice(4)}
            </h3>
          )
        }
        if (line.startsWith('> ')) {
          return (
            <div
              key={i}
              className="rounded-lg border-l-4 border-amber-500 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
            >
              {renderWithCitations(line.slice(2), `q-${i}`)}
            </div>
          )
        }
        if (line.startsWith('- ')) {
          return (
            <p key={i} className="pl-4 text-xs leading-relaxed">
              • {renderWithCitations(line.slice(2), `li-${i}`)}
            </p>
          )
        }
        if (line.startsWith('|')) {
          return (
            <p key={i} className="overflow-x-auto whitespace-pre font-mono text-[11px] text-slate-600 dark:text-slate-300">
              {line}
            </p>
          )
        }
        if (!line.trim()) return <div key={i} className="h-1" />
        return <p key={i}>{renderWithCitations(line, `p-${i}`)}</p>
      })}
    </div>
  )
}

export function DraftEditorTab({ draft, onSaveDraft, onClickCitation }: DraftEditorTabProps) {
  const [text, setText] = useState(draft?.full_markdown ?? '')
  const [mode, setMode] = useState<'preview' | 'edit'>('preview')
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const timerRef = useRef<number | null>(null)
  const isFirstLoad = useRef(true)

  useEffect(() => {
    setText(draft?.full_markdown ?? '')
    isFirstLoad.current = true
    setSaveState('idle')
  }, [draft?.full_markdown])

  // Debounced autosave (900ms after the user pauses typing).
  useEffect(() => {
    if (!draft) return
    if (isFirstLoad.current) {
      isFirstLoad.current = false
      return
    }
    if (text === draft.full_markdown) return

    setSaveState('saving')
    if (timerRef.current) window.clearTimeout(timerRef.current)
    timerRef.current = window.setTimeout(async () => {
      try {
        await onSaveDraft(text)
        setSaveState('saved')
      } catch {
        setSaveState('error')
      }
    }, 900)

    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current)
    }
  }, [text, draft, onSaveDraft])

  if (!draft) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        Draft report will appear here once the Writer Agent finishes.
      </div>
    )
  }

  return (
    <div className="rounded-2xl border border-[#E6DFD5] bg-white/95 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-950">
          <button
            type="button"
            onClick={() => setMode('preview')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium ${
              mode === 'preview'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-white'
                : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
            }`}
          >
            <Eye className="h-3.5 w-3.5" /> Cited Preview
          </button>
          <button
            type="button"
            onClick={() => setMode('edit')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium ${
              mode === 'edit'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-white'
                : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
            }`}
          >
            <Edit3 className="h-3.5 w-3.5" /> Edit Markdown
          </button>
        </div>

        <div className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
          {saveState === 'saving' && (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin text-copper-600" /> Saving…
            </>
          )}
          {saveState === 'saved' && (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-500" /> Saved
            </>
          )}
          {saveState === 'error' && <span className="text-rose-500">Autosave failed</span>}
          {saveState === 'idle' && <span>Click any [P#] citation in Preview to inspect evidence</span>}
        </div>
      </div>

      <div className="p-5">
        {mode === 'preview' ? (
          <LinkedMarkdownPreview markdown={text} onClickCitation={onClickCitation} />
        ) : (
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={26}
            className="w-full rounded-xl border border-[#E2DAD0] bg-[#FAF7F2] p-4 font-mono text-xs leading-relaxed text-[#1E1916] focus:border-copper-500 focus:outline-none dark:border-[#322A25] dark:bg-[#0F0D0C] dark:text-[#F5F0EA]"
          />
        )}
      </div>
    </div>
  )
}
