'use client';

import { useState, useRef, useEffect } from 'react';
import { Upload, Trash2, FileText, Loader2 } from 'lucide-react';
import { api, DocumentInfo } from '@/lib/api';

interface Props {
  selectedDocIds: string[];
  onSelectionChange: (ids: string[]) => void;
}

export default function DocumentPanel({ selectedDocIds, onSelectionChange }: Props) {
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadDocs();
  }, []);

  const loadDocs = async () => {
    try {
      const data = await api.listDocuments();
      setDocs(data);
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

  const handleDelete = async (docId: string) => {
    if (!confirm('确定要删除这个文档吗？')) return;
    try {
      await api.deleteDocument(docId);
      await loadDocs();
      onSelectionChange(selectedDocIds.filter((id) => id !== docId));
    } catch (e) {
      console.error(e);
    }
  };

  const toggleSelect = (docId: string) => {
    if (selectedDocIds.includes(docId)) {
      onSelectionChange(selectedDocIds.filter((id) => id !== docId));
    } else {
      onSelectionChange([...selectedDocIds, docId]);
    }
  };

  return (
    <div className="w-80 bg-slate-50 border-r border-slate-200 flex flex-col h-full">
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

        <p className="text-xs text-slate-500 mt-2">
          支持 PDF / Word / Markdown / TXT
        </p>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {docs.length === 0 ? (
          <p className="text-sm text-slate-400 text-center py-8">
            尚未上传文档
          </p>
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
                className={`group flex items-start gap-2 p-3 rounded-lg border transition-colors cursor-pointer ${
                  selectedDocIds.includes(doc.doc_id)
                    ? 'bg-brand-50 border-brand-500'
                    : 'bg-white border-slate-200 hover:border-slate-300'
                }`}
                onClick={() => toggleSelect(doc.doc_id)}
              >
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
                  <p className="text-xs text-slate-500">
                    {doc.chunk_count} 个分片
                  </p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDelete(doc.doc_id);
                  }}
                  className="opacity-0 group-hover:opacity-100 text-red-500 hover:text-red-700 transition-opacity"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
