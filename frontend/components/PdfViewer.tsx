'use client';

import { useState, useEffect, useRef } from 'react';
import { X, ChevronLeft, ChevronRight, ZoomIn, ZoomOut, Loader2 } from 'lucide-react';
import { api } from '@/lib/api';

interface Props {
  docId: string;
  docName: string;
  initialPage?: number;
  highlightText?: string;
  onClose: () => void;
}

/**
 * PDF 阅读器：动态加载 react-pdf，避免 SSR 报错
 */
export default function PdfViewer({
  docId, docName, initialPage = 1, highlightText, onClose,
}: Props) {
  const [Document, setDocument] = useState<any>(null);
  const [Page, setPage] = useState<any>(null);
  const [numPages, setNumPages] = useState(0);
  const [pageNum, setPageNum] = useState(initialPage);
  const [scale, setScale] = useState(1.2);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const pageRef = useRef<HTMLDivElement>(null);

  // 动态加载 react-pdf
  useEffect(() => {
    (async () => {
      try {
        const pdfLib = await import('react-pdf');
        const { pdfjs } = pdfLib;

        // 用 CDN 上的 worker，避免本地构建复杂度
        pdfjs.GlobalWorkerOptions.workerSrc =
          `https://unpkg.com/pdfjs-dist@${pdfjs.version}/build/pdf.worker.min.mjs`;

        // 加载样式
        await import('react-pdf/dist/Page/AnnotationLayer.css');
        await import('react-pdf/dist/Page/TextLayer.css');

        setDocument(() => pdfLib.Document);
        setPage(() => pdfLib.Page);
      } catch (e: any) {
        console.error('Failed to load react-pdf:', e);
        setError(`PDF 库加载失败: ${e.message}`);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  // 滚动到指定页（仅初次）
  useEffect(() => {
    if (initialPage > 1 && numPages > 0) {
      setPageNum(Math.min(initialPage, numPages));
    }
  }, [numPages]);

  const onDocLoadSuccess = ({ numPages: n }: { numPages: number }) => {
    setNumPages(n);
  };

  const handlePrev = () => setPageNum(p => Math.max(1, p - 1));
  const handleNext = () => setPageNum(p => Math.min(numPages, p + 1));
  const handleZoomIn = () => setScale(s => Math.min(s + 0.2, 3));
  const handleZoomOut = () => setScale(s => Math.max(s - 0.2, 0.5));

  // 高亮匹配的文本（react-pdf 9.x 有 customTextRenderer）
  const customTextRenderer = (textItem: { str: string }) => {
    if (!highlightText || highlightText.length < 4) return textItem.str;
    try {
      const safe = highlightText
        .replace(/\[PAGE:\d+\]/g, '')
        .trim()
        .slice(0, 50);
      if (!safe) return textItem.str;
      const re = new RegExp(safe.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
      return textItem.str.replace(re, m => `<mark style="background:#fef08a">${m}</mark>`);
    } catch {
      return textItem.str;
    }
  };

  return (
    <div
      className="fixed inset-0 bg-black/40 z-[60] flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-xl shadow-2xl w-full max-w-5xl h-[90vh] flex flex-col overflow-hidden"
        onClick={e => e.stopPropagation()}
      >
        {/* 顶栏 */}
        <div className="border-b border-slate-200 px-4 py-2 flex items-center gap-2">
          <div className="flex-1 min-w-0">
            <p className="font-medium text-sm truncate">{docName}</p>
            <p className="text-xs text-slate-500">PDF 阅读器</p>
          </div>

          <button
            onClick={handlePrev}
            disabled={pageNum <= 1}
            className="p-1.5 text-slate-500 hover:bg-slate-100 rounded disabled:opacity-30"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className="text-xs text-slate-600 w-16 text-center">
            {pageNum} / {numPages || '?'}
          </span>
          <button
            onClick={handleNext}
            disabled={pageNum >= numPages}
            className="p-1.5 text-slate-500 hover:bg-slate-100 rounded disabled:opacity-30"
          >
            <ChevronRight className="w-4 h-4" />
          </button>

          <div className="w-px h-5 bg-slate-200 mx-1" />

          <button onClick={handleZoomOut} className="p-1.5 text-slate-500 hover:bg-slate-100 rounded">
            <ZoomOut className="w-4 h-4" />
          </button>
          <span className="text-xs text-slate-500 w-12 text-center">{(scale * 100).toFixed(0)}%</span>
          <button onClick={handleZoomIn} className="p-1.5 text-slate-500 hover:bg-slate-100 rounded">
            <ZoomIn className="w-4 h-4" />
          </button>

          <div className="w-px h-5 bg-slate-200 mx-1" />

          <button onClick={onClose} className="p-1.5 text-slate-500 hover:bg-slate-100 rounded">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* 内容区 */}
        <div className="flex-1 overflow-auto bg-slate-200 flex items-start justify-center p-4">
          {loading && (
            <div className="flex items-center gap-2 text-slate-500 mt-12">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span className="text-sm">加载 PDF 库...</span>
            </div>
          )}

          {error && (
            <div className="text-red-600 text-sm max-w-md text-center mt-12">
              <p className="font-medium mb-2">加载失败</p>
              <p className="text-xs text-slate-500">{error}</p>
              <p className="text-xs text-slate-500 mt-3">
                提示：可以在浏览器中直接打开{' '}
                <a
                  href={api.getPdfUrl(docId)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-brand-600 underline"
                >
                  PDF 链接
                </a>
              </p>
            </div>
          )}

          {!loading && !error && Document && Page && (
            <div ref={pageRef}>
              <Document
                file={api.getPdfUrl(docId)}
                onLoadSuccess={onDocLoadSuccess}
                onLoadError={(e: any) => setError(`PDF 加载失败: ${e.message}`)}
                loading={
                  <div className="flex items-center gap-2 text-slate-500 mt-12">
                    <Loader2 className="w-5 h-5 animate-spin" />
                    <span className="text-sm">渲染中...</span>
                  </div>
                }
              >
                <Page
                  pageNumber={pageNum}
                  scale={scale}
                  customTextRenderer={customTextRenderer}
                />
              </Document>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
