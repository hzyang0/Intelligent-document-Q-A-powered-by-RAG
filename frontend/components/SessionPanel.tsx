'use client';

import { useState, useEffect } from 'react';
import { MessageSquare, Trash2, Plus, Edit3, Check, X } from 'lucide-react';
import { api, SessionBrief } from '@/lib/api';

interface Props {
  currentSessionId: number | null;
  onSelectSession: (id: number | null) => void;
  refreshTrigger: number;
}

export default function SessionPanel({ currentSessionId, onSelectSession, refreshTrigger }: Props) {
  const [sessions, setSessions] = useState<SessionBrief[]>([]);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState('');

  useEffect(() => {
    loadSessions();
  }, [refreshTrigger]);

  const loadSessions = async () => {
    try {
      const data = await api.listSessions();
      setSessions(data);
    } catch (e) {
      console.error(e);
    }
  };

  const handleNewSession = () => {
    onSelectSession(null);
  };

  const handleDelete = async (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    if (!confirm('确定删除此会话？')) return;
    try {
      await api.deleteSession(id);
      await loadSessions();
      if (currentSessionId === id) {
        onSelectSession(null);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const startEdit = (e: React.MouseEvent, s: SessionBrief) => {
    e.stopPropagation();
    setEditingId(s.id);
    setEditTitle(s.title);
  };

  const cancelEdit = (e: React.MouseEvent) => {
    e.stopPropagation();
    setEditingId(null);
    setEditTitle('');
  };

  const saveEdit = async (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    if (!editTitle.trim()) return;
    try {
      await api.updateSession(id, { title: editTitle.trim() });
      setEditingId(null);
      await loadSessions();
    } catch (err) {
      console.error(err);
    }
  };

  const formatDate = (s: string) => {
    const d = new Date(s);
    const now = new Date();
    const diffMs = now.getTime() - d.getTime();
    const diffMin = Math.floor(diffMs / 60000);
    const diffHr = Math.floor(diffMin / 60);
    const diffDay = Math.floor(diffHr / 24);

    if (diffMs < 0) return '刚刚'; // 防御：时间居然在未来（极端情况兜底）
    if (diffMin < 1) return '刚刚';
    if (diffMin < 60) return `${diffMin} 分钟前`;
    if (diffHr < 24) return `${diffHr} 小时前`;
    if (diffDay < 7) return `${diffDay} 天前`;
    return d.toLocaleDateString();
  };

  /** 把消息条数转成"轮次"显示更直观 */
  const formatRounds = (msgCount: number) => {
    const rounds = Math.ceil(msgCount / 2);
    return rounds === 0 ? '空' : `${rounds} 轮对话`;
  };

  return (
    <div className="w-64 bg-slate-100 border-r border-slate-200 flex flex-col h-full">
      <div className="p-3 border-b border-slate-200">
        <button
          onClick={handleNewSession}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-brand-600 text-white rounded-lg hover:bg-brand-700 transition-colors text-sm"
        >
          <Plus className="w-4 h-4" />
          新建会话
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {sessions.length === 0 ? (
          <p className="text-xs text-slate-400 text-center py-8">
            暂无历史会话
          </p>
        ) : (
          sessions.map((s) => (
            <div
              key={s.id}
              onClick={() => onSelectSession(s.id)}
              className={`group p-2.5 rounded-lg cursor-pointer transition-colors ${
                currentSessionId === s.id
                  ? 'bg-white border border-brand-500 shadow-sm'
                  : 'hover:bg-slate-200/60'
              }`}
            >
              <div className="flex items-start gap-2">
                <MessageSquare className="w-4 h-4 text-slate-500 mt-0.5 shrink-0" />
                <div className="flex-1 min-w-0">
                  {editingId === s.id ? (
                    <div className="flex items-center gap-1">
                      <input
                        type="text"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        onClick={(e) => e.stopPropagation()}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') saveEdit(e as any, s.id);
                          if (e.key === 'Escape') cancelEdit(e as any);
                        }}
                        autoFocus
                        className="flex-1 min-w-0 px-1 py-0.5 text-sm border border-slate-300 rounded"
                      />
                      <button onClick={(e) => saveEdit(e, s.id)} className="text-green-600">
                        <Check className="w-3.5 h-3.5" />
                      </button>
                      <button onClick={cancelEdit} className="text-slate-400">
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ) : (
                    <p className="text-sm font-medium text-slate-800 truncate">
                      {s.title}
                    </p>
                  )}
                  <div className="flex items-center justify-between mt-0.5">
                    <span className="text-xs text-slate-500">
                      {formatRounds(s.message_count)} · {formatDate(s.updated_at)}
                    </span>
                  </div>
                </div>

                {editingId !== s.id && (
                  <div className="opacity-0 group-hover:opacity-100 flex gap-1">
                    <button
                      onClick={(e) => startEdit(e, s)}
                      className="text-slate-400 hover:text-slate-600"
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={(e) => handleDelete(e, s.id)}
                      className="text-slate-400 hover:text-red-500"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
