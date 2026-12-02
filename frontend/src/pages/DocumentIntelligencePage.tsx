import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  BotMessageSquare,
  CheckCircle2,
  FileText,
  HelpCircle,
  KeyRound,
  Lightbulb,
  ListChecks,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
  UploadCloud,
  User,
} from 'lucide-react';
import {
  deleteRagDocument,
  extractApiErrorMessage,
  listRagDocuments,
  queryRagDocuments,
  retryDeleteRagDocument,
  uploadRagDocument,
} from '../services/api';
import {
  ChatHistoryTurn,
  ChatMessage,
  RAGActionType,
  RAGDocument,
} from '../types';

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt'];

interface ActionButtonConfig {
  action: RAGActionType;
  label: string;
  prompt: string;
  icon: React.ComponentType<{ className?: string }>;
}

const AI_DOCUMENT_ACTIONS: ActionButtonConfig[] = [
  {
    action: 'summarize',
    label: 'Summarize',
    prompt: 'Summarize this document clearly.',
    icon: Sparkles,
  },
  {
    action: 'qa',
    label: 'Ask Questions',
    prompt: '',
    icon: MessageSquarePlus,
  },
  {
    action: 'explain',
    label: 'Explain Concepts',
    prompt: 'Explain the difficult or technical concepts in this document in clear terms.',
    icon: Lightbulb,
  },
  {
    action: 'important_points',
    label: 'Important Points',
    prompt: 'Extract the most important points and takeaways from this document.',
    icon: ListChecks,
  },
  {
    action: 'study_notes',
    label: 'Study Notes',
    prompt: 'Generate structured study notes from this document.',
    icon: BookOpen,
  },
  {
    action: 'practice_questions',
    label: 'Practice Questions',
    prompt: 'Generate practice questions with grounded answers from this document.',
    icon: HelpCircle,
  },
  {
    action: 'key_info',
    label: 'Key Info',
    prompt: 'Extract key entities, terms, requirements, facts, and figures from this document.',
    icon: KeyRound,
  },
];

function getFileTypeLabel(fileName: string): string {
  const dotIdx = fileName.lastIndexOf('.');
  if (dotIdx === -1) {
    return 'FILE';
  }
  return fileName.slice(dotIdx + 1).toUpperCase();
}

function formatUploadDate(isoDate: string): string {
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) {
    return isoDate;
  }
  return parsed.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function validateClientFile(file: File): string | null {
  const lowerName = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  if (!hasAllowedExt) {
    return 'Unsupported file type. Please choose a PDF, DOCX, or TXT file.';
  }
  if (file.size === 0) {
    return 'The selected file is empty (0 bytes).';
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return 'File exceeds the 10 MB maximum upload limit.';
  }
  return null;
}

export const DocumentIntelligencePage: React.FC = () => {
  const [documents, setDocuments] = useState<RAGDocument[]>([]);
  const [docsLoading, setDocsLoading] = useState<boolean>(true);
  const [docsError, setDocsError] = useState<string | null>(null);
  const [activeDocumentId, setActiveDocumentId] = useState<number | null>(null);

  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [customTitle, setCustomTitle] = useState<string>('');
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [processingStage, setProcessingStage] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [deletingIds, setDeletingIds] = useState<Record<number, boolean>>({});
  const [docActionError, setDocActionError] = useState<string | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState<string>('');
  const [chatLoading, setChatLoading] = useState<boolean>(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const chatInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const isMountedRef = useRef<boolean>(true);

  const fetchDocuments = useCallback(async (preferredDocId?: number) => {
    if (isMountedRef.current) {
      setDocsLoading(true);
      setDocsError(null);
    }
    try {
      const list = await listRagDocuments();
      if (!isMountedRef.current) {
        return;
      }
      setDocuments(list);

      setActiveDocumentId((prev) => {
        if (preferredDocId !== undefined && list.some((d) => d.id === preferredDocId && d.status === 'ACTIVE')) {
          return preferredDocId;
        }
        if (prev !== null && list.some((d) => d.id === prev && d.status === 'ACTIVE')) {
          return prev;
        }
        const firstActive = list.find((d) => d.status === 'ACTIVE');
        return firstActive ? firstActive.id : null;
      });
    } catch (err: unknown) {
      if (!isMountedRef.current) {
        return;
      }
      setDocsError(extractApiErrorMessage(err, 'Failed to load uploaded documents.'));
    } finally {
      if (isMountedRef.current) {
        setDocsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    fetchDocuments();
    return () => {
      isMountedRef.current = false;
    };
  }, [fetchDocuments]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, chatLoading]);

  const processUploadFile = async (file: File) => {
    if (uploading) {
      return;
    }

    setUploadError(null);
    setUploadSuccess(null);

    const clientError = validateClientFile(file);
    if (clientError) {
      setUploadError(clientError);
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    setProcessingStage('Uploading file...');

    try {
      const created = await uploadRagDocument(file, customTitle, (pct) => {
        if (!isMountedRef.current) {
          return;
        }
        setUploadProgress(pct);
        if (pct >= 100) {
          setProcessingStage('Extracting text, chunking & indexing vectors...');
        }
      });

      if (!isMountedRef.current) {
        return;
      }

      setUploadProgress(100);
      setProcessingStage(null);
      setUploadSuccess(
        `Processed "${created.file_name}" (${created.total_chunks} chunk${created.total_chunks === 1 ? '' : 's'}).`
      );
      setCustomTitle('');
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      await fetchDocuments(created.id);
    } catch (err: unknown) {
      if (!isMountedRef.current) {
        return;
      }
      setProcessingStage(null);
      setUploadProgress(0);
      setUploadError(extractApiErrorMessage(err, 'Document upload failed.'));
    } finally {
      if (isMountedRef.current) {
        setUploading(false);
      }
    }
  };

  const handleFileInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      void processUploadFile(file);
    }
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    setIsDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      void processUploadFile(file);
    }
  };

  const handleDragOver = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (!isDragging) {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    setIsDragging(false);
  };

  const handleDelete = async (doc: RAGDocument, isRetry = false) => {
    if (deletingIds[doc.id]) {
      return;
    }
    setDocActionError(null);
    setDeletingIds((prev) => ({ ...prev, [doc.id]: true }));
    try {
      if (isRetry) {
        await retryDeleteRagDocument(doc.id);
      } else {
        await deleteRagDocument(doc.id);
      }
      if (!isMountedRef.current) {
        return;
      }
      await fetchDocuments();
    } catch (err: unknown) {
      if (!isMountedRef.current) {
        return;
      }
      setDocActionError(extractApiErrorMessage(err, `Failed to delete "${doc.file_name}".`));
      await fetchDocuments();
    } finally {
      if (isMountedRef.current) {
        setDeletingIds((prev) => {
          const next = { ...prev };
          delete next[doc.id];
          return next;
        });
      }
    }
  };

  const sendRagRequest = async (
    promptText: string,
    action: RAGActionType = 'qa',
    actionLabel?: string
  ) => {
    const trimmed = promptText.trim();
    if (!trimmed || chatLoading) {
      return;
    }

    const userMessage: ChatMessage = {
      id: `user-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      role: 'user',
      content: trimmed,
      action,
      actionLabel,
      timestamp: new Date().toISOString(),
    };

    const historyTurns: ChatHistoryTurn[] =
      action === 'qa'
        ? messages.slice(-6).map((msg) => ({
            role: msg.role,
            content: msg.content,
          }))
        : [];

    setMessages((prev) => [...prev, userMessage]);
    setChatError(null);
    setChatLoading(true);
    if (action === 'qa') {
      setInputText('');
    }

    try {
      const scopedDocIds = activeDocumentId !== null ? [activeDocumentId] : undefined;
      const result = await queryRagDocuments(trimmed, {
        documentIds: scopedDocIds,
        action,
        history: historyTurns,
      });

      if (!isMountedRef.current) {
        return;
      }

      const assistantMessage: ChatMessage = {
        id: `assistant-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        role: 'assistant',
        content: result.answer,
        action,
        citations: result.citations,
        insufficientContext: result.insufficient_context,
        modelUsed: result.model_used,
        timestamp: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err: unknown) {
      if (!isMountedRef.current) {
        return;
      }
      setChatError(extractApiErrorMessage(err, 'Failed to generate AI response.'));
    } finally {
      if (isMountedRef.current) {
        setChatLoading(false);
      }
    }
  };

  const handleActionClick = (cfg: ActionButtonConfig) => {
    if (cfg.action === 'qa') {
      chatInputRef.current?.focus();
      return;
    }
    void sendRagRequest(cfg.prompt, cfg.action, cfg.label);
  };

  const handleChatSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    void sendRagRequest(inputText, 'qa');
  };

  const activeDocuments = documents.filter((d) => d.status === 'ACTIVE');
  const activeDocument =
    activeDocumentId !== null
      ? documents.find((d) => d.id === activeDocumentId) ?? null
      : null;

  return (
    <div className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left Column: Document Upload + Document Information */}
      <section className="lg:col-span-4 space-y-5">
        {/* Upload Card */}
        <div className="p-5 rounded-2xl bg-slate-950/70 border border-slate-800 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Upload Document</h2>
            <span className="text-[11px] text-slate-400">PDF, DOCX, TXT &bull; Max 10 MB</span>
          </div>

          <div>
            <label htmlFor="doc-title-input" className="block text-xs text-slate-400 mb-1.5">
              Document Title (optional)
            </label>
            <input
              id="doc-title-input"
              type="text"
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              disabled={uploading}
              placeholder="Defaults to file name"
              maxLength={255}
              className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 disabled:opacity-60"
            />
          </div>

          {/* Drag-and-drop Zone */}
          <div
            onDrop={handleDrop}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            className={`rounded-xl border-2 border-dashed p-5 text-center transition-colors ${
              isDragging
                ? 'border-indigo-400 bg-indigo-950/30'
                : 'border-slate-700/80 bg-slate-900/40 hover:border-slate-600'
            }`}
          >
            <UploadCloud className="h-8 w-8 text-indigo-400 mx-auto mb-2" />
            <p className="text-xs font-medium text-slate-200">
              Drag and drop your document here
            </p>
            <p className="text-[11px] text-slate-400 mt-1 mb-3">
              Validated via file signature &amp; 10 MB streaming limit
            </p>

            <input
              ref={fileInputRef}
              id="rag-file-upload"
              type="file"
              accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
              onChange={handleFileInputChange}
              disabled={uploading}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-800 disabled:text-slate-500 text-white text-xs font-medium transition-colors inline-flex items-center gap-2"
            >
              {uploading ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                  Processing...
                </>
              ) : (
                'Browse Files'
              )}
            </button>
          </div>

          {/* Upload Progress & Processing Status */}
          {uploading && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px] text-slate-300">
                <span>{processingStage ?? 'Processing document...'}</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-indigo-500 transition-all duration-150"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}

          {uploadError && (
            <div className="p-3 rounded-lg bg-rose-950/40 border border-rose-800/50 text-xs text-rose-300 flex items-start gap-2">
              <AlertCircle className="h-4 w-4 text-rose-400 flex-shrink-0 mt-0.5" />
              <span>{uploadError}</span>
            </div>
          )}

          {uploadSuccess && (
            <div className="p-3 rounded-lg bg-emerald-950/40 border border-emerald-800/50 text-xs text-emerald-300 flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400 flex-shrink-0 mt-0.5" />
              <span>{uploadSuccess}</span>
            </div>
          )}
        </div>

        {/* Document Information & Active Context Selector */}
        <div className="p-5 rounded-2xl bg-slate-950/70 border border-slate-800 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">
              Your Documents ({documents.length})
            </h2>
            <div className="flex items-center gap-2">
              {activeDocuments.length > 1 && (
                <button
                  type="button"
                  onClick={() => setActiveDocumentId(null)}
                  className={`px-2 py-1 rounded text-[11px] border transition-colors ${
                    activeDocumentId === null
                      ? 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40'
                      : 'text-slate-400 border-slate-800 hover:text-slate-200'
                  }`}
                >
                  All Docs
                </button>
              )}
              <button
                type="button"
                onClick={() => void fetchDocuments()}
                disabled={docsLoading}
                className="text-xs text-slate-400 hover:text-slate-200 inline-flex items-center gap-1"
              >
                <RefreshCw className={`h-3 w-3 ${docsLoading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            </div>
          </div>

          {docActionError && (
            <div className="p-3 rounded-lg bg-rose-950/40 border border-rose-800/50 text-xs text-rose-300 flex items-start gap-2">
              <AlertCircle className="h-4 w-4 text-rose-400 flex-shrink-0 mt-0.5" />
              <span>{docActionError}</span>
            </div>
          )}

          {docsLoading ? (
            <div className="py-6 text-center text-xs text-slate-400 flex items-center justify-center gap-2">
              <RefreshCw className="h-3.5 w-3.5 animate-spin" />
              Loading documents...
            </div>
          ) : docsError ? (
            <div className="p-3 rounded-lg bg-rose-950/40 border border-rose-800/50 text-xs text-rose-300 flex items-center justify-between gap-2">
              <span>{docsError}</span>
              <button
                type="button"
                onClick={() => void fetchDocuments()}
                className="px-2.5 py-1 rounded bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 border border-rose-500/30 flex-shrink-0"
              >
                Retry
              </button>
            </div>
          ) : documents.length === 0 ? (
            <div className="py-6 px-4 text-center text-xs text-slate-500 border border-dashed border-slate-800 rounded-xl">
              No documents uploaded yet. Upload a PDF, DOCX, or TXT file above to begin.
            </div>
          ) : (
            <div className="space-y-2.5 max-h-[26rem] overflow-y-auto pr-1">
              {documents.map((doc) => {
                const isActive = doc.status === 'ACTIVE';
                const isFailed =
                  doc.status === 'DELETION_FAILED' || doc.status === 'PENDING_DELETION';
                const isSelected = activeDocumentId === doc.id;
                const isBusy = Boolean(deletingIds[doc.id]);

                return (
                  <div
                    key={doc.id}
                    onClick={() => {
                      if (isActive) {
                        setActiveDocumentId(doc.id);
                      }
                    }}
                    className={`p-3.5 rounded-xl border transition-colors ${
                      isActive ? 'cursor-pointer' : ''
                    } ${
                      isSelected
                        ? 'bg-indigo-950/30 border-indigo-500/50'
                        : 'bg-slate-900/50 border-slate-800/90 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <FileText className="h-3.5 w-3.5 text-indigo-400 flex-shrink-0" />
                          <span className="text-xs font-semibold text-white truncate" title={doc.title}>
                            {doc.title}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 truncate mt-0.5" title={doc.file_name}>
                          {doc.file_name}
                        </div>
                      </div>

                      <div
                        className="flex items-center gap-1.5 flex-shrink-0"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {isFailed ? (
                          <button
                            type="button"
                            onClick={() => void handleDelete(doc, true)}
                            disabled={isBusy}
                            className="px-2 py-1 rounded bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 text-[10px] font-medium flex items-center gap-1"
                          >
                            <RefreshCw className={`h-3 w-3 ${isBusy ? 'animate-spin' : ''}`} />
                            Retry Delete
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => void handleDelete(doc, false)}
                            disabled={isBusy}
                            title="Delete document"
                            className="p-1.5 rounded text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
                          >
                            {isBusy ? (
                              <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Trash2 className="h-3.5 w-3.5" />
                            )}
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="mt-2.5 pt-2 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] font-medium">
                        {getFileTypeLabel(doc.file_name)}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-medium border ${
                          isActive
                            ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                            : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                        }`}
                      >
                        {isActive ? 'Ready' : doc.status}
                      </span>
                      <span>{doc.total_chunks} chunks</span>
                      <span className="ml-auto text-[10px] text-slate-500">
                        {formatUploadDate(doc.created_at)}
                      </span>
                    </div>

                    {doc.error_message && (
                      <div className="mt-2 text-[11px] text-rose-300 bg-rose-950/30 border border-rose-800/40 rounded px-2 py-1">
                        {doc.error_message}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* Right Column: AI Document Actions + Conversational Chat + Citations */}
      <section className="lg:col-span-8 flex flex-col rounded-2xl bg-slate-950/70 border border-slate-800 shadow-sm overflow-hidden min-h-[38rem] lg:h-[calc(100vh-7.5rem)]">
        {/* Chat Workspace Header & Active Document Context */}
        <div className="px-5 py-3.5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 bg-slate-950/80">
          <div className="flex items-center gap-2.5">
            <BotMessageSquare className="h-5 w-5 text-indigo-400" />
            <div>
              <h2 className="text-sm font-semibold text-white">Document AI Workspace</h2>
              <p className="text-[11px] text-slate-400">
                {activeDocument
                  ? `Active context: ${activeDocument.title} (${activeDocument.total_chunks} chunks)`
                  : activeDocuments.length > 0
                  ? `Searching across ${activeDocuments.length} active document(s)`
                  : 'Upload a document to unlock grounded AI actions and chat'}
              </p>
            </div>
          </div>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setMessages([]);
                setChatError(null);
              }}
              className="px-3 py-1.5 rounded-lg text-xs text-slate-300 hover:text-white bg-slate-900 hover:bg-slate-800 border border-slate-700/80 transition-colors"
            >
              Clear Conversation
            </button>
          )}
        </div>

        {/* AI Document Actions Strip */}
        <div className="px-5 py-3 border-b border-slate-800/80 bg-slate-900/40">
          <div className="text-[11px] font-medium text-slate-400 mb-2">AI Document Actions</div>
          <div className="flex flex-wrap gap-2">
            {AI_DOCUMENT_ACTIONS.map((cfg) => {
              const Icon = cfg.icon;
              return (
                <button
                  key={cfg.action}
                  type="button"
                  disabled={activeDocuments.length === 0 || chatLoading}
                  onClick={() => handleActionClick(cfg)}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-indigo-600/20 border border-slate-800 hover:border-indigo-500/40 disabled:opacity-45 disabled:hover:bg-slate-900 disabled:hover:border-slate-800 text-xs text-slate-200 transition-colors inline-flex items-center gap-1.5"
                >
                  <Icon className="h-3.5 w-3.5 text-indigo-400" />
                  {cfg.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Conversational Message History */}
        <div className="flex-1 overflow-y-auto px-5 py-5 space-y-5">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-10 space-y-2.5">
              <div className="h-12 w-12 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center">
                <BotMessageSquare className="h-6 w-6 text-indigo-400" />
              </div>
              <h3 className="text-sm font-semibold text-white">
                {activeDocuments.length > 0
                  ? 'Ask anything or select an AI Document Action above'
                  : 'Upload a PDF, DOCX, or TXT document to start'}
              </h3>
              <p className="text-xs text-slate-400 max-w-md">
                Every answer is retrieved directly from your uploaded document chunks and accompanied by page, section, and snippet citations.
              </p>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {msg.role === 'assistant' && (
                  <div className="h-8 w-8 rounded-lg bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <BotMessageSquare className="h-4 w-4 text-indigo-400" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 space-y-3 ${
                    msg.role === 'user'
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-900/90 border border-slate-800 text-slate-200'
                  }`}
                >
                  {msg.role === 'user' && msg.actionLabel && (
                    <div className="text-[10px] uppercase tracking-wider font-semibold text-indigo-200">
                      Action: {msg.actionLabel}
                    </div>
                  )}

                  {msg.role === 'assistant' && msg.insufficientContext && (
                    <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[11px] font-medium">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Insufficient Document Context
                    </div>
                  )}

                  <div className="text-sm whitespace-pre-wrap leading-relaxed">{msg.content}</div>

                  {msg.role === 'assistant' && msg.citations && msg.citations.length > 0 && (
                    <div className="pt-3 border-t border-slate-800 space-y-2">
                      <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                        Source References ({msg.citations.length})
                      </div>
                      <div className="grid grid-cols-1 gap-2">
                        {msg.citations.map((citation) => (
                          <div
                            key={`${msg.id}-${citation.document_id}-${citation.chunk_index}`}
                            className="p-2.5 rounded-xl bg-slate-950/70 border border-slate-800/90 space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                              <div className="flex items-center gap-2 min-w-0">
                                <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 text-[10px] font-semibold">
                                  Source {citation.source_number}
                                </span>
                                <span className="font-medium text-white truncate">
                                  {citation.document_title}
                                </span>
                                <span className="text-[11px] text-slate-400 truncate">
                                  ({citation.file_name})
                                </span>
                              </div>
                              <span className="text-[11px] text-emerald-400 font-medium">
                                {Math.round(citation.similarity_score * 100)}% match
                              </span>
                            </div>

                            <div className="text-[11px] text-slate-400 flex flex-wrap gap-3">
                              {citation.page_number !== null && (
                                <span>Page {citation.page_number}</span>
                              )}
                              {citation.section_name && (
                                <span>Section: {citation.section_name}</span>
                              )}
                              <span>Chunk #{citation.chunk_index}</span>
                            </div>

                            <p className="text-xs text-slate-300/90 leading-relaxed">
                              {citation.snippet}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.role === 'assistant' && msg.modelUsed && (
                    <div className="text-[10px] text-slate-500">Model: {msg.modelUsed}</div>
                  )}
                </div>

                {msg.role === 'user' && (
                  <div className="h-8 w-8 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <User className="h-4 w-4 text-slate-300" />
                  </div>
                )}
              </div>
            ))
          )}

          {chatLoading && (
            <div className="flex gap-3 justify-start">
              <div className="h-8 w-8 rounded-lg bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center flex-shrink-0">
                <RefreshCw className="h-4 w-4 text-indigo-400 animate-spin" />
              </div>
              <div className="rounded-2xl px-4 py-3 bg-slate-900/90 border border-slate-800 text-xs text-slate-400">
                Retrieving document context and generating grounded response...
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Chat Input Footer */}
        <div className="p-4 border-t border-slate-800 bg-slate-950/90 space-y-2.5">
          {chatError && (
            <div className="p-2.5 rounded-lg bg-rose-950/40 border border-rose-800/50 text-xs text-rose-300 flex items-start gap-2">
              <AlertCircle className="h-4 w-4 text-rose-400 flex-shrink-0 mt-0.5" />
              <span>{chatError}</span>
            </div>
          )}

          <form onSubmit={handleChatSubmit} className="flex gap-2.5">
            <input
              ref={chatInputRef}
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              disabled={chatLoading || activeDocuments.length === 0}
              placeholder={
                activeDocuments.length > 0
                  ? 'Ask a question or follow-up about your uploaded document...'
                  : 'Upload a document first to start chatting...'
              }
              maxLength={4000}
              className="flex-1 px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={!inputText.trim() || chatLoading || activeDocuments.length === 0}
              className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-800 disabled:text-slate-500 text-white text-xs font-semibold transition-colors inline-flex items-center gap-2 flex-shrink-0"
            >
              <Send className="h-3.5 w-3.5" />
              Send
            </button>
          </form>
        </div>
      </section>
    </div>
  );
};
