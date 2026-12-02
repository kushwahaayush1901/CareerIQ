import React from 'react';
import { Building2, CheckCircle } from 'lucide-react';

export const CompanyIntelPage: React.FC = () => {
  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
          <Building2 className="h-6 w-6 text-cyan-400" /> Company & Placement Intelligence
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          Hiring rounds breakdown, OA past trends, interview experiences, and compensation benchmarks.
        </p>
      </div>

      <div className="p-8 rounded-2xl bg-slate-950/40 border border-slate-800 text-center">
        <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-cyan-500/10 text-cyan-400 text-xs border border-cyan-500/20 font-medium">
          <CheckCircle className="h-3.5 w-3.5" /> Ready for Phase 7 Implementation
        </span>
      </div>
    </div>
  );
};
