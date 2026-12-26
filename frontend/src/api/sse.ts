/** Small helper wrapping browser EventSource for live backend SSE progress events. */

import { apiUrl } from './client'
import type { StreamEvent } from './types'

export function subscribeProjectEvents(
  projectId: string,
  onEvent: (event: StreamEvent) => void,
  onError?: () => void,
): () => void {
  const url = apiUrl(`/api/projects/${encodeURIComponent(projectId)}/events`)
  const es = new EventSource(url)

  es.addEventListener('progress', (raw) => {
    try {
      const parsed = JSON.parse((raw as MessageEvent).data) as StreamEvent
      onEvent(parsed)
    } catch {
      // ignore malformed frames
    }
  })

  es.onerror = () => {
    onError?.()
  }

  return () => {
    es.close()
  }
}
