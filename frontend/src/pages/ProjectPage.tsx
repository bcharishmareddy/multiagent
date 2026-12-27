import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  Loader2,
  PauseCircle,
  Play,
  RefreshCw,
} from 'lucide-react'
import {
  fetchChunk,
  fetchPaperChunks,
  getProject,
  saveDraft,
  selectGapsAndResume,
  startRun,
} from '../api/client'
import { subscribeProjectEvents } from '../api/sse'
import type { ChunkRecord, PaperRecord, ResearchGap, ResearchState, StreamEvent } from '../api/types'
import { AgentTimeline } from '../components/AgentTimeline'
import { CitationDrawer } from '../components/CitationDrawer'
import { DraftEditorTab } from '../components/DraftEditorTab'
import { ExportBar } from '../components/ExportBar'
import { FactCheckTab } from '../components/FactCheckTab'
import { GapsTab } from '../components/GapsTab'
import { MethodologyTab } from '../components/MethodologyTab'
import { PapersTab } from '../components/PapersTab'

type TabKey = 'papers' | 'gaps' | 'methodology' | 'draft' | 'factcheck'

interface ProjectPageProps {
  projectId: string
  onBack: () => void
}

const STATUS_STYLE: Record<string, string> = {
  created: 'bg-stone-100 text-stone-600 ring-stone-200 dark:bg-stone-800/80 dark:text-stone-300 dark:ring-stone-700',
  running: 'bg-copper-50 text-copper-700 ring-copper-200 dark:bg-copper-950/70 dark:text-copper-300 dark:ring-copper-800/70',
  awaiting_human: 'bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-800/70',
  completed: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800/70',
  failed: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-800/70',
}

export function ProjectPage({ projectId, onBack }: ProjectPageProps) {
  const [state, setState] = useState<ResearchState | null>(null)
  const [events, setEvents] = useState<StreamEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<TabKey>('papers')
  const [resumingGaps, setResumingGaps] = useState(false)

  // Citation drawer state
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerLoading, setDrawerLoading] = useState(false)
  const [drawerError, setDrawerError] = useState<string | null>(null)
  const [drawerPaper, setDrawerPaper] = useState<PaperRecord | null>(null)
  const [drawerChunks, setDrawerChunks] = useState<ChunkRecord[]>([])
  const [highlightChunkId, setHighlightChunkId] = useState<string | null>(null)

  const loadProject = useCallback(async () => {
    try {
      const detail = await getProject(projectId)
      setState(detail.state)
      setEvents(detail.events)
      setError(null)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load project.')
    } finally {
      setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    loadProject()
  }, [loadProject])

  useEffect(() => {
    const close = subscribeProjectEvents(projectId, (evt) => {
      setEvents((prev) => {
        if (evt.id && prev.some((e) => e.id === evt.id)) return prev
        return [...prev, evt]
      })
      if (
        evt.event_type === 'node_done' ||
        evt.event_type === 'node_started' ||
        evt.event_type === 'paused_checkpoint' ||
        evt.event_type === 'completed' ||
        evt.event_type === 'error'
      ) {
        loadProject()
        if (evt.event_type === 'paused_checkpoint') {
          setTab('gaps')
        }
      }
    })
    return close
  }, [projectId, loadProject])

  // Backup polling every 4s while running (keeps UI live even if a CDN proxy buffers SSE).
  useEffect(() => {
    if (state?.status !== 'running') return
    const timer = window.setInterval(() => {
      loadProject()
    }, 4000)
    return () => window.clearInterval(timer)
  }, [state?.status, loadProject])

  const openPaperDrawer = async (paperId: string) => {
    setDrawerOpen(true)
    setDrawerLoading(true)
    setDrawerError(null)
    setHighlightChunkId(null)
    try {
      const data = await fetchPaperChunks(projectId, paperId)
      setDrawerPaper(data.paper)
      setDrawerChunks(data.chunks)
    } catch (err: unknown) {
      setDrawerError(err instanceof Error ? err.message : 'Could not load paper chunks.')
    } finally {
      setDrawerLoading(false)
    }
  }

  const openChunkDrawer = async (chunkId: string) => {
    setDrawerOpen(true)
    setDrawerLoading(true)
    setDrawerError(null)
    setHighlightChunkId(chunkId)
    try {
      const data = await fetchChunk(projectId, chunkId)
      setDrawerPaper(data.paper)
      setDrawerChunks([data.chunk])
    } catch (err: unknown) {
      setDrawerError(err instanceof Error ? err.message : 'Could not load chunk.')
    } finally {
      setDrawerLoading(false)
    }
  }

  const handleConfirmGaps = async (gaps: ResearchGap[], selectedIds: string[]) => {
    setResumingGaps(true)
    setError(null)
    try {
      await selectGapsAndResume(projectId, gaps, selectedIds)
      await loadProject()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to resume pipeline.')
    } finally {
      setResumingGaps(false)
    }
  }

  const handleStartOrRetry = async () => {
    setError(null)
    try {
      await startRun(projectId)
      await loadProject()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to start run.')
    }
  }

  const handleSaveDraft = useCallback(
    async (markdown: string) => {
      const res = await saveDraft(projectId, markdown)
      setState((prev) => (prev ? { ...prev, draft: res.draft } : prev))
    },
    [projectId],
  )

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 py-24 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-copper-600" /> Loading workspace…
      </div>
    )
  }

  if (!state) {
    return (
      <div className="mx-auto max-w-3xl px-6 py-16 text-center">
        <p className="text-sm text-rose-600 dark:text-rose-400">{error ?? 'Project not found.'}</p>
        <button
          type="button"
          onClick={onBack}
          className="mt-4 inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </button>
      </div>
    )
  }

  const tabs: { key: TabKey; label: string; count?: number }[] = [
    { key: 'papers', label: 'Papers', count: state.papers.length },
    { key: 'gaps', label: 'Gaps & Hypotheses', count: state.gaps.length },
    { key: 'methodology', label: 'Methodology' },
    { key: 'draft', label: 'Draft Editor' },
    { key: 'factcheck', label: 'Fact-Check', count: state.critic_issues.length },
  ]

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      {/* Workspace Command Header */}
      <div className="animate-fade-up mb-6 rounded-3xl border border-[#E6DFD5] bg-white/95 p-4 shadow-sm shadow-[#1E1916]/5 sm:p-5 dark:border-[#2A2420] dark:bg-[#171412]/95">
        <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-center">
          <div className="min-w-0 flex-1">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={onBack}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#7D7166] transition hover:text-copper-700 dark:text-[#9E9084] dark:hover:text-copper-300"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Projects
              </button>
              <span className="text-slate-300 dark:text-slate-700">/</span>
              <span className="font-mono text-[11px] text-slate-400">{projectId}</span>
              <span
                className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize ring-1 ring-inset ${STATUS_STYLE[state.status] ?? STATUS_STYLE.created}`}
              >
                {state.status.replace('_', ' ')}
              </span>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                revisions {state.revision_count}/2
              </span>
            </div>
            <h2 className="font-serif text-xl font-semibold leading-snug tracking-tight text-[#1E1916] sm:text-2xl dark:text-[#F5F0EA]">
              {state.topic}
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(state.status === 'created' || state.status === 'failed') && (
              <button
                type="button"
                onClick={handleStartOrRetry}
                className="btn-shimmer inline-flex h-8 items-center gap-1.5 rounded-lg bg-gradient-to-r from-copper-700 to-copper-500 px-3 text-xs font-semibold text-white shadow-sm shadow-copper-600/20 transition hover:-translate-y-0.5"
              >
                <Play className="h-3.5 w-3.5" />
                {state.status === 'failed' ? 'Resume Run' : 'Start Run'}
              </button>
            )}
            <button
              type="button"
              onClick={loadProject}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#E2DAD0] bg-white px-2.5 text-xs font-medium text-[#463D36] transition hover:border-copper-500/50 hover:text-copper-700 dark:border-[#2E2723] dark:bg-[#1A1614] dark:text-[#E8DFD5] dark:hover:text-copper-300"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
            <div className="hidden h-5 w-px bg-slate-200 sm:block dark:bg-slate-700" />
            <ExportBar projectId={projectId} disabled={!state.draft?.full_markdown} />
          </div>
        </div>
      </div>

      {/* 2-Zone Workbench: Left Pipeline Rail + Right Tabbed Workspace */}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[270px_minmax(0,1fr)]">
        <aside className="space-y-4 lg:sticky lg:top-20">
          <AgentTimeline nodeStatuses={state.node_statuses} events={events} />

          {state.source_warnings.length > 0 && (
            <div className="rounded-2xl border border-amber-200/90 bg-amber-50/80 p-3.5 text-xs text-amber-900 dark:border-amber-900/70 dark:bg-amber-950/30 dark:text-amber-200">
              <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" /> Source Notices ({state.source_warnings.length})
              </p>
              <ul className="list-disc space-y-1 pl-4 text-[11px] leading-snug opacity-90">
                {state.source_warnings.slice(0, 4).map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </aside>

        <section className="min-w-0 space-y-4">
          {state.status === 'awaiting_human' && tab !== 'gaps' && (
            <div className="animate-soft-glow flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              <span className="flex items-center gap-2 font-medium">
                <PauseCircle className="h-4 w-4 text-amber-600" />
                Paused at Human Checkpoint: review and confirm your research gaps to continue.
              </span>
              <button
                type="button"
                onClick={() => setTab('gaps')}
                className="rounded-lg bg-amber-600 px-3 py-1.5 font-semibold text-white hover:bg-amber-700"
              >
                Review Gaps
              </button>
            </div>
          )}

          {(error || state.error) && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
              {error ?? state.error}
            </div>
          )}

          {/* Clean Segmented Tab Bar */}
          <nav className="flex gap-1 overflow-x-auto rounded-2xl border border-[#E6DFD5] bg-white/95 p-1.5 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
            {tabs.map((t) => {
              const active = tab === t.key
              return (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setTab(t.key)}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition-all duration-200 ${
                    active
                      ? 'bg-gradient-to-r from-copper-700 to-copper-500 text-white shadow-sm shadow-copper-600/25'
                      : 'text-[#64584E] hover:bg-[#FAF7F2] hover:text-[#1E1916] dark:text-[#A99B8E] dark:hover:bg-[#231E1B] dark:hover:text-[#F5F0EA]'
                  }`}
                >
                  {t.label}
                  {typeof t.count === 'number' && t.count > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] ${
                        active
                          ? 'bg-white/20 text-white'
                          : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {t.count}
                    </span>
                  )}
                </button>
              )
            })}
          </nav>

          {/* Active Workspace Tab */}
          <div key={tab} className="animate-tab-in">
            {tab === 'papers' && <PapersTab papers={state.papers} onInspectPaper={openPaperDrawer} />}
            {tab === 'gaps' && (
              <GapsTab
                gaps={state.gaps}
                hypotheses={state.hypotheses}
                isCheckpoint={state.status === 'awaiting_human'}
                submitting={resumingGaps}
                onConfirmGaps={handleConfirmGaps}
                onOpenPaper={openPaperDrawer}
                onOpenChunk={openChunkDrawer}
              />
            )}
            {tab === 'methodology' && (
              <MethodologyTab methodology={state.methodology} onOpenPaper={openPaperDrawer} />
            )}
            {tab === 'draft' && (
              <DraftEditorTab
                draft={state.draft}
                onSaveDraft={handleSaveDraft}
                onClickCitation={openPaperDrawer}
              />
            )}
            {tab === 'factcheck' && (
              <FactCheckTab
                issues={state.critic_issues}
                onOpenChunk={openChunkDrawer}
                onOpenPaper={openPaperDrawer}
              />
            )}
          </div>
        </section>
      </div>

      <CitationDrawer
        open={drawerOpen}
        loading={drawerLoading}
        error={drawerError}
        paper={drawerPaper}
        chunks={drawerChunks}
        highlightChunkId={highlightChunkId}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  )
}
