/**
 * API 客户端 v6：加 mindmap + PDF 引用追溯
 */

export interface DocumentInfo {
  doc_id: string;
  doc_name: string;
  chunk_count: int_or_number;
  summary_status: 'pending' | 'generating' | 'done' | 'failed';
  summary: string | null;
  keywords: string[];
  outline: string | null;
  mindmap: string | null;
}

// 为了 TS 不报错的 hack
type int_or_number = number;

export interface ToolCall {
  id: string;
  name: string;
  args: Record<string, any>;
  iteration: number;
}

export interface ToolResult {
  id: string;
  name: string;
  result: string;
}

export interface Source {
  index: number;
  doc_id?: string;        // ⭐ 新增：用于 PDF 跳转
  doc_name: string;
  chunk_index: number;
  page_number?: number | null;  // ⭐ 新增：PDF 页码
  text: string;
  score: number;
  is_summary?: boolean;
}

export interface SessionBrief {
  id: number;
  title: string;
  doc_ids: string[];
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface MessageOut {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  sources: any;
  created_at: string;
}

export interface SessionDetail {
  id: number;
  title: string;
  doc_ids: string[];
  created_at: string;
  updated_at: string;
  messages: MessageOut[];
}

export type StreamEvent =
  | { type: 'session_id'; data: number }
  | { type: 'tool_call'; data: ToolCall }
  | { type: 'tool_result'; data: ToolResult }
  | { type: 'sources'; data: Source[] }
  | { type: 'delta'; data: string }
  | { type: 'done' }
  | { type: 'error'; data: string };

// 评测类型
export interface EvalDataset {
  id: number;
  name: string;
  description: string | null;
  sample_count: number;
  created_at: string;
}

export interface EvalSample {
  id: number;
  question: string;
  expected_answer: string;
  expected_keywords: string[];
  doc_ids: string[];
}

export interface EvalDatasetDetail extends EvalDataset {
  samples: EvalSample[];
}

export interface EvalConfig {
  key: string;
  name: string;
  description: string;
}

export interface EvalRun {
  id: number;
  dataset_id: number;
  config_name: string;
  config_label: string;
  status: 'pending' | 'running' | 'done' | 'failed';
  total_samples: number;
  completed_samples: number;
  keyword_hit_rate: number;
  faithfulness_avg: number;
  relevance_avg: number;
  latency_avg_ms: number;
  started_at: string;
  finished_at: string | null;
}

export interface EvalResult {
  id: number;
  question: string;
  expected_answer: string;
  actual_answer: string;
  keyword_hits: number;
  keyword_total: number;
  faithfulness: number;
  relevance: number;
  latency_ms: number;
  judge_reason: string | null;
}

export interface EvalRunDetail {
  run: EvalRun;
  results: EvalResult[];
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL
  ? `${process.env.NEXT_PUBLIC_API_URL}/api/v1`
  : 'http://localhost:8000/api/v1';

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(error.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

export const api = {
  // ============== 文档 ==============
  async uploadDocument(file: File): Promise<DocumentInfo> {
    const formData = new FormData();
    formData.append('file', file);
    return fetchJSON(`${API_BASE}/documents/upload`, { method: 'POST', body: formData });
  },
  listDocuments: () => fetchJSON<DocumentInfo[]>(`${API_BASE}/documents/`),
  getDocument: (id: string) => fetchJSON<DocumentInfo>(`${API_BASE}/documents/${id}`),
  regenerateSummary: (id: string) =>
    fetchJSON(`${API_BASE}/documents/${id}/regenerate-summary`, { method: 'POST' }),
  deleteDocument: (id: string) =>
    fetchJSON(`${API_BASE}/documents/${id}`, { method: 'DELETE' }),

  // 直接拿 PDF 文件 URL（前端 react-pdf 渲染用）
  getPdfUrl: (docId: string) => `${API_BASE}/documents/${docId}/file`,

  // ============== 会话 ==============
  listSessions: () => fetchJSON<SessionBrief[]>(`${API_BASE}/sessions/`),
  getSession: (id: number) => fetchJSON<SessionDetail>(`${API_BASE}/sessions/${id}`),
  updateSession: (id: number, data: { title?: string; doc_ids?: string[] }) =>
    fetchJSON<SessionBrief>(`${API_BASE}/sessions/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteSession: (id: number) =>
    fetchJSON(`${API_BASE}/sessions/${id}`, { method: 'DELETE' }),

  // ============== 流式聊天 ==============
  async *streamChat(
    query: string, sessionId?: number, docIds?: string[]
  ): AsyncGenerator<StreamEvent> {
    const res = await fetch(`${API_BASE}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, session_id: sessionId, doc_ids: docIds }),
    });
    if (!res.ok || !res.body) throw new Error('Chat request failed');

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) {
        if (!line.trim()) continue;
        try { yield JSON.parse(line) as StreamEvent; } catch (e) {}
      }
    }
    if (buffer.trim()) {
      try { yield JSON.parse(buffer) as StreamEvent; } catch (e) {}
    }
  },

  // ============== 评测 ==============
  listConfigs: () => fetchJSON<EvalConfig[]>(`${API_BASE}/eval/configs`),
  listDatasets: () => fetchJSON<EvalDataset[]>(`${API_BASE}/eval/datasets`),
  getDataset: (id: number) => fetchJSON<EvalDatasetDetail>(`${API_BASE}/eval/datasets/${id}`),
  createDataset: (data: { name: string; description?: string }) =>
    fetchJSON<EvalDataset>(`${API_BASE}/eval/datasets`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteDataset: (id: number) =>
    fetchJSON(`${API_BASE}/eval/datasets/${id}`, { method: 'DELETE' }),
  addSample: (datasetId: number, sample: {
    question: string;
    expected_answer: string;
    expected_keywords: string[];
    doc_ids: string[];
  }) =>
    fetchJSON<EvalSample>(`${API_BASE}/eval/datasets/${datasetId}/samples`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(sample),
    }),
  deleteSample: (datasetId: number, sampleId: number) =>
    fetchJSON(`${API_BASE}/eval/datasets/${datasetId}/samples/${sampleId}`, {
      method: 'DELETE',
    }),
  createRun: (data: { dataset_id: number; config_name: string }) =>
    fetchJSON<EvalRun>(`${API_BASE}/eval/runs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  listRuns: (datasetId?: number) => {
    const q = datasetId ? `?dataset_id=${datasetId}` : '';
    return fetchJSON<EvalRun[]>(`${API_BASE}/eval/runs${q}`);
  },
  getRun: (id: number) => fetchJSON<EvalRunDetail>(`${API_BASE}/eval/runs/${id}`),
};
