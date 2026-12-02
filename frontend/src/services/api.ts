import axios from 'axios';
import {
  APIResponse,
  ChatHistoryTurn,
  HealthResponse,
  RAGActionType,
  RAGDocument,
  RAGDocumentDeletionResult,
  RAGQueryResponse,
} from '../types';

const rawApiBase = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const API_BASE_URL = rawApiBase
  ? rawApiBase.endsWith('/api/v1')
    ? rawApiBase
    : `${rawApiBase}/api/v1`
  : '/api/v1';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const extractApiErrorMessage = (err: unknown, fallback: string): string => {
  if (axios.isAxiosError(err)) {
    const payload = err.response?.data as
      | { error?: string; detail?: string; message?: string }
      | undefined;
    if (payload?.error) {
      return payload.error;
    }
    if (payload?.detail) {
      return typeof payload.detail === 'string' ? payload.detail : JSON.stringify(payload.detail);
    }
    if (payload?.message) {
      return payload.message;
    }
    if (err.message) {
      return err.message;
    }
  } else if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
};

export const checkHealth = async (): Promise<HealthResponse> => {
  const response = await apiClient.get<HealthResponse>('/health');
  return response.data;
};

export const listRagDocuments = async (): Promise<RAGDocument[]> => {
  const response = await apiClient.get<APIResponse<RAGDocument[]>>('/rag/documents');
  return response.data.data ?? [];
};

export const uploadRagDocument = async (
  file: File,
  title?: string,
  onUploadProgress?: (percent: number) => void
): Promise<RAGDocument> => {
  const formData = new FormData();
  formData.append('file', file);
  if (title && title.trim()) {
    formData.append('title', title.trim());
  }

  const response = await apiClient.post<APIResponse<RAGDocument>>('/rag/documents/upload', formData, {
    timeout: 120000,
    headers: {
      'Content-Type': 'multipart/form-data',
    },
    onUploadProgress: (progressEvent) => {
      if (onUploadProgress && progressEvent.total && progressEvent.total > 0) {
        const pct = Math.min(100, Math.round((progressEvent.loaded * 100) / progressEvent.total));
        onUploadProgress(pct);
      }
    },
  });
  if (!response.data.data) {
    throw new Error(response.data.error || 'Document upload returned no data.');
  }
  return response.data.data;
};

export const deleteRagDocument = async (documentId: number): Promise<RAGDocumentDeletionResult> => {
  const response = await apiClient.delete<APIResponse<RAGDocumentDeletionResult>>(
    `/rag/documents/${documentId}`
  );
  if (!response.data.data) {
    throw new Error(response.data.error || 'Document deletion returned no data.');
  }
  return response.data.data;
};

export const retryDeleteRagDocument = async (
  documentId: number
): Promise<RAGDocumentDeletionResult> => {
  const response = await apiClient.post<APIResponse<RAGDocumentDeletionResult>>(
    `/rag/documents/${documentId}/retry-delete`
  );
  if (!response.data.data) {
    throw new Error(response.data.error || 'Deletion retry returned no data.');
  }
  return response.data.data;
};

export const queryRagDocuments = async (
  query: string,
  options?: {
    documentIds?: number[];
    action?: RAGActionType;
    topK?: number;
    history?: ChatHistoryTurn[];
  }
): Promise<RAGQueryResponse> => {
  const response = await apiClient.post<APIResponse<RAGQueryResponse>>(
    '/rag/query',
    {
      query,
      action: options?.action ?? 'qa',
      document_ids:
        options?.documentIds && options.documentIds.length > 0 ? options.documentIds : undefined,
      top_k: options?.topK,
      history: options?.history && options.history.length > 0 ? options.history : undefined,
    },
    {
      timeout: 60000,
    }
  );
  if (!response.data.data) {
    throw new Error(response.data.error || 'RAG query returned no response.');
  }
  return response.data.data;
};
