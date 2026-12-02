import React from 'react';
import { Map, CheckCircle } from 'lucide-react';

export const RoadmapPage: React.FC = () => {
  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
          <Map className="h-6 w-6 text-sky-400" /> Personalized Learning Roadmaps
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          Weekly milestone roadmaps dynamically generated to close identified skill gaps with curated resources.
        </p>
      </div>

      <div className="p-8 rounded-2xl bg-slate-950/40 border border-slate-800 text-center">
        <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-sky-500/10 text-sky-400 text-xs border border-sky-500/20 font-medium">
          <CheckCircle className="h-3.5 w-3.5" /> Ready for Phase 6 Implementation
        </span>
      </div>
    </div>
  );
};
