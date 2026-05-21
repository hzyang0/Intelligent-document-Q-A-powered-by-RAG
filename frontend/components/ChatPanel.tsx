'use client';

import { useState, useRef, useEffect } from 'react';
import { Send, Loader2, FileText, Sparkles, ExternalLink } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { api, Source } from '@/lib/api';
import AgentTrace, { ToolTraceStep } from './AgentTrace';
import PdfViewer from './PdfViewer';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  toolTrace?: ToolTraceStep[];
  sources?: Source[];
  loading?: boolean;
  isRunning?: boolean;
  statusHint?: string;  // ⭐ 实时进度提示
}

interface Props {
  selectedDocIds: string[];
  sessionId: number | null;
  onSessionCreated: (id: number) => void;
}

interface PdfTarget {
  docId: string;
  docName: string;
  page: number;
  text: string;
}

/** 兼容历史消息的两种 sources 格式 */
function parseSources(raw: any): { sources: Source[]; toolTrace: ToolTraceStep[] } {
  if (!raw) return { sources: [], toolTrace: [] };
  // 新格式：{sources: [...], tool_trace: [...]}
  if (typeof raw === 'object' && !Array.isArray(raw)) {
    return {
      sources: Array.isArray(raw.sources) ? raw.sources : [],
      toolTrace: Array.isArray(raw.tool_trace) ? raw.tool_trace : [],
    };
  }
  // 旧格式：直接是 sources 数组
  if (Array.isArray(raw)) {
    return { sources: raw, toolTrace: [] };
  }
  return { sources: [], toolTrace: [] };
}

export default function ChatPanel({ selectedDocIds, sessionId, onSessionCreated }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [loadingSession, setLoadingSession] = useState(false);
  const [pdfTarget, setPdfTarget] = useState<PdfTarget | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  // ⭐ 标记：是否正在流式输出。流式期间禁止 loadSessionMessages 抢占 messages
  const isStreamingRef = useRef(false);

  useEffect(() => {
    if (sessionId === null) {
      setMessages([]);
      return;
    }
    // ⭐ 正在流式输出时，sessionId 的变化是「新会话刚创建」引起的，
    // 此时绝不能 reload，否则会拉到半成品历史，和正在流式的 messages 打架
    if (isStreamingRef.current) {
      return;
    }
    loadSessionMessages(sessionId);
  }, [sessionId]);

  const loadSessionMessages = async (id: number) => {
    setLoadingSession(true);
    try {
      const detail = await api.getSession(id);
      setMessages(
        detail.messages.map((m) => {
          const { sources, toolTrace } = parseSources(m.sources);
          return {
            role: m.role,
            content: m.content,
            sources,
            toolTrace,
          };
        })
      );
    } catch (e) {
      console.error('Failed to load session:', e);
    } finally {
      setLoadingSession(false);
    }
  };

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async () => {
    const query = input.trim();
    if (!query || sending) return;

    const userMsg: Message = { role: 'user', content: query };
    const assistantMsg: Message = {
      role: 'assistant',
      content: '',
      toolTrace: [],
      sources: [],
      loading: true,
      isRunning: true,
      statusHint: '🤔 Agent 正在分析问题...',
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setInput('');
    setSending(true);
    isStreamingRef.current = true;  // ⭐ 标记流式开始

    try {
      const stream = api.streamChat(
        query,
        sessionId ?? undefined,
        selectedDocIds.length > 0 ? selectedDocIds : undefined
      );

      for await (const event of stream) {
        if (event.type === 'session_id') {
          if (sessionId === null) {
            onSessionCreated(event.data);
          }
        } else if (event.type === 'tool_call') {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            const toolLabel: Record<string, string> = {
              search_documents: '🔍 正在检索文档...',
              get_document_summary: '📋 正在获取文档摘要...',
              list_documents: '📚 正在列出文档...',
              compare_documents: '⚖️ 正在对比文档...',
              extract_keywords: '🏷️ 正在提取关键词...',
            };
            next[next.length - 1] = {
              ...last,
              loading: false,
              statusHint: toolLabel[event.data.name] || `🔧 调用工具 ${event.data.name}...`,
              toolTrace: [
                ...(last.toolTrace || []),
                {
                  type: 'call',
                  name: event.data.name,
                  args: event.data.args,
                  iteration: event.data.iteration,
                },
              ],
            };
            return next;
          });
        } else if (event.type === 'tool_result') {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            next[next.length - 1] = {
              ...last,
              statusHint: '✅ 工具完成，正在生成答案...',
              toolTrace: [
                ...(last.toolTrace || []),
                {
                  type: 'result',
                  name: event.data.name,
                  result: event.data.result,
                },
              ],
            };
            return next;
          });
        } else if (event.type === 'sources') {
          setMessages((prev) => {
            const next = [...prev];
            next[next.length - 1] = {
              ...next[next.length - 1],
              sources: event.data,
            };
            return next;
          });
        } else if (event.type === 'delta') {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            next[next.length - 1] = {
              ...last,
              content: last.content + event.data,
              loading: false,
              statusHint: undefined,
            };
            return next;
          });
        } else if (event.type === 'done') {
          setMessages((prev) => {
            const next = [...prev];
            next[next.length - 1] = {
              ...next[next.length - 1],
              loading: false,
              isRunning: false,
              statusHint: undefined,
            };
            return next;
          });
        } else if (event.type === 'error') {
          setMessages((prev) => {
            const next = [...prev];
            next[next.length - 1] = {
              ...next[next.length - 1],
              content: next[next.length - 1].content + `\n\n[错误: ${event.data}]`,
              loading: false,
              isRunning: false,
              statusHint: undefined,
            };
            return next;
          });
        }
      }
    } catch (err: any) {
      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = {
          role: 'assistant',
          content: `出错了: ${err.message || '未知错误'}`,
          loading: false,
          isRunning: false,
          statusHint: undefined,
        };
        return next;
      });
    } finally {
      setSending(false);
      isStreamingRef.current = false;  // ⭐ 标记流式结束
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleSourceClick = (src: Source) => {
    if (!src.doc_id) return;
    if (!src.doc_name.toLowerCase().endsWith('.pdf')) {
      alert('仅 PDF 文档支持原文跳转');
      return;
    }
    setPdfTarget({
      docId: src.doc_id,
      docName: src.doc_name,
      page: src.page_number || 1,
      text: src.text,
    });
  };

  return (
    <div className="flex-1 flex flex-col h-full bg-white">
      <div className="border-b border-slate-200 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-semibold text-slate-800">PaperMind</h1>
            <p className="text-xs text-slate-500">AI 论文阅读助手</p>
          </div>
        </div>
        {selectedDocIds.length > 0 && (
          <span className="text-xs bg-brand-50 text-brand-700 px-3 py-1 rounded-full">
            已限定 {selectedDocIds.length} 个文档
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-6">
        {loadingSession ? (
          <div className="h-full flex items-center justify-center text-slate-400">
            <Loader2 className="w-6 h-6 animate-spin" />
          </div>
        ) : messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-slate-400">
            <Sparkles className="w-12 h-12 mb-3 text-brand-300" />
            <p className="text-base">
              {sessionId === null ? 'PaperMind 已就绪，请提问' : '此会话还没有消息'}
            </p>
            <p className="text-xs mt-1">Agent 自主调用工具，引用可直接跳转 PDF 原文</p>
          </div>
        ) : (
          messages.map((msg, idx) => (
            <MessageBubble key={idx} message={msg} onSourceClick={handleSourceClick} />
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      <div className="border-t border-slate-200 p-4">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入问题（Enter 发送，Shift+Enter 换行）"
            rows={2}
            disabled={sending}
            className="flex-1 px-4 py-2 border border-slate-300 rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-transparent disabled:bg-slate-50"
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || sending}
            className="px-4 py-2 bg-brand-600 text-white rounded-lg hover:bg-brand-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center"
          >
            {sending ? <Loader2 className="w-5 h-5 animate-spin" /> : <Send className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {pdfTarget && (
        <PdfViewer
          docId={pdfTarget.docId}
          docName={pdfTarget.docName}
          initialPage={pdfTarget.page}
          highlightText={pdfTarget.text}
          onClose={() => setPdfTarget(null)}
        />
      )}
    </div>
  );
}

function MessageBubble({
  message, onSourceClick,
}: {
  message: Message;
  onSourceClick: (src: Source) => void;
}) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-3xl px-4 py-3 rounded-2xl bg-brand-600 text-white">
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-3xl flex-1">
        {message.toolTrace && message.toolTrace.length > 0 && (
          <AgentTrace trace={message.toolTrace} isRunning={message.isRunning} />
        )}

        {/* ⭐ 实时状态提示（思考中、调用工具中等）*/}
        {message.statusHint && message.isRunning && (
          <div className="mb-2 inline-flex items-center gap-2 px-3 py-1.5 bg-blue-50 border border-blue-200 rounded-full text-xs text-blue-700">
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
            <span>{message.statusHint}</span>
          </div>
        )}

        <div className="px-4 py-3 rounded-2xl bg-slate-100 text-slate-800">
          <div className="markdown-body">
            {message.loading && !message.content ? (
              <div className="flex items-center gap-2 text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span className="text-sm">{message.statusHint || 'Agent 思考中...'}</span>
              </div>
            ) : (
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content || '...'}
              </ReactMarkdown>
            )}
          </div>
        </div>

        {message.sources && message.sources.length > 0 && (
          <div className="mt-2 space-y-1">
            <p className="text-xs text-slate-500 px-1">📎 引用来源（点击可跳转原文）</p>
            {message.sources.map((src) => {
              const canJump = src.doc_id && src.doc_name.toLowerCase().endsWith('.pdf');
              return (
                <details
                  key={src.index}
                  className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-2"
                >
                  <summary className="cursor-pointer text-slate-700 font-medium flex items-center gap-2">
                    <span>[{src.index}]</span>
                    <span className="flex-1 truncate">{src.doc_name}</span>
                    {src.page_number && (
                      <span className="text-[10px] bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded">
                        第 {src.page_number} 页
                      </span>
                    )}
                    <span className="text-slate-400">
                      相关度 {Math.min(100, Math.max(0, src.score * 100)).toFixed(0)}%
                    </span>
                    {canJump && (
                      <button
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          onSourceClick(src);
                        }}
                        className="text-brand-600 hover:text-brand-700 flex items-center gap-0.5"
                        title="跳转到 PDF 原文"
                      >
                        <ExternalLink className="w-3 h-3" />
                      </button>
                    )}
                  </summary>
                  <p className="mt-2 text-slate-600 leading-relaxed">{src.text}</p>
                </details>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
