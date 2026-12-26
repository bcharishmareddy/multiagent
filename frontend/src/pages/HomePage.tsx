import { useEffect, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  Clock,
  Database,
  FileText,
  Loader2,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserCheck,
  Zap,
} from 'lucide-react'
import { createProject, deleteProject, listProjects, startRun, uploadPdfs } from '../api/client'
import type { ProjectSummary } from '../api/types'
import { PdfUploader } from '../components/PdfUploader'

interface HomePageProps {
  onOpenProject: (projectId: string) => void
}

const STATUS_BADGE: Record<string, string> = {
  created: 'bg-stone-100 text-stone-600 ring-stone-200 dark:bg-stone-800/80 dark:text-stone-300 dark:ring-stone-700',
  running: 'bg-copper-50 text-copper-700 ring-copper-200 dark:bg-copper-950/70 dark:text-copper-300 dark:ring-copper-800/70',
  awaiting_human: 'bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:ring-amber-800/70',
  completed: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800/70',
  failed: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-800/70',
}

const CAPABILITIES = [
  { icon: BookOpen, label: '4 Scholarly APIs' },
  { icon: Database, label: 'Local ChromaDB RAG' },
  { icon: UserCheck, label: 'Human Checkpoint' },
  { icon: ShieldCheck, label: 'Claim Verification' },
]

export function HomePage({ onOpenProject }: HomePageProps) {
  const [topic, setTopic] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [fastMode, setFastMode] = useState(true)
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [loadingList, setLoadingList] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refresh = () => {
    setLoadingList(true)
    listProjects()
      .then((rows) => {
        setProjects(rows)
        setError(null)
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Failed to load past projects.')
      })
      .finally(() => setLoadingList(false))
  }

  useEffect(() => {
    refresh()
  }, [])

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault()
    const clean = topic.trim()
    if (clean.length < 3) {
      setError('Please enter a research topic or question (at least 3 characters).')
      return
    }

    setSubmitting(true)
    setError(null)
    try {
      const { project_id } = await createProject(clean)
      if (files.length > 0) {
        await uploadPdfs(project_id, files)
      }
      await startRun(project_id, fastMode)
      onOpenProject(project_id)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to start research project.')
      setSubmitting(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await deleteProject(id)
      setProjects((prev) => prev.filter((p) => p.project_id !== id))
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to delete project.')
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:py-12">
      {/* Editorial Hero */}
      <div className="animate-fade-up mb-9 flex flex-col justify-between gap-5 border-b border-[#E6DFD5] pb-7 md:flex-row md:items-end dark:border-[#2A2420]">
        <div className="max-w-2xl">
          <span className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-copper-200 bg-copper-50 px-3 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-widest text-copper-700 dark:border-copper-800/70 dark:bg-copper-950/60 dark:text-copper-300">
            <Sparkles className="h-3 w-3" /> Multi-Agent Research Studio
          </span>
          <h2 className="mt-2 font-serif text-3xl font-semibold leading-tight tracking-tight text-[#1E1916] sm:text-4xl dark:text-[#F5F0EA]">
            Turn a question into a{' '}
            <span className="animate-text-shimmer bg-gradient-to-r from-copper-700 via-amber-500 to-copper-600 bg-clip-text italic text-transparent">
              verified
            </span>{' '}
            research brief
          </h2>
          <p className="mt-2.5 text-sm leading-relaxed text-[#64584E] dark:text-[#A99B8E]">
            Search real scholarly papers, ground claims in local vector chunks, pause to pick your
            research gaps, and export a fact-checked manuscript.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {CAPABILITIES.map(({ icon: Icon, label }, idx) => (
            <span
              key={label}
              style={{ animationDelay: `${idx * 70}ms` }}
              className="animate-fade-up card-lift inline-flex items-center gap-1.5 rounded-full border border-[#E2DAD0] bg-white/90 px-3 py-1.5 text-[11px] font-medium text-[#463D36] shadow-xs dark:border-[#2E2723] dark:bg-[#171412] dark:text-[#DFD4C8]"
            >
              <Icon className="h-3.5 w-3.5 text-copper-600 dark:text-copper-400" />
              {label}
            </span>
          ))}
        </div>
      </div>

      {/* 2-Column Split Studio */}
      <div className="grid grid-cols-1 items-start gap-7 lg:grid-cols-12">
        {/* Left: Composer */}
        <section className="animate-fade-up delay-150 rounded-3xl border border-[#E6DFD5] bg-white/95 p-6 shadow-sm shadow-[#1E1916]/5 sm:p-7 lg:col-span-7 dark:border-[#2A2420] dark:bg-[#171412]/95 dark:shadow-black/30">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-serif text-lg font-semibold text-[#1E1916] dark:text-[#F5F0EA]">
                Start a New Run
              </h3>
              <p className="text-xs text-[#7D7166] dark:text-[#9E9084]">
                Enter a research topic and optionally attach starter PDFs.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setTopic('Using deep learning to detect plant diseases from leaf images')}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-copper-200 bg-copper-50 px-3 py-1.5 text-[11px] font-semibold text-copper-700 transition duration-200 hover:-translate-y-0.5 hover:bg-copper-100 dark:border-copper-800/80 dark:bg-copper-950/60 dark:text-copper-300 dark:hover:bg-copper-900/60"
            >
              <Sparkles className="h-3 w-3" /> Demo Topic
            </button>
          </div>

          <form onSubmit={handleStart} className="space-y-4">
            <div>
              <label
                htmlFor="topic"
                className="mb-1.5 block font-mono text-[10px] font-semibold uppercase tracking-widest text-[#7D7166] dark:text-[#9E9084]"
              >
                Research Topic or Question
              </label>
              <textarea
                id="topic"
                rows={4}
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. Using deep learning to detect plant diseases from leaf images"
                className="w-full rounded-2xl border border-[#E2DAD0] bg-[#FAF7F2]/70 px-4 py-3 text-sm text-[#1E1916] placeholder:text-[#A39689] transition duration-200 focus:border-copper-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-copper-500/12 dark:border-[#322A25] dark:bg-[#0F0D0C] dark:text-[#F5F0EA] dark:placeholder:text-[#6E6156] dark:focus:border-copper-400 dark:focus:bg-[#141110]"
              />
            </div>

            <PdfUploader files={files} onChange={setFiles} />

            <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-[#E6DFD5] bg-[#FAF7F2]/80 px-4 py-3 text-xs text-[#463D36] transition hover:border-copper-400/50 dark:border-[#2A2420] dark:bg-[#0F0D0C]/80 dark:text-[#D9CEC2]">
              <input
                type="checkbox"
                checked={fastMode}
                onChange={(e) => setFastMode(e.target.checked)}
                className="h-4 w-4 rounded accent-copper-600"
              />
              <span className="flex items-center gap-1.5">
                <Zap className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                <span>
                  <strong className="font-semibold">Fast demo mode</strong> — uses abstracts for web
                  papers (uploaded PDFs parsed in full)
                </span>
              </span>
            </label>

            {error && (
              <div className="animate-fade-in flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex justify-end pt-1">
              <button
                type="submit"
                disabled={submitting}
                className="btn-shimmer btn-press inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-copper-700 via-copper-600 to-copper-500 px-6 py-3 text-sm font-semibold text-white shadow-md shadow-copper-600/25 transition duration-200 hover:-translate-y-0.5 hover:shadow-lg hover:shadow-copper-600/30 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" /> Launching Agents…
                  </>
                ) : (
                  <>
                    Start Research Run <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </div>
          </form>
        </section>

        {/* Right: Recent Projects Sidebar */}
        <aside className="animate-fade-up delay-225 rounded-3xl border border-[#E6DFD5] bg-white/95 p-5 shadow-sm shadow-[#1E1916]/5 lg:sticky lg:top-22 lg:col-span-5 dark:border-[#2A2420] dark:bg-[#171412]/95 dark:shadow-black/30">
          <div className="mb-4 flex items-center justify-between border-b border-[#EFE9E1] pb-3 dark:border-[#2A2420]">
            <div>
              <h3 className="font-serif text-base font-semibold text-[#1E1916] dark:text-[#F5F0EA]">
                Recent Workspaces
              </h3>
              <p className="font-mono text-[10px] uppercase tracking-wider text-[#8B7D71]">
                {projects.length} saved run{projects.length === 1 ? '' : 's'}
              </p>
            </div>
            {loadingList && <Loader2 className="h-4 w-4 animate-spin text-copper-600" />}
          </div>

          {!loadingList && projects.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#DED5CA] bg-[#FAF7F2]/70 px-4 py-12 text-center dark:border-[#2E2723] dark:bg-[#0F0D0C]/60">
              <FileText className="mx-auto h-6 w-6 text-[#C4B7A9] dark:text-[#574C43]" />
              <p className="mt-2.5 text-xs font-medium text-[#5C5046] dark:text-[#B3A598]">
                No saved workspaces yet
              </p>
              <p className="mt-0.5 text-[11px] text-[#8B7D71]">
                Your past research runs appear here for instant resume.
              </p>
            </div>
          ) : (
            <div className="max-h-[480px] space-y-2.5 overflow-y-auto pr-1">
              {projects.map((p, idx) => (
                <div
                  key={p.project_id}
                  style={{ animationDelay: `${idx * 55}ms` }}
                  className="animate-fade-up card-lift group rounded-2xl border border-[#EAE2D9] bg-[#FAF7F2]/60 p-3.5 hover:border-copper-400/60 hover:bg-white hover:shadow-md dark:border-[#2A2420] dark:bg-[#0F0D0C]/65 dark:hover:border-copper-500/50 dark:hover:bg-[#1E1A17]"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize ring-1 ring-inset ${STATUS_BADGE[p.status] ?? STATUS_BADGE.created}`}
                    >
                      {p.status.replace('_', ' ')}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleDelete(p.project_id)}
                      aria-label={`Delete project ${p.topic}`}
                      className="rounded-md p-1 text-[#9C8E82] opacity-70 transition hover:bg-rose-50 hover:text-rose-600 hover:opacity-100 dark:hover:bg-rose-950/50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <button
                    type="button"
                    onClick={() => onOpenProject(p.project_id)}
                    className="mt-2 block w-full text-left"
                  >
                    <p className="line-clamp-2 text-xs font-semibold leading-snug text-[#1E1916] transition group-hover:text-copper-700 dark:text-[#F5F0EA] dark:group-hover:text-copper-300">
                      {p.topic}
                    </p>
                    <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#7D7166] dark:text-[#9E9084]">
                      <span className="flex items-center gap-3">
                        <span className="inline-flex items-center gap-1">
                          <FileText className="h-3 w-3" /> {p.paper_count}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" /> {new Date(p.updated_at).toLocaleDateString()}
                        </span>
                      </span>
                      <span className="inline-flex items-center gap-1 font-semibold text-copper-700 dark:text-copper-400">
                        Open <ArrowRight className="h-3 w-3 transition group-hover:translate-x-1" />
                      </span>
                    </div>
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
