'use client';

import { useEffect, useRef, useState } from 'react';
import { X, RefreshCw, Loader2, Download, ZoomIn, ZoomOut, Maximize2 } from 'lucide-react';
import { api, DocumentInfo } from '@/lib/api';

interface Props {
  doc: DocumentInfo;
  onClose: () => void;
  onRegenerated?: () => void;
}

export default function MindMapModal({ doc, onClose, onRegenerated }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [rendering, setRendering] = useState(true);
  const [regenerating, setRegenerating] = useState(false);
  const [scale, setScale] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, panX: 0, panY: 0 });

  useEffect(() => {
    if (!doc.mindmap) return;
    renderMermaid();
  }, [doc.mindmap]);

  const renderMermaid = async () => {
    if (!doc.mindmap || !containerRef.current) return;

    setRendering(true);
    setError(null);

    try {
      const mermaid = (await import('mermaid')).default;

      // ⭐ 统一浅色卡片风格：用 themeCSS 强制覆盖 mermaid 默认的花哨配色
      // mermaid mindmap 默认会给每个分支一个高饱和色，这里全部统一成柔和卡片
      mermaid.initialize({
        startOnLoad: false,
        theme: 'base',
        mindmap: {
          padding: 14,
          maxNodeWidth: 200,
        },
        themeVariables: {
          fontFamily: '-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif',
          fontSize: '14px',
          lineColor: '#cbd5e1',
        },
        // ⭐ 关键：themeCSS 直接覆盖节点样式，把所有分支统一成浅蓝卡片
        themeCSS: `
          .mindmap-node > rect,
          .mindmap-node > circle,
          .mindmap-node > ellipse,
          .mindmap-node > polygon,
          .mindmap-node > path {
            fill: #f8fafc !important;
            stroke: #cbd5e1 !important;
            stroke-width: 1.5px !important;
            rx: 10px !important;
            ry: 10px !important;
          }
          .mindmap-node .text-inner-tspan,
          .mindmap-node text {
            fill: #1e293b !important;
            font-weight: 500 !important;
          }
          /* 根节点：深蓝实心圆 */
          .mindmap-node.section-root > circle,
          .mindmap-node.section-root > rect,
          g[class*="section--1"] > circle,
          g[class*="section--1"] > rect {
            fill: #2563eb !important;
            stroke: #1d4ed8 !important;
          }
          .mindmap-node.section-root text,
          g[class*="section--1"] text {
            fill: #ffffff !important;
            font-weight: 700 !important;
          }
          /* 一级节点：浅蓝填充 */
          g[class*="section-0"] > rect,
          g[class*="section-1"] > rect,
          g[class*="section-2"] > rect {
            fill: #eff6ff !important;
            stroke: #93c5fd !important;
          }
          .edge, path.edge {
            stroke: #cbd5e1 !important;
            stroke-width: 2px !important;
          }
        `,
      });

      // 前端保险：清理可能的非法三括号语法（(((...))) -> ((...)))
      let mindmapCode = doc.mindmap
        .replace(/\(\(\(+/g, '((')
        .replace(/\)\)\)+/g, '))')
        .replace(/\[\[\[+/g, '[')
        .replace(/\]\]\]+/g, ']');

      const id = `mindmap-${Date.now()}`;
      const { svg } = await mermaid.render(id, mindmapCode);

      if (containerRef.current) {
        containerRef.current.innerHTML = svg;
        const svgEl = containerRef.current.querySelector('svg');
        if (svgEl) {
          svgEl.style.maxWidth = '100%';
          svgEl.style.maxHeight = '100%';
          svgEl.style.height = 'auto';

          // ⭐ 后处理：给不同层级节点加自定义样式
          // 根节点（class=mindmap-node section--1 或 sectionRoot）加大字体加粗
          const rootNodes = svgEl.querySelectorAll('.section-root, [class*="section--1"]');
          rootNodes.forEach((el) => {
            const text = el.querySelector('text');
            if (text) {
              text.setAttribute('font-size', '18');
              text.setAttribute('font-weight', '700');
            }
          });

          // 一级节点适当突出
          const level1 = svgEl.querySelectorAll('[class*="section-0"], [class*="section-1"]');
          level1.forEach((el) => {
            const text = el.querySelector('text');
            if (text) {
              const currentSize = text.getAttribute('font-size') || '14';
              if (parseFloat(currentSize) < 16) {
                text.setAttribute('font-size', '15');
                text.setAttribute('font-weight', '600');
              }
            }
          });
        }
      }
    } catch (e: any) {
      console.error('Mermaid render error:', e);
      setError(e.message || '思维导图渲染失败');
    } finally {
      setRendering(false);
    }
  };

  const handleRegenerate = async () => {
    if (!confirm('重新生成思维导图？这会同时重新生成摘要，耗时约 30 秒')) return;

    setRegenerating(true);
    try {
      await api.regenerateSummary(doc.doc_id);
      onRegenerated?.();
      alert('已开始重新生成，几十秒后刷新页面查看');
      onClose();
    } catch (e: any) {
      alert(`失败: ${e.message}`);
    } finally {
      setRegenerating(false);
    }
  };

  const handleDownload = () => {
    if (!containerRef.current) return;
    const svgEl = containerRef.current.querySelector('svg');
    if (!svgEl) return;

    const svgData = new XMLSerializer().serializeToString(svgEl);
    const blob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `mindmap-${doc.doc_name.replace(/\.[^.]+$/, '')}.svg`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleZoomIn = () => setScale(s => Math.min(s + 0.2, 3));
  const handleZoomOut = () => setScale(s => Math.max(s - 0.2, 0.4));
  const handleReset = () => {
    setScale(1);
    setPan({ x: 0, y: 0 });
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    setIsDragging(true);
    dragStart.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!isDragging) return;
    setPan({
      x: dragStart.current.panX + (e.clientX - dragStart.current.x),
      y: dragStart.current.panY + (e.clientY - dragStart.current.y),
    });
  };

  const handleMouseUp = () => setIsDragging(false);

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? -0.1 : 0.1;
    setScale(s => Math.max(0.4, Math.min(3, s + delta)));
  };

  return (
    <div
      className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-xl shadow-2xl w-full max-w-6xl h-[85vh] flex flex-col overflow-hidden"
        onClick={e => e.stopPropagation()}
      >
        <div className="border-b border-slate-200 px-6 py-3 flex items-center justify-between">
          <div className="min-w-0 flex-1">
            <h3 className="font-semibold text-slate-800 truncate">
              🧠 思维导图 - {doc.doc_name}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              {doc.summary_status === 'done' ? '已生成' : '尚未生成'}
            </p>
          </div>

          <div className="flex items-center gap-1 ml-2">
            <button onClick={handleZoomOut} className="p-2 text-slate-500 hover:bg-slate-100 rounded" title="缩小">
              <ZoomOut className="w-4 h-4" />
            </button>
            <span className="text-xs text-slate-500 w-12 text-center">{(scale * 100).toFixed(0)}%</span>
            <button onClick={handleZoomIn} className="p-2 text-slate-500 hover:bg-slate-100 rounded" title="放大">
              <ZoomIn className="w-4 h-4" />
            </button>
            <button onClick={handleReset} className="p-2 text-slate-500 hover:bg-slate-100 rounded" title="重置">
              <Maximize2 className="w-4 h-4" />
            </button>
            <div className="w-px h-6 bg-slate-200 mx-1" />
            <button
              onClick={handleDownload}
              disabled={!doc.mindmap || !!error}
              className="p-2 text-slate-500 hover:bg-slate-100 rounded disabled:opacity-30"
              title="下载 SVG"
            >
              <Download className="w-4 h-4" />
            </button>
            <button
              onClick={handleRegenerate}
              disabled={regenerating}
              className="p-2 text-slate-500 hover:bg-slate-100 rounded disabled:opacity-30"
              title="重新生成"
            >
              {regenerating ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            </button>
            <div className="w-px h-6 bg-slate-200 mx-1" />
            <button onClick={onClose} className="p-2 text-slate-500 hover:bg-slate-100 rounded">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div
          className="flex-1 overflow-hidden bg-gradient-to-br from-slate-50 to-blue-50/30 relative"
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={handleMouseUp}
          onWheel={handleWheel}
          style={{ cursor: isDragging ? 'grabbing' : 'grab' }}
        >
          {!doc.mindmap && doc.summary_status !== 'done' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-400">
              <Loader2 className="w-8 h-8 animate-spin mb-2" />
              <p className="text-sm">摘要尚未生成完成，请稍后...</p>
            </div>
          )}

          {!doc.mindmap && doc.summary_status === 'done' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-400">
              <p className="text-sm mb-3">思维导图尚未生成</p>
              <button
                onClick={handleRegenerate}
                className="px-4 py-2 bg-brand-600 text-white rounded text-sm hover:bg-brand-700"
              >
                立即生成
              </button>
            </div>
          )}

          {error && (
            <div className="absolute inset-0 flex flex-col items-center justify-center text-red-600 p-8">
              <p className="font-medium mb-2">渲染失败</p>
              <p className="text-xs text-slate-500 max-w-md text-center break-words">{error}</p>
              <button
                onClick={handleRegenerate}
                className="mt-4 px-4 py-2 bg-brand-600 text-white rounded text-sm hover:bg-brand-700"
              >
                重新生成
              </button>
              {doc.mindmap && (
                <details className="mt-4 text-xs text-slate-400 max-w-md">
                  <summary className="cursor-pointer">查看原始 Mermaid 代码</summary>
                  <pre className="mt-2 bg-slate-100 p-2 rounded overflow-auto max-h-32">
                    {doc.mindmap}
                  </pre>
                </details>
              )}
            </div>
          )}

          {rendering && doc.mindmap && (
            <div className="absolute inset-0 flex items-center justify-center text-slate-400 bg-slate-50/80 z-10">
              <Loader2 className="w-6 h-6 animate-spin" />
            </div>
          )}

          <div
            ref={containerRef}
            className="w-full h-full flex items-center justify-center p-8"
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${scale})`,
              transformOrigin: 'center center',
              transition: isDragging ? 'none' : 'transform 0.2s ease-out',
            }}
          />
        </div>

        <div className="border-t border-slate-200 px-6 py-2 text-xs text-slate-500 flex items-center justify-between">
          <span>💡 鼠标滚轮缩放，拖拽平移</span>
          <span>由 Mermaid.js 渲染</span>
        </div>
      </div>
    </div>
  );
}
