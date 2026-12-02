import React, { useCallback, useEffect, useRef, useState } from 'react';
import { checkHealth } from '../services/api';
import { HealthResponse } from '../types';
import {
  FileText,
  Target,
  Sparkles,
  BotMessageSquare,
  ShieldCheck,
  Zap,
  BookOpen,
  AlertTriangle,
  AlertCircle,
  RefreshCw,
  Clock,
} from 'lucide-react';

export const DashboardPage: React.FC = () => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const isMountedRef = useRef<boolean>(true);
  const requestInFlightRef = useRef<boolean>(false);

  const fetchHealth = useCallback(async () => {
    if (requestInFlightRef.current) {
      return;
    }

    requestInFlightRef.current = true;
    if (isMountedRef.current) {
      setLoading(true);
      setError(null);
    }
    try {
      const data = await checkHealth();
      if (!isMountedRef.current) {
        return;
      }
      setHealth(data);
    } catch (err: unknown) {
      if (!isMountedRef.current) {
        return;
      }
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Failed to reach backend health endpoint.');
      }
      setHealth(null);
    } finally {
      requestInFlightRef.current = false;
      if (isMountedRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    fetchHealth();
    return () => {
      isMountedRef.current = false;
    };
  }, [fetchHealth]);

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Welcome Banner */}
      <div className="rounded-2xl p-6 bg-gradient-to-r from-indigo-950/80 via-slate-900 to-slate-900 border border-indigo-500/30 shadow-xl">
        <div className="flex items-start justify-between">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/20 text-indigo-300 text-xs font-medium border border-indigo-500/30 mb-3">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Phase 1 Architecture Foundation</span>
            </div>
            <h2 className="text-2xl font-bold text-white tracking-tight">
              Welcome to CareerIQ Platform
            </h2>
            <p className="text-sm text-slate-300 mt-1 max-w-2xl leading-relaxed">
              CareerIQ is an AI-powered placement preparation & career intelligence platform for engineering candidates.
              Phase 1 provides the production backend foundation with synchronous SQLite WAL concurrency, Alembic schema migrations,
              and strict health telemetry. Document-grounded RAG, explainable job matching, and adaptive mock interviews are scheduled across upcoming roadmap phases.
            </p>
          </div>
          <div className="hidden sm:block text-right">
            <span className="text-xs text-slate-400">Environment</span>
            <div className="text-sm font-semibold uppercase tracking-wide mt-0.5">
              {loading ? (
                <span className="text-slate-500 text-xs">Checking...</span>
              ) : health ? (
                <span className="text-indigo-400">{health.environment}</span>
              ) : (
                <span className="text-slate-500 text-xs">Unavailable</span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Backend Connection Error Alert */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-950/30 border border-rose-800/50 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-lg">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-rose-500/10 text-rose-400 border border-rose-500/20 flex-shrink-0">
              <AlertCircle className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-semibold text-rose-200">Backend Connection Error</div>
              <p className="text-xs text-rose-300/80 mt-0.5">
                {error}. Ensure the FastAPI service is running on the configured port.
              </p>
            </div>
          </div>
          <button
            onClick={fetchHealth}
            disabled={loading}
            className="self-start sm:self-center px-3.5 py-1.5 text-xs font-medium bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 border border-rose-500/30 rounded-lg transition-colors flex items-center gap-1.5 flex-shrink-0"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Retry Connection
          </button>
        </div>
      )}

      {/* Degraded State Alert */}
      {health && health.status === 'degraded' && (
        <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-800/50 flex items-center gap-3 shadow-lg">
          <div className="p-2 rounded-lg bg-amber-500/10 text-amber-400 border border-amber-500/20 flex-shrink-0">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-amber-200">Backend Degraded Status</div>
            <p className="text-xs text-amber-300/80 mt-0.5">
              The backend is reachable, but optimal database configuration is degraded:
              {health.database.status === 'connected' && !health.database.is_wal && (
                <span className="ml-1 font-medium">SQLite journal_mode is {health.database.journal_mode} (WAL required).</span>
              )}
              {health.database.status === 'connected' && health.database.busy_timeout_ms < 5000 && (
                <span className="ml-1 font-medium">SQLite busy_timeout is {health.database.busy_timeout_ms}ms (minimum 5000ms expected).</span>
              )}
            </p>
          </div>
        </div>
      )}

      {/* Unhealthy State Alert */}
      {health && health.status === 'unhealthy' && (
        <div className="p-4 rounded-xl bg-rose-950/30 border border-rose-800/50 flex items-center gap-3 shadow-lg">
          <div className="p-2 rounded-lg bg-rose-500/10 text-rose-400 border border-rose-500/20 flex-shrink-0">
            <AlertCircle className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-rose-200">Backend Unhealthy Status</div>
            <p className="text-xs text-rose-300/80 mt-0.5">
              {health.database.status === 'unavailable'
                ? 'Critical database error: The SQLite database connection failed or is unreachable.'
                : 'A critical backend subsystem failed health checks.'}
            </p>
          </div>
        </div>
      )}

      {/* Subsystem Telemetry Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Database Engine Card */}
        <div className="p-5 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3">
              {loading ? (
                <div className="p-2.5 rounded-lg bg-slate-800 text-slate-400">
                  <RefreshCw className="h-5 w-5 animate-spin" />
                </div>
              ) : health?.database.status === 'connected' ? (
                <div
                  className={`p-2.5 rounded-lg border ${
                    health.database.is_wal && health.database.busy_timeout_ms >= 5000
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                      : 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                  }`}
                >
                  {health.database.is_wal && health.database.busy_timeout_ms >= 5000 ? (
                    <ShieldCheck className="h-5 w-5" />
                  ) : (
                    <AlertTriangle className="h-5 w-5" />
                  )}
                </div>
              ) : (
                <div className="p-2.5 rounded-lg bg-rose-500/10 text-rose-400 border border-rose-500/20">
                  <AlertCircle className="h-5 w-5" />
                </div>
              )}
              <div>
                <div className="text-xs text-slate-400">Database Engine</div>
                <div className="text-base font-semibold text-white">
                  {loading ? (
                    <span className="text-slate-500 text-sm">Verifying...</span>
                  ) : health?.database.status === 'connected' ? (
                    `SQLite ${health.database.journal_mode}`
                  ) : health ? (
                    'Database Unavailable'
                  ) : (
                    <span className="text-slate-500 text-sm">Connection Offline</span>
                  )}
                </div>
              </div>
            </div>
          </div>
          <div className="text-xs text-slate-400 mt-4 pt-3 border-t border-slate-800/80">
            {loading ? (
              <span className="text-slate-500">Querying database pragmas...</span>
            ) : health?.database.status === 'connected' ? (
              <span>
                {health.database.is_wal ? 'WAL mode active' : 'Non-WAL mode'} &bull;{' '}
                {health.database.busy_timeout_ms}ms busy timeout &bull; Alembic-managed schema
              </span>
            ) : health ? (
              <span className="text-rose-400">Database connection could not be established</span>
            ) : (
              <span className="text-slate-500">Database status unavailable</span>
            )}
          </div>
        </div>

        {/* Configured LLM Card */}
        <div className="p-5 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-lg bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                <Zap className="h-5 w-5" />
              </div>
              <div>
                <div className="text-xs text-slate-400">Configured LLM</div>
                <div className="text-base font-semibold text-white">
                  {loading ? (
                    <span className="text-slate-500 text-sm">Checking config...</span>
                  ) : health ? (
                    health.models_configured.default_model
                  ) : (
                    <span className="text-slate-500 text-sm">Configuration Offline</span>
                  )}
                </div>
              </div>
            </div>
          </div>
          <div className="text-xs text-slate-400 mt-4 pt-3 border-t border-slate-800/80">
            {loading ? (
              <span className="text-slate-500">Loading model settings...</span>
            ) : health ? (
              <span>
                Thinking Level: {health.models_configured.thinking_level} &bull; Model Configured (Phase 1 Baseline)
              </span>
            ) : (
              <span className="text-slate-500">Model telemetry unavailable</span>
            )}
          </div>
        </div>

        {/* Embeddings & Vector Store Roadmap Card */}
        <div className="p-5 rounded-xl bg-slate-950/60 border border-slate-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-lg bg-blue-500/10 text-blue-400 border border-blue-500/20">
                <BookOpen className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <div className="text-xs text-slate-400">Embeddings & Vector Store</div>
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-blue-500/10 text-blue-400 border border-blue-500/20">
                    Planned - Phase 2
                  </span>
                </div>
                <div className="text-base font-semibold text-white">
                  SentenceTransformers
                </div>
              </div>
            </div>
          </div>
          <div className="text-xs text-slate-400 mt-4 pt-3 border-t border-slate-800/80">
            <span>
              Target model: all-MiniLM-L6-v2 &bull; ChromaDB user-scoped persistence
            </span>
          </div>
        </div>
      </div>

      {/* Feature Pillar Navigator */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">
            Architecture Pillars & Implementation Roadmap
          </h3>
          <span className="text-xs text-slate-500">Phased Rollout Schedule</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="p-4 rounded-xl bg-slate-950/40 border border-slate-800/80 hover:border-indigo-500/40 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-2">
                <FileText className="h-5 w-5 text-indigo-400" />
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold tracking-wide bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                  Planned - Phase 3
                </span>
              </div>
              <h4 className="text-sm font-semibold text-white">Resume Studio</h4>
              <p className="text-xs text-slate-400 mt-1">
                Multi-format PyMuPDF & docx extraction with Gemini structured schema validation.
              </p>
            </div>
            <div className="mt-4 pt-2 border-t border-slate-900 text-[11px] text-slate-500 flex items-center gap-1.5">
              <Clock className="h-3 w-3" /> Targeted for Phase 3
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/40 border border-slate-800/80 hover:border-emerald-500/40 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-2">
                <Target className="h-5 w-5 text-emerald-400" />
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold tracking-wide bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  Planned - Phase 4
                </span>
              </div>
              <h4 className="text-sm font-semibold text-white">Tri-Factor Matcher</h4>
              <p className="text-xs text-slate-400 mt-1">
                40/35/25 explainable scoring index with semantic alignment and skill gap breakdown.
              </p>
            </div>
            <div className="mt-4 pt-2 border-t border-slate-900 text-[11px] text-slate-500 flex items-center gap-1.5">
              <Clock className="h-3 w-3" /> Targeted for Phase 4
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/40 border border-slate-800/80 hover:border-amber-500/40 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-2">
                <BotMessageSquare className="h-5 w-5 text-amber-400" />
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold tracking-wide bg-amber-500/10 text-amber-400 border border-amber-500/20">
                  Planned - Phase 2
                </span>
              </div>
              <h4 className="text-sm font-semibold text-white">Genuine RAG</h4>
              <p className="text-xs text-slate-400 mt-1">
                Document-grounded question answering with exact citation bounding and user multi-tenancy.
              </p>
            </div>
            <div className="mt-4 pt-2 border-t border-slate-900 text-[11px] text-slate-500 flex items-center gap-1.5">
              <Clock className="h-3 w-3" /> Targeted for Phase 2
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/40 border border-slate-800/80 hover:border-purple-500/40 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-2">
                <Sparkles className="h-5 w-5 text-purple-400" />
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold tracking-wide bg-purple-500/10 text-purple-400 border border-purple-500/20">
                  Planned - Phase 5
                </span>
              </div>
              <h4 className="text-sm font-semibold text-white">Interview Prep</h4>
              <p className="text-xs text-slate-400 mt-1">
                STAR methodology rubric scoring and role-specific adaptive mock interview questions.
              </p>
            </div>
            <div className="mt-4 pt-2 border-t border-slate-900 text-[11px] text-slate-500 flex items-center gap-1.5">
              <Clock className="h-3 w-3" /> Targeted for Phase 5
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
