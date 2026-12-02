import React from 'react';
import { BarChart3, CheckCircle } from 'lucide-react';

export const SkillGapPage: React.FC = () => {
  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
          <BarChart3 className="h-6 w-6 text-indigo-400" /> Skill Gap Radar & Analysis
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          Identifies critical vs secondary skill deficits mapped to normalized technical skill ontology.
        </p>
      </div>

      <div className="p-8 rounded-2xl bg-slate-950/40 border border-slate-800 text-center">
        <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-indigo-500/10 text-indigo-400 text-xs border border-indigo-500/20 font-medium">
          <CheckCircle className="h-3.5 w-3.5" /> Ready for Phase 4 Implementation
        </span>
      </div>
    </div>
  );
};
