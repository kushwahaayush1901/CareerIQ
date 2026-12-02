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
