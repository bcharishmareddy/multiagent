import type { MethodologyPlan } from '../api/types'

interface MethodologyTabProps {
  methodology: MethodologyPlan | null
  onOpenPaper: (paperId: string) => void
}

function TagCard({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="card-lift rounded-2xl border border-[#E6DFD5] bg-white/95 p-4 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        {title}
      </h4>
      {items.length === 0 ? (
        <p className="text-xs text-slate-400">Not specified.</p>
      ) : (
        <ul className="flex flex-wrap gap-1.5">
          {items.map((item) => (
            <li
              key={item}
              className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs text-slate-800 dark:bg-slate-800 dark:text-slate-200"
            >
              {item}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function MethodologyTab({ methodology, onOpenPaper }: MethodologyTabProps) {
  if (!methodology) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        Proposed methodology and the Python-generated metric comparison table will appear after gap approval.
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <TagCard title="Datasets" items={methodology.datasets} />
        <TagCard title="Candidate Models" items={methodology.models} />
        <TagCard title="Baselines" items={methodology.baselines} />
        <TagCard title="Evaluation Metrics" items={methodology.evaluation_metrics} />
      </div>

      <div className="rounded-2xl border border-[#E6DFD5] bg-white/95 p-5 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          Experiment Plan
        </h4>
        <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-slate-700 dark:text-slate-200">
          {methodology.experiment_steps.map((step, idx) => (
            <li key={idx}>{step}</li>
          ))}
        </ol>
        {methodology.rationale && (
          <p className="mt-4 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-600 dark:bg-slate-950 dark:text-slate-300">
            <span className="font-semibold">Rationale:</span> {methodology.rationale}
          </p>
        )}
      </div>

      <div className="rounded-2xl border border-[#E6DFD5] bg-white/95 p-5 shadow-xs dark:border-[#2A2420] dark:bg-[#171412]/95">
        <div className="mb-3 flex items-center justify-between">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Reported Metrics Comparison (Built by Python Code)
          </h4>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800">
                {methodology.comparison_table_headers.map((h) => (
                  <th key={h} className="whitespace-nowrap px-3 py-2 font-semibold text-slate-700 dark:text-slate-200">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {methodology.comparison_table_rows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  {methodology.comparison_table_headers.map((h) => {
                    const val = row[h] ?? 'not reported'
                    if (h === 'Paper') {
                      const pid = val.replace(/[[\]]/g, '')
                      return (
                        <td key={h} className="whitespace-nowrap px-3 py-2">
                          <button
                            type="button"
                            onClick={() => onOpenPaper(pid)}
                            className="font-mono font-semibold text-copper-700 hover:underline dark:text-copper-400"
                          >
                            {val}
                          </button>
                        </td>
                      )
                    }
                    return (
                      <td
                        key={h}
                        className={`px-3 py-2 ${
                          val === 'not reported' ? 'italic text-slate-400' : 'text-slate-700 dark:text-slate-200'
                        }`}
                      >
                        {val}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
