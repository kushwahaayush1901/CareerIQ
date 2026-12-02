import React, { useCallback, useEffect, useRef, useState } from 'react';
import { checkHealth } from '../../services/api';
import { HealthResponse } from '../../types';
import { Database, Cpu, CheckCircle2, AlertCircle, AlertTriangle, RefreshCw, FileSearch } from 'lucide-react';

export const Header: React.FC = () => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [initialLoading, setInitialLoading] = useState<boolean>(true);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const isMountedRef = useRef<boolean>(true);
  const requestInFlightRef = useRef<boolean>(false);

  const fetchHealth = useCallback(async (isBackground = false) => {
    if (requestInFlightRef.current) {
      return;
    }

    requestInFlightRef.current = true;
    if (!isBackground && isMountedRef.current) {
      setInitialLoading(true);
    }

    try {
      const data = await checkHealth();
      if (!isMountedRef.current) {
        return;
      }
      setHealth(data);
      setConnectionError(null);
    } catch (err: unknown) {
      if (!isMountedRef.current) {
        return;
      }
      if (err instanceof Error) {
        setConnectionError(err.message);
      } else {
        setConnectionError('Connection failed');
      }
      setHealth(null);
    } finally {
      requestInFlightRef.current = false;
      if (!isBackground && isMountedRef.current) {
        setInitialLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    fetchHealth(false);
    const interval = setInterval(() => {
      fetchHealth(true);
    }, 15000); // Poll every 15s without resetting loading UI
    return () => {
      isMountedRef.current = false;
      clearInterval(interval);
    };
  }, [fetchHealth]);

  const renderStatusPill = () => {
    if (initialLoading) {
      return (
        <span className="flex items-center gap-1.5 text-slate-400">
          <RefreshCw className="h-3.5 w-3.5 animate-spin text-slate-400" />
          Pinging backend...
        </span>
      );
    }

    if (connectionError !== null || !health) {
      return (
        <span className="flex items-center gap-1.5 text-rose-400 font-medium">
          <AlertCircle className="h-3.5 w-3.5 text-rose-400" />
          Backend Offline
        </span>
      );
    }

    if (health.status === 'healthy') {
      return (
        <span className="flex items-center gap-1.5 text-emerald-400 font-medium">
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
          API v{health.version} Healthy
        </span>
      );
    }

    if (health.status === 'degraded') {
      return (
        <span className="flex items-center gap-1.5 text-amber-400 font-medium">
          <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
          API v{health.version} Degraded
        </span>
      );
    }

    return (
      <span className="flex items-center gap-1.5 text-rose-400 font-medium">
        <AlertCircle className="h-3.5 w-3.5 text-rose-400" />
        API v{health.version} Unhealthy
      </span>
    );
  };

  const getStatusContainerClasses = () => {
    if (initialLoading) {
      return 'bg-slate-950/80 border-slate-800';
    }
    if (connectionError !== null || !health) {
      return 'bg-rose-950/30 border-rose-800/40';
    }
    if (health.status === 'healthy') {
      return 'bg-emerald-950/30 border-emerald-800/40';
    }
    if (health.status === 'degraded') {
      return 'bg-amber-950/30 border-amber-800/40';
    }
    return 'bg-rose-950/30 border-rose-800/40';
  };

  return (
    <header className="h-16 border-b border-slate-800 bg-slate-950/90 backdrop-blur-md px-6 flex items-center justify-between sticky top-0 z-10">
      <div className="flex items-center gap-3">
        <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-indigo-500 to-indigo-700 flex items-center justify-center shadow-sm">
          <FileSearch className="h-5 w-5 text-white" />
        </div>
        <div>
          <h1 className="text-base font-bold text-white tracking-tight leading-tight">
            Career<span className="text-indigo-400">IQ</span>
          </h1>
          <p className="text-[11px] text-slate-400">AI Document Intelligence</p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {/* Backend Status Pill */}
        <div
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs transition-colors ${getStatusContainerClasses()}`}
        >
          {renderStatusPill()}
        </div>

        {/* Database Pill */}
        {health && (
          health.database.status === 'connected' ? (
            <div className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-950/80 border border-slate-800 text-xs text-slate-300">
              <Database className="h-3.5 w-3.5 text-indigo-400" />
              <span>
                SQLite <strong className="text-indigo-300">{health.database.journal_mode}</strong>{' '}
                <span className="text-slate-500">({health.database.busy_timeout_ms}ms timeout)</span>
              </span>
            </div>
          ) : (
            <div className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-full bg-rose-950/30 border border-rose-800/40 text-xs text-rose-300">
              <Database className="h-3.5 w-3.5 text-rose-400" />
              <span className="font-medium">Database Unavailable</span>
            </div>
          )
        )}

        {/* AI Model Badge */}
        {health && (
          <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-full bg-indigo-950/40 border border-indigo-800/40 text-xs text-indigo-300">
            <Cpu className="h-3.5 w-3.5 text-indigo-400" />
            <span>Configured Model: <strong>{health.models_configured.default_model}</strong></span>
          </div>
        )}
      </div>
    </header>
  );
};
