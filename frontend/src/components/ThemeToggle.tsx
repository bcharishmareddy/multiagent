import { Moon, Sun } from 'lucide-react'

interface ThemeToggleProps {
  dark: boolean
  onToggle: () => void
}

export function ThemeToggle({ dark, onToggle }: ThemeToggleProps) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
      className="group inline-flex h-8 items-center gap-1.5 rounded-full border border-[#E2DAD0] bg-white px-3 text-xs font-medium text-[#3A322C] shadow-xs transition duration-200 hover:border-copper-500/60 hover:text-copper-700 dark:border-[#2E2723] dark:bg-[#1A1614] dark:text-[#E8DFD5] dark:hover:border-copper-400/60 dark:hover:text-copper-300"
    >
      {dark ? (
        <Sun className="h-3.5 w-3.5 text-amber-400 transition duration-300 group-hover:rotate-45" />
      ) : (
        <Moon className="h-3.5 w-3.5 text-[#786A5F] transition duration-300 group-hover:-rotate-12 group-hover:text-copper-600" />
      )}
      <span>{dark ? 'Light' : 'Dark'}</span>
    </button>
  )
}
