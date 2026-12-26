import { Download } from 'lucide-react'
import { apiUrl } from '../api/client'

interface ExportBarProps {
  projectId: string
  disabled: boolean
}

const FORMATS: { key: string; label: string }[] = [
  { key: 'markdown', label: 'Markdown (.md)' },
  { key: 'docx', label: 'DOCX' },
  { key: 'pdf', label: 'PDF' },
  { key: 'bibtex', label: 'BibTeX (.bib)' },
]

export function ExportBar({ projectId, disabled }: ExportBarProps) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {FORMATS.map((fmt) => (
        <a
          key={fmt.key}
          href={disabled ? undefined : apiUrl(`/api/projects/${encodeURIComponent(projectId)}/export/${fmt.key}`)}
          onClick={(e) => {
            if (disabled) e.preventDefault()
          }}
          aria-disabled={disabled}
          className={`inline-flex h-8 items-center gap-1 rounded-lg border px-2.5 text-[11px] font-medium transition duration-200 ${
            disabled
              ? 'cursor-not-allowed border-[#EAE2D9] text-[#B5A89B] dark:border-[#2A2420] dark:text-[#574C43]'
              : 'border-[#E2DAD0] bg-[#FAF7F2] text-[#3A322C] hover:-translate-y-0.5 hover:border-copper-500/60 hover:bg-copper-50 hover:text-copper-700 dark:border-[#2E2723] dark:bg-[#1A1614] dark:text-[#E8DFD5] dark:hover:border-copper-400/60 dark:hover:bg-copper-950/40 dark:hover:text-copper-300'
          }`}
        >
          <Download className="h-3.5 w-3.5" />
          {fmt.label}
        </a>
      ))}
    </div>
  )
}
