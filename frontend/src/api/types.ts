/** TypeScript mirrors of the backend Pydantic models (`ResearchState` and API schemas). */

export type RunStatus = 'created' | 'running' | 'awaiting_human' | 'completed' | 'failed'
export type NodeStatus = 'waiting' | 'running' | 'done' | 'failed' | 'paused'
export type ClaimVerdict = 'supported' | 'partly_supported' | 'unsupported'

export interface PaperRecord {
  paper_id: string
  title: string
  authors: string[]
  year: number | null
  venue: string
  doi: string | null
  url: string
  pdf_url: string | null
  abstract: string
  source: string
  is_open_access: boolean
  is_user_upload: boolean
  relevance_score: number
  ingested_chunks: number
}

export interface PaperFinding {
  paper_id: string
  problem: string
  method: string
  dataset: string
  metrics: Record<string, string>
  results: string
  limitations: string
  supporting_chunk_ids: string[]
}

export interface ResearchGap {
  gap_id: string
  title: string
  description: string
  supporting_paper_ids: string[]
  supporting_chunk_ids: string[]
  selected: boolean
}

export interface Hypothesis {
  hypothesis_id: string
  gap_id: string
  statement: string
  testable_prediction: string
  supporting_paper_ids: string[]
  supporting_chunk_ids: string[]
}

export interface MethodologyPlan {
  datasets: string[]
  models: string[]
  baselines: string[]
  evaluation_metrics: string[]
  experiment_steps: string[]
  rationale: string
  comparison_table_headers: string[]
  comparison_table_rows: Record<string, string>[]
  comparison_table_md: string
}

export interface DraftReport {
  title: string
  abstract: string
  introduction: string
  literature_review: string
  research_gaps: string
  hypotheses: string
  proposed_methodology: string
  limitations: string
  comparison_table_md: string
  references_md: string
  flagged_notes_md: string
  full_markdown: string
}

export interface CriticIssue {
  issue_id: string
  kind: 'code' | 'claim'
  claim_text: string
  verdict: ClaimVerdict
  reason: string
  cited_paper_ids: string[]
  supporting_chunk_ids: string[]
  route_to: 'writer' | 'literature' | 'none'
}

export interface LogEntry {
  timestamp: string
  agent: string
  level: 'info' | 'warning' | 'error'
  message: string
}

export interface ResearchState {
  project_id: string
  topic: string
  search_queries: string[]
  papers: PaperRecord[]
  extracted_findings: PaperFinding[]
  gaps: ResearchGap[]
  hypotheses: Hypothesis[]
  methodology: MethodologyPlan | null
  draft: DraftReport | null
  critic_issues: CriticIssue[]
  revision_count: number
  status: RunStatus
  logs: LogEntry[]
  selected_gap_ids: string[]
  source_warnings: string[]
  node_statuses: Record<string, NodeStatus>
  missing_evidence_queries: string[]
  error: string | null
}

export interface ProjectSummary {
  project_id: string
  topic: string
  status: RunStatus
  paper_count: number
  revision_count: number
  has_draft: boolean
  created_at: string
  updated_at: string
}

export interface StreamEvent {
  id?: number
  project_id: string
  agent: string
  event_type: string
  level: 'info' | 'warning' | 'error'
  message: string
  payload: Record<string, unknown>
  created_at: string
}

export interface ProjectDetailResponse {
  project_id: string
  topic: string
  status: RunStatus
  state: ResearchState
  events: StreamEvent[]
  is_running_task: boolean
  created_at: string
  updated_at: string
}

export interface ChunkRecord {
  chunk_id: string
  paper_id: string
  page: number
  source_type: string
  text: string
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  service: string
  sqlite: { ok: boolean; detail: string }
  chromadb: { ok: boolean; path: string }
  llm: { provider: string; model: string; api_key_configured: boolean }
  paper_sources: Record<string, { enabled: boolean; api_key_configured: boolean }>
}
