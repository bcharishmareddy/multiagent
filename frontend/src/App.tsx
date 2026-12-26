import { useEffect, useState } from 'react'
import { Microscope } from 'lucide-react'
import { fetchHealth } from './api/client'
import type { HealthResponse } from './api/types'
import { ThemeToggle } from './components/ThemeToggle'
import { HomePage } from './pages/HomePage'
import { ProjectPage } from './pages/ProjectPage'

export function App() {
  const [dark, setDark] = useState<boolean>(() => localStorage.getItem('theme') === 'dark')
  const [activeProjectId, setActiveProjectId] = useState<string | null>(() => {
    const hash = window.location.hash.replace('#', '')
    return hash.startsWith('project/') ? hash.slice('project/'.length) : null
  })
  const [health, setHealth] = useState<HealthResponse | null>(null)

  useEffect(() => {
    const root = document.documentElement
    if (dark) {
      root.classList.add('dark')
      localStorage.setItem('theme', 'dark')
    } else {
      root.classList.remove('dark')
      localStorage.setItem('theme', 'light')
    }
  }, [dark])

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  const openProject = (id: string) => {
    setActiveProjectId(id)
    window.location.hash = `project/${id}`
  }

  const goHome = () => {
    setActiveProjectId(null)
    window.location.hash = ''
  }

  return (
    <div className="relative min-h-screen overflow-x-clip bg-[#FAF7F2] text-[#1E1916] dark:bg-[#0F0D0C] dark:text-[#F5F0EA]">
      {/* Subtle drifting ambient copper & champagne glow orbs */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="animate-aurora absolute -top-32 -left-24 h-96 w-96 rounded-full bg-[#C2522C]/10 blur-3xl dark:bg-[#E87B54]/10" />
        <div className="animate-aurora-slow absolute top-1/3 -right-28 h-[28rem] w-[28rem] rounded-full bg-[#D49A45]/10 blur-3xl dark:bg-[#D49A45]/8" />
        <div className="animate-aurora absolute -bottom-32 left-1/3 h-80 w-80 rounded-full bg-[#C2522C]/7 blur-3xl dark:bg-[#A24020]/10" />
      </div>

      <header className="sticky top-0 z-30 border-b border-[#E6DFD5]/80 bg-[#FAF7F2]/80 backdrop-blur-md dark:border-[#2A2420]/80 dark:bg-[#0F0D0C]/80">
        <div className="mx-auto flex h-15 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          <button
            type="button"
            onClick={goHome}
            className="group flex items-center gap-2.5 text-left transition"
          >
            <div className="animate-float flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-copper-600 via-copper-500 to-amber-500 text-white shadow-md shadow-copper-600/20 transition duration-300 group-hover:scale-105 group-hover:rotate-3">
              <Microscope className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-baseline gap-2">
                <h1 className="font-serif text-base font-bold tracking-tight text-[#1E1916] dark:text-[#F5F0EA]">
                  SciAgent
                </h1>
                <span className="hidden font-mono text-[10px] uppercase tracking-widest text-copper-700/80 sm:inline dark:text-copper-400/90">
                  Studio
                </span>
              </div>
              <p className="hidden text-[10px] text-[#7D7166] sm:block dark:text-[#9E9084]">
                Autonomous Literature &amp; Verification Lab
              </p>
            </div>
          </button>

          <div className="flex items-center gap-2.5">
            {health && (
              <span className="hidden items-center gap-2 rounded-full border border-[#E2DAD0] bg-white/80 px-3 py-1 font-mono text-[10px] font-medium text-[#544A41] shadow-xs md:inline-flex dark:border-[#2E2723] dark:bg-[#1A1614]/80 dark:text-[#D5C9BD]">
                <span className="relative flex h-2 w-2">
                  <span
                    className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${
                      health.status === 'ok' ? 'bg-emerald-500' : 'bg-amber-500'
                    }`}
                  />
                  <span
                    className={`relative inline-flex h-2 w-2 rounded-full ${
                      health.status === 'ok' ? 'bg-emerald-600' : 'bg-amber-500'
                    }`}
                  />
                </span>
                {health.llm.model}
              </span>
            )}
            <ThemeToggle dark={dark} onToggle={() => setDark((prev) => !prev)} />
          </div>
        </div>
      </header>

      <main className="relative z-10">
        {activeProjectId ? (
          <ProjectPage projectId={activeProjectId} onBack={goHome} />
        ) : (
          <HomePage onOpenProject={openProject} />
        )}
      </main>
    </div>
  )
}

export default App
