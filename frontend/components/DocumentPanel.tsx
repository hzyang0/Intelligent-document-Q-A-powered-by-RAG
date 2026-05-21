'use client';

import { useState, useRef, useEffect } from 'react';
import {
  Upload, Trash2, FileText, Loader2, CheckCircle2,
  RefreshCw, AlertCircle, Clock, Brain, BookOpen,
} from 'lucide-react';
import { api, DocumentInfo } from '@/lib/api';
import MindMapModal from './MindMapModal';

interface Props {
  selectedDocIds: string[];
  onSelectionChange: (ids: string[]) => void;
}

export default function DocumentPanel({ selectedDocIds, onSelectionChange }: Props) {
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mindmapDoc, setMindmapDoc] = useState<DocumentInfo | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadDocs();
    const timer = setInterval(loadDocs, 5000);
    return () => clearInterval(timer);
  }, []);

  const loadDocs = async () => {
    try {
      const data = await api.listDocuments();
      setDocs(data);

      // 如果当前打开的文档详情更新了，同步刷新
      if (mindmapDoc) {
        const updated = data.find(d => d.doc_id === mindmapDoc.doc_id);
        if (updated && updated.summary_status !== mindmapDoc.summary_status) {
          setMindmapDoc(updated);
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setError(null);
    try {
      await api.uploadDocument(file);
      await loadDocs();
    } catch (err: any) {
      setError(err.message || 'Upload failed');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDelete = async (e: React.MouseEvent, docId: string) => {
    e.stopPropagation();
    if (!confirm('确定要删除这个文档吗？')) return;
    try {
      await api.deleteDocument(docId);
      await loadDocs();
      onSelectionChange(selectedDocIds.filter((id) => id !== docId));
    } catch (e) {
      console.error(e);
    }
  };

  const handleRegenerate = async (e: React.MouseEvent, docId: string) => {
    e.stopPropagation();
    try {
      await api.regenerateSummary(docId);
      await loadDocs();
    } catch (e) {
      console.error(e);
    }
  };

  const handleShowMindMap = async (e: React.MouseEvent, doc: DocumentInfo) => {
    e.stopPropagation();
    // 拉最新数据（mindmap 字段可能是后台刚生成的）
    try {
      const latest = await api.getDocument(doc.doc_id);
      setMindmapDoc(latest);
    } catch (err) {
      setMindmapDoc(doc);
    }
  };

  const toggleSelect = (docId: string) => {
    if (selectedDocIds.includes(docId)) {
      onSelectionChange(selectedDocIds.filter((id) => id !== docId));
    } else {
      onSelectionChange([...selectedDocIds, docId]);
    }
  };

  const renderStatusBadge = (status: string) => {
    switch (status) {
      case 'done':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] text-green-700 bg-green-50 px-1.5 py-0.5 rounded">
            <CheckCircle2 className="w-3 h-3" />
            就绪
          </span>
        );
      case 'generating':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] text-blue-700 bg-blue-50 px-1.5 py-0.5 rounded">
            <Loader2 className="w-3 h-3 animate-spin" />
            生成中
          </span>
        );
      case 'pending':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
            <Clock className="w-3 h-3" />
            待生成
          </span>
        );
      case 'failed':
        return (
          <span className="inline-flex items-center gap-1 text-[10px] text-red-600 bg-red-50 px-1.5 py-0.5 rounded">
            <AlertCircle className="w-3 h-3" />
            失败
          </span>
        );
      default:
        return null;
    }
  };

  return (
    <div className="w-72 bg-slate-50 border-r border-slate-200 flex flex-col h-full">
      <div className="p-4 border-b border-slate-200">
        <h2 className="text-lg font-semibold text-slate-800 mb-3">文档库</h2>

        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,.md,.txt"
          onChange={handleUpload}
          className="hidden"
        />
        <button
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-brand-600 text-white rounded-lg hover:bg-brand-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {uploading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              处理中...
            </>
          ) : (
            <>
              <Upload className="w-4 h-4" />
              上传文档
            </>
          )}
        </button>

        {error && (
          <div className="mt-2 text-sm text-red-600 bg-red-50 px-3 py-2 rounded">
            {error}
          </div>
        )}

        <p className="text-xs text-slate-500 mt-2">支持 PDF / Word / Markdown / TXT</p>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {docs.length === 0 ? (
          <p className="text-sm text-slate-400 text-center py-8">尚未上传文档</p>
        ) : (
          <>
            <p className="text-xs text-slate-500 px-1 pb-1">
              {selectedDocIds.length === 0
                ? '勾选文档可限定检索范围（默认全部）'
                : `已选 ${selectedDocIds.length} 个文档`}
            </p>
            {docs.map((doc) => (
              <div
                key={doc.doc_id}
                className={`group p-3 rounded-lg border transition-colors cursor-pointer ${
                  selectedDocIds.includes(doc.doc_id)
                    ? 'bg-brand-50 border-brand-500'
                    : 'bg-white border-slate-200 hover:border-slate-300'
                }`}
                onClick={() => toggleSelect(doc.doc_id)}
              >
                <div className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    checked={selectedDocIds.includes(doc.doc_id)}
                    onChange={() => toggleSelect(doc.doc_id)}
                    className="mt-1"
                    onClick={(e) => e.stopPropagation()}
                  />
                  <FileText className="w-4 h-4 text-slate-500 mt-0.5 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-800 truncate">
                      {doc.doc_name}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {doc.chunk_count} 个分片
                    </p>
                    <div className="mt-1.5 flex items-center gap-1.5">
                      {renderStatusBadge(doc.summary_status)}
                    </div>
                  </div>
                </div>

                {/* 操作行：思维导图永远显示，其他按钮 hover 出现 */}
                <div className="mt-2 flex items-center gap-1 justify-end">
                  {doc.summary_status === 'done' && (
                    <button
                      onClick={(e) => handleShowMindMap(e, doc)}
                      className="text-[10px] flex items-center gap-1 px-2 py-1 bg-indigo-50 text-indigo-700 rounded hover:bg-indigo-100"
                      title="查看思维导图"
                    >
                      <Brain className="w-3 h-3" /> 思维导图
                    </button>
                  )}

                  <div className="opacity-0 group-hover:opacity-100 flex gap-1 transition-opacity">
                    {(doc.summary_status === 'failed' || doc.summary_status === 'done') && (
                      <button
                        onClick={(e) => handleRegenerate(e, doc.doc_id)}
                        className="text-slate-400 hover:text-brand-600 p-1"
                        title="重新生成摘要"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                      </button>
                    )}
                    <button
                      onClick={(e) => handleDelete(e, doc.doc_id)}
                      className="text-slate-400 hover:text-red-500 p-1"
                      title="删除"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </>
        )}
      </div>

      {mindmapDoc && (
        <MindMapModal
          doc={mindmapDoc}
          onClose={() => setMindmapDoc(null)}
          onRegenerated={loadDocs}
        />
      )}
    </div>
  );
}
