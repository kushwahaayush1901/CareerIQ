import React from 'react';
import { BotMessageSquare, ShieldCheck, Database, CheckCircle, FileText } from 'lucide-react';

export const RagAssistantPage: React.FC = () => {
  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
          <BotMessageSquare className="h-6 w-6 text-amber-400" /> Document-Based RAG Assistant
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          Genuine RAG engine: PyMuPDF/docx extraction &bull; SentenceTransformers embeddings &bull; ChromaDB vector persistence &bull; Cross-encoder reranking &bull; Exact source citations.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800">
          <ShieldCheck className="h-5 w-5 text-indigo-400 mb-2" />
          <h4 className="text-sm font-semibold text-white">Multi-Tenant Isolation</h4>
          <p className="text-xs text-slate-400 mt-1">Every vector chunk is tagged with user_id and filtered at query time.</p>
        </div>

        <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800">
          <Database className="h-5 w-5 text-emerald-400 mb-2" />
          <h4 className="text-sm font-semibold text-white">Idempotent Deletion</h4>
          <p className="text-xs text-slate-400 mt-1">Retryable multi-step cleanup across SQLite, local disk, and ChromaDB.</p>
        </div>

        <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800">
          <FileText className="h-5 w-5 text-amber-400 mb-2" />
          <h4 className="text-sm font-semibold text-white">Source Citation Cards</h4>
          <p className="text-xs text-slate-400 mt-1">Grounded [Source X] references mapping directly to document and page numbers.</p>
        </div>
      </div>

      <div className="p-8 rounded-2xl bg-slate-950/40 border border-slate-800 text-center">
        <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-amber-500/10 text-amber-400 text-xs border border-amber-500/20 font-medium">
          <CheckCircle className="h-3.5 w-3.5" /> Ready for Phase 2 Implementation
        </span>
      </div>
    </div>
  );
};
