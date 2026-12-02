import React from 'react';
import { Mic2, CheckCircle } from 'lucide-react';

export const InterviewPrepPage: React.FC = () => {
  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
          <Mic2 className="h-6 w-6 text-purple-400" /> AI Interview Preparation Studio
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          Adaptive multi-turn interview simulator with STAR methodology evaluation (Situation, Task, Action, Result).
        </p>
      </div>

      <div className="p-8 rounded-2xl bg-slate-950/40 border border-slate-800 text-center">
        <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-purple-500/10 text-purple-400 text-xs border border-purple-500/20 font-medium">
          <CheckCircle className="h-3.5 w-3.5" /> Ready for Phase 5 Implementation
        </span>
      </div>
    </div>
  );
};
