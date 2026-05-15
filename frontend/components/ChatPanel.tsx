'use client';

import { useState, useRef, useEffect } from 'react';
import { Send, Loader2, FileText } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { api, Source, ChatMessage } from '@/lib/api';

interface Message extends ChatMessage {
  sources?: Source[];
  loading?: boolean;
}

interface Props {
  selectedDocIds: string[];
}

export default function ChatPanel({ selectedDocIds }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // 自动滚到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async () => {
    const query = input.trim();
    if (!query || sending) return;

    const userMsg: Message = { role: 'user', content: query };
    const assistantMsg: Message = { role: 'assistant', content: '', loading: true };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setInput('');
    setSending(true);

    // 准备历史（不包含正在生成的这条）
    const history: ChatMessage[] = messages.map((m) => ({
      role: m.role,
      content: m.content,
    }));

    try {
      const stream = api.streamChat(
        query,
        history,
        selectedDocIds.length > 0 ? selectedDocIds : undefined
      );

      for await (const event of stream) {
        if (event.type === 'sources') {
          setMessages((prev) => {
            const next = [...prev];
            next[next.length - 1] = {
              ...next[next.length - 1],
              sources: event.data as Source[],
            };
            return next;
          });
        } else if (event.type === 'delta') {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            next[next.length - 1] = {
              ...last,
              content: last.content + (event.data as string),
              loading: false,
            };
            return next;
          });
        } else if (event.type === 'done') {
          setMessages((prev) => {
            const next = [...prev];
            next[next.length - 1] = { ...next[next.length - 1], loading: false };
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
        };
        return next;
      });
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex-1 flex flex-col h-full bg-white">
      {/* 头部 */}
      <div className="border-b border-slate-200 px-6 py-3 flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-slate-800">DocuChat</h1>
          <p className="text-xs text-slate-500">基于 RAG 的智能文档问答</p>
        </div>
        {selectedDocIds.length > 0 && (
          <span className="text-xs bg-brand-50 text-brand-700 px-3 py-1 rounded-full">
            已限定 {selectedDocIds.length} 个文档
          </span>
        )}
      </div>

      {/* 消息列表 */}
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-6">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-slate-400">
            <FileText className="w-12 h-12 mb-3" />
            <p className="text-base">上传文档后，开始向 AI 提问</p>
            <p className="text-xs mt-1">所有回答都会标注来源依据</p>
          </div>
        ) : (
          messages.map((msg, idx) => (
            <MessageBubble key={idx} message={msg} />
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* 输入框 */}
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
            {sending ? (
              <Loader2 className="w-5 h-5 animate-spin" />
            ) : (
              <Send className="w-5 h-5" />
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-3xl ${isUser ? 'order-1' : ''}`}>
        <div
          className={`px-4 py-3 rounded-2xl ${
            isUser ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-800'
          }`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="markdown-body">
              {message.loading && !message.content ? (
                <Loader2 className="w-4 h-4 animate-spin text-slate-500" />
              ) : (
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {message.content || '...'}
                </ReactMarkdown>
              )}
            </div>
          )}
        </div>

        {/* 引用来源 */}
        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="mt-2 space-y-1">
            <p className="text-xs text-slate-500 px-1">📎 引用来源</p>
            {message.sources.map((src) => (
              <details
                key={src.index}
                className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-2"
              >
                <summary className="cursor-pointer text-slate-700 font-medium">
                  [{src.index}] {src.doc_name}
                  <span className="ml-2 text-slate-400">
                    相关度 {(src.score * 100).toFixed(0)}%
                  </span>
                </summary>
                <p className="mt-2 text-slate-600 leading-relaxed">{src.text}</p>
              </details>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
