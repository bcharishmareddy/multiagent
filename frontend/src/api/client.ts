/** Typed REST API client covering health, projects, uploads, checkpoint resume, chunks, and draft autosave. */

import type {
  ChunkRecord,
  DraftReport,
  HealthResponse,
  PaperRecord,
  ProjectDetailResponse,
  ProjectSummary,
  ResearchGap,
  ResearchState,
} from './types'

// If a stale Railway URL is still set in Vercel env vars, fall back to the same-origin /api proxy.
const rawApiBase = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
const API_BASE = rawApiBase.includes('up.railway.app') ? '' : rawApiBase

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const err = (await res.json()) as { detail?: string }
      if (err.detail) detail = err.detail
    } catch {
      // keep default status error
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export async function fetchHealth(): Promise<HealthResponse> {
  return handleJson(await fetch(apiUrl('/api/health')))
}

export async function listProjects(): Promise<ProjectSummary[]> {
  return handleJson(await fetch(apiUrl('/api/projects')))
}

export async function createProject(topic: string): Promise<{ project_id: string; state: ResearchState }> {
  return handleJson(
    await fetch(apiUrl('/api/projects'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic }),
    }),
  )
}

export async function getProject(projectId: string): Promise<ProjectDetailResponse> {
  return handleJson(await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}`)))
}

export async function deleteProject(projectId: string): Promise<void> {
  await handleJson(
    await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}`), { method: 'DELETE' }),
  )
}

export async function uploadPdfs(projectId: string, files: File[]): Promise<{ paper_count: number }> {
  const form = new FormData()
  for (const file of files) {
    form.append('files', file)
  }
  return handleJson(
    await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/upload`), {
      method: 'POST',
      body: form,
    }),
  )
}

export async function startRun(projectId: string, fastMode = false): Promise<{ status: string }> {
  return handleJson(
    await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/run`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fast_mode: fastMode }),
    }),
  )
}

export async function selectGapsAndResume(
  projectId: string,
  gaps: ResearchGap[],
  selectedGapIds: string[],
): Promise<{ status: string }> {
  return handleJson(
    await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/select-gaps`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gaps, selected_gap_ids: selectedGapIds }),
    }),
  )
}

export async function fetchChunk(
  projectId: string,
  chunkId: string,
): Promise<{ chunk: ChunkRecord; paper: PaperRecord | null }> {
  return handleJson(
    await fetch(
      apiUrl(`/api/projects/${encodeURIComponent(projectId)}/chunks/${encodeURIComponent(chunkId)}`),
    ),
  )
}

export async function fetchPaperChunks(
  projectId: string,
  paperId: string,
): Promise<{ paper: PaperRecord; chunks: ChunkRecord[] }> {
  return handleJson(
    await fetch(
      apiUrl(
        `/api/projects/${encodeURIComponent(projectId)}/papers/${encodeURIComponent(paperId)}/chunks`,
      ),
    ),
  )
}

export async function saveDraft(
  projectId: string,
  fullMarkdown: string,
): Promise<{ saved: boolean; draft: DraftReport }> {
  return handleJson(
    await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/draft`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_markdown: fullMarkdown }),
    }),
  )
}
