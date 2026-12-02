import React from 'react';
import { FileText, UploadCloud, CheckCircle } from 'lucide-react';

export const ResumeStudioPage: React.FC = () => {
  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
            <FileText className="h-6 w-6 text-indigo-400" /> Resume Intelligence Studio
          </h2>
          <p className="text-sm text-slate-400 mt-1">
            Two-tier parsing engine: Deterministic layout extraction + Gemini 3.8 Flash structured entity normalization.
          </p>
        </div>
      </div>

      <div className="border-2 border-dashed border-slate-800 rounded-2xl p-12 text-center bg-slate-950/40">
        <UploadCloud className="h-12 w-12 text-slate-500 mx-auto mb-4" />
        <h3 className="text-base font-semibold text-white">Upload Candidate Resume (PDF / DOCX)</h3>
        <p className="text-xs text-slate-400 mt-1 max-w-md mx-auto">
          Security validation: Magic byte inspection (%PDF- / PK zip headers) &bull; Maximum 10MB file size &bull; SHA-256 deduplication
        </p>
        <div className="mt-6">
          <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-indigo-500/10 text-indigo-400 text-xs border border-indigo-500/20 font-medium">
            <CheckCircle className="h-3.5 w-3.5" /> Ready for Phase 3 Implementation
          </span>
        </div>
      </div>
    </div>
  );
};
