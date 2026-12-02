export type HealthStatus = 'healthy' | 'degraded' | 'unhealthy';

export type DatabaseStatus = 'connected' | 'unavailable';

export interface DatabaseHealth {
  status: DatabaseStatus;
  engine: string;
  journal_mode: string;
  is_wal: boolean;
  busy_timeout_ms: number;
}

export interface ConfiguredModels {
  default_model: string;
  reasoning_model: string;
  thinking_level: string;
  embedding_model: string;
}

export interface HealthResponse {
  status: HealthStatus;
  app_name: string;
  version: string;
  environment: string;
  database: DatabaseHealth;
  models_configured: ConfiguredModels;
  timestamp: string;
}

export interface APIResponse<T> {
  success: boolean;
  message: string;
  data: T | null;
  error: string | null;
}

export type RAGDocumentStatus = 'ACTIVE' | 'PENDING_DELETION' | 'DELETED' | 'DELETION_FAILED';

export interface RAGDocument {
  id: number;
  collection_id: number | null;
  title: string;
  file_name: string;
  file_hash: string;
  status: RAGDocumentStatus | string;
  error_message: string | null;
  total_chunks: number;
  created_at: string;
}

export interface RAGDocumentDeletionResult {
  document_id: number;
  file_name: string;
  status: string;
  vectors_cleaned: boolean;
  file_cleaned: boolean;
  db_cleaned: boolean;
}

export interface RAGCitation {
  source_number: number;
  document_id: number;
  document_title: string;
  file_name: string;
  page_number: number | null;
  section_name: string | null;
  chunk_index: number;
  similarity_score: number;
  snippet: string;
}

export type RAGActionType =
  | 'qa'
  | 'summarize'
  | 'explain'
  | 'important_points'
  | 'study_notes'
  | 'practice_questions'
  | 'key_info';

export interface ChatHistoryTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface RAGQueryResponse {
  query: string;
  answer: string;
  citations: RAGCitation[];
  insufficient_context: boolean;
  model_used: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  action?: RAGActionType;
  actionLabel?: string;
  citations?: RAGCitation[];
  insufficientContext?: boolean;
  modelUsed?: string;
  timestamp: string;
}
