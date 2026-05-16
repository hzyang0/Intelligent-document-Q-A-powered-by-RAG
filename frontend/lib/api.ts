/**
 * API 客户端：封装后端调用
 *
 * 重点：handleStreamChat 处理 NDJSON 流式响应
 */

export interface DocumentInfo {
  doc_id: string;
  doc_name: string;
  chunk_count: number;
}

export interface Source {
  index: number;
  doc_name: string;
  chunk_index: number;
  text: string;
  score: number;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface StreamEvent {
  type: 'sources' | 'delta' | 'done';
  data?: any;
}

// const API_BASE = '/api/v1';
const API_BASE = process.env.NEXT_PUBLIC_API_URL 
  ? `${process.env.NEXT_PUBLIC_API_URL}/api/v1`
  : 'http://localhost:8000/api/v1';

export const api = {
  async uploadDocument(file: File): Promise<DocumentInfo> {
    const formData = new FormData();
    formData.append('file', file);

    const res = await fetch(`${API_BASE}/documents/upload`, {
      method: 'POST',
      body: formData,
    });

    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: 'Upload failed' }));
      throw new Error(error.detail || 'Upload failed');
    }
    return res.json();
  },

  async listDocuments(): Promise<DocumentInfo[]> {
    const res = await fetch(`${API_BASE}/documents/`);
    if (!res.ok) throw new Error('Failed to list documents');
    return res.json();
  },

  async deleteDocument(docId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/documents/${docId}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw new Error('Failed to delete');
  },

  /**
   * 流式聊天：异步生成器，逐个 yield 事件
   *
   * 用法：
   *   for await (const event of api.streamChat(...)) {
   *     if (event.type === 'sources') {...}
   *     if (event.type === 'delta') {...}
   *   }
   */
  async *streamChat(
    query: string,
    history: ChatMessage[],
    docIds?: string[]
  ): AsyncGenerator<StreamEvent> {
    const res = await fetch(`${API_BASE}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, history, doc_ids: docIds }),
    });

    if (!res.ok || !res.body) {
      throw new Error('Chat request failed');
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      // NDJSON: 按行解析，最后一个不完整行留在 buffer
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (!line.trim()) continue;
        try {
          yield JSON.parse(line) as StreamEvent;
        } catch (e) {
          console.error('Failed to parse line:', line, e);
        }
      }
    }

    // 处理 buffer 中剩余内容
    if (buffer.trim()) {
      try {
        yield JSON.parse(buffer) as StreamEvent;
      } catch (e) {
        console.error('Failed to parse final buffer:', buffer);
      }
    }
  },
};
