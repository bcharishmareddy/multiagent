import { useRef, useState } from 'react'
import { FileText, Upload, X } from 'lucide-react'

interface PdfUploaderProps {
  files: File[]
  onChange: (files: File[]) => void
  maxMb?: number
}

export function PdfUploader({ files, onChange, maxMb = 20 }: PdfUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [dragActive, setDragActive] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return
    const next = [...files]
    let errMsg: string | null = null

    for (const file of Array.from(incoming)) {
      if (!file.name.toLowerCase().endsWith('.pdf')) {
        errMsg = `Skipped "${file.name}": only PDF files are allowed.`
        continue
      }
      if (file.size > maxMb * 1024 * 1024) {
        errMsg = `Skipped "${file.name}": exceeds ${maxMb} MB limit.`
        continue
      }
      if (!next.some((f) => f.name === file.name && f.size === file.size)) {
        next.push(file)
      }
    }
    setError(errMsg)
    onChange(next)
  }

  const removeAt = (index: number) => {
    onChange(files.filter((_, i) => i !== index))
  }

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragActive(false)
          addFiles(e.dataTransfer.files)
        }}
        onClick={() => inputRef.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-5 text-center transition duration-200 ${
          dragActive
            ? 'scale-[1.01] border-copper-500 bg-copper-50/70 dark:bg-copper-950/35'
            : 'border-[#DED5CA] bg-[#FAF7F2]/70 hover:border-copper-400 dark:border-[#322A25] dark:bg-[#0F0D0C] dark:hover:border-copper-500/60'
        }`}
      >
        <Upload className="h-5 w-5 text-copper-600 dark:text-copper-400" />
        <p className="mt-1.5 text-xs font-medium text-[#3A322C] dark:text-[#E8DFD5]">
          Drop starter PDFs here, or <span className="font-semibold text-copper-700 dark:text-copper-400">browse</span>
        </p>
        <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
          Optional • PDF only • Max {maxMb} MB each
        </p>
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          multiple
          className="hidden"
          onChange={(e) => addFiles(e.target.files)}
        />
      </div>

      {error && <p className="text-xs text-rose-600 dark:text-rose-400">{error}</p>}

      {files.length > 0 && (
        <ul className="space-y-1.5">
          {files.map((file, idx) => (
            <li
              key={`${file.name}-${file.size}`}
              className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <span className="flex items-center gap-2 truncate">
                <FileText className="h-4 w-4 shrink-0 text-copper-600 dark:text-copper-400" />
                <span className="truncate font-medium">{file.name}</span>
                <span className="text-slate-400">({(file.size / 1024 / 1024).toFixed(2)} MB)</span>
              </span>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  removeAt(idx)
                }}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-rose-500 dark:hover:bg-slate-800"
                aria-label={`Remove ${file.name}`}
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
