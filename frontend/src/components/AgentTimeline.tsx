import { useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Circle,
  Loader2,
  PauseCircle,
  Terminal,
} from 'lucide-react'
import type { NodeStatus, StreamEvent } from '../api/types'

const STEPS: { key: string; label: string; hint: string }[] = [
  { key: 'literature', label: 'Literature', hint: 'Search & dedupe' },
  { key: 'knowledge_base', label: 'Knowledge Base', hint: 'Chunk & embed' },
  { key: 'analysis', label: 'Analysis', hint: 'Findings & gaps' },
  { key: 'human_checkpoint', label: 'Gap Review', hint: 'Your approval' },
  { key: 'methodology', label: 'Methodology', hint: 'Plan & metrics' },
  { key: 'writer', label: 'Writer', hint: 'Cited draft' },
  { key: 'critic', label: 'Critic', hint: 'Fact-check' },
]

interface AgentTimelineProps {
  nodeStatuses: Record<string, NodeStatus>
  events: StreamEvent[]
}

function StatusIcon({ status }: { status: NodeStatus }) {
  switch (status) {
    case 'done':
      return <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
    case 'running':
      return <Loader2 className="h-4 w-4 animate-spin text-copper-600 dark:text-copper-400" />
    case 'paused':
      return <PauseCircle className="h-4 w-4 text-amber-500" />
    case 'failed':
      return <AlertCircle className="h-4 w-4 text-rose-500" />
    default:
      return <Circle className="h-4 w-4 text-[#D3C9BE] dark:text-[#443B34]" />
  }
}

export function AgentTimeline({ nodeStatuses, events }: AgentTimelineProps) {
  const [showLogs, setShowLogs] = useState(true)
  const completedCount = STEPS.filter((s) => nodeStatuses[s.key] === 'done').length
  const anyRunning = STEPS.some((s) => nodeStatuses[s.key] === 'running')
  const progressPct = Math.round((completedCount / STEPS.length) * 100)

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-[#E6DFD5] bg-white/95 p-4 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="font-mono text-[10px] font-semibold uppercase tracking-widest text-[#8B7D71]">
            Agent Pipeline
          </h3>
          <span className="font-mono text-[10px] font-semibold text-copper-700 dark:text-copper-400">
            {completedCount}/{STEPS.length} • {progressPct}%
          </span>
        </div>
        <div className="mb-3.5 h-1.5 w-full overflow-hidden rounded-full bg-[#EFE9E1] dark:bg-[#2A2420]">
          <div
            style={{ width: `${Math.max(progressPct, anyRunning ? 10 : 0)}%` }}
            className={`h-full rounded-full transition-all duration-700 ease-out ${
              anyRunning
                ? 'animate-bar-shimmer'
                : progressPct === 100
                  ? 'bg-emerald-500'
                  : 'bg-gradient-to-r from-copper-600 to-amber-500'
            }`}
          />
        </div>
        <ol className="relative space-y-1">
          {STEPS.map((step, idx) => {
            const status: NodeStatus = nodeStatuses[step.key] ?? 'waiting'
            const isLast = idx === STEPS.length - 1
            const badgeStyle =
              status === 'done'
                ? 'text-emerald-700 dark:text-emerald-400'
                : status === 'running'
                  ? 'text-copper-700 dark:text-copper-300 font-semibold'
                  : status === 'paused'
                    ? 'text-amber-700 dark:text-amber-300 font-semibold'
                    : status === 'failed'
                      ? 'text-rose-600 dark:text-rose-400 font-semibold'
                      : 'text-[#A39689] dark:text-[#6C5F55]'

            return (
              <li
                key={step.key}
                className={`relative flex items-start gap-3 rounded-xl px-2.5 py-2 transition duration-300 ${
                  status === 'running'
                    ? 'bg-copper-50/90 dark:bg-copper-950/40'
                    : status === 'paused'
                      ? 'animate-soft-glow bg-amber-50/90 dark:bg-amber-950/35'
                      : ''
                }`}
              >
                {!isLast && (
                  <span
                    aria-hidden="true"
                    className={`absolute left-[17px] top-7 h-[calc(100%-8px)] w-[2px] rounded-full ${
                      status === 'running'
                        ? 'beam-active'
                        : status === 'done'
                          ? 'bg-emerald-400/70 dark:bg-emerald-700'
                          : 'bg-[#E8E0D6] dark:bg-[#2A2420]'
                    }`}
                  />
                )}
                <span
                  className={`relative z-10 mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white dark:bg-[#171412] ${
                    status === 'running' ? 'animate-pulse-ring' : ''
                  }`}
                >
                  <StatusIcon status={status} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-xs font-semibold text-[#1E1916] dark:text-[#F5F0EA]">
                      {step.label}
                    </p>
                    <span className={`text-[10px] capitalize ${badgeStyle}`}>{status}</span>
                  </div>
                  <p className="text-[11px] text-[#7D7166] dark:text-[#9E9084]">{step.hint}</p>
                </div>
              </li>
            )
          })}
        </ol>
      </div>

      <div className="overflow-hidden rounded-2xl border border-[#E6DFD5] bg-white/95 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
        <button
          type="button"
          onClick={() => setShowLogs((v) => !v)}
          className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-semibold text-[#3A322C] transition hover:bg-[#FAF7F2] dark:text-[#E8DFD5] dark:hover:bg-[#1E1A17]"
        >
          <span className="inline-flex items-center gap-1.5">
            <Terminal className="h-3.5 w-3.5 text-copper-600 dark:text-copper-400" />
            Activity Log ({events.length})
          </span>
          {showLogs ? <ChevronUp className="h-3.5 w-3.5 text-[#8B7D71]" /> : <ChevronDown className="h-3.5 w-3.5 text-[#8B7D71]" />}
        </button>

        {showLogs && (
          <div className="max-h-56 overflow-y-auto border-t border-[#EFE9E1] bg-[#FAF7F2] p-3 font-mono text-[10.5px] leading-relaxed dark:border-[#2A2420] dark:bg-[#0F0D0C]">
            {events.length === 0 ? (
              <p className="text-[#9C8E82]">Waiting for live events…</p>
            ) : (
              <ul className="space-y-1.5">
                {events.slice().reverse().map((evt, idx) => (
                  <li
                    key={`${evt.created_at}-${idx}`}
                    className={`animate-fade-in ${
                      evt.level === 'error'
                        ? 'text-rose-600 dark:text-rose-400'
                        : evt.level === 'warning'
                          ? 'text-amber-700 dark:text-amber-400'
                          : 'text-[#4D433B] dark:text-[#CFC3B7]'
                    }`}
                  >
                    <span className="text-[#9C8E82]">
                      {new Date(evt.created_at).toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                        second: '2-digit',
                      })}
                    </span>{' '}
                    <span className="font-semibold text-copper-700 dark:text-copper-400">
                      {evt.agent}
                    </span>{' '}
                    {evt.message}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
