'use client';

import { useState } from 'react';
import { Wrench, ChevronDown, ChevronRight, CheckCircle2, Loader2 } from 'lucide-react';

export interface ToolTraceStep {
  type: 'call' | 'result';
  name: string;
  args?: Record<string, any>;
  result?: string;
  iteration?: number;
}

interface Props {
  trace: ToolTraceStep[];
  isRunning?: boolean;
}

const TOOL_LABELS: Record<string, { label: string; emoji: string }> = {
  search_documents: { label: '文档检索', emoji: '🔍' },
  get_document_summary: { label: '获取摘要', emoji: '📋' },
  list_documents: { label: '列出文档', emoji: '📚' },
  compare_documents: { label: '对比文档', emoji: '⚖️' },
  extract_keywords: { label: '提取关键词', emoji: '🏷️' },
};

export default function AgentTrace({ trace, isRunning }: Props) {
  const [expanded, setExpanded] = useState(true);
  const [expandedSteps, setExpandedSteps] = useState<Set<number>>(new Set());

  if (trace.length === 0 && !isRunning) return null;

  // 按顺序把 call/result 配对
  const grouped: Array<{ call: ToolTraceStep; result?: ToolTraceStep }> = [];
  let pendingCall: ToolTraceStep | null = null;
  for (const step of trace) {
    if (step.type === 'call') {
      if (pendingCall) {
        grouped.push({ call: pendingCall });
      }
      pendingCall = step;
    } else if (step.type === 'result' && pendingCall) {
      grouped.push({ call: pendingCall, result: step });
      pendingCall = null;
    }
  }
  if (pendingCall) {
    grouped.push({ call: pendingCall });
  }

  const toggleStep = (idx: number) => {
    setExpandedSteps((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  return (
    <div className="mb-3 border border-slate-200 rounded-lg bg-slate-50 overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 transition-colors"
      >
        {expanded ? (
          <ChevronDown className="w-3.5 h-3.5" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5" />
        )}
        <Wrench className="w-3.5 h-3.5 text-brand-600" />
        <span>Agent 思考过程</span>
        <span className="text-slate-500">（{grouped.length} 步）</span>
        {isRunning && <Loader2 className="w-3.5 h-3.5 animate-spin text-brand-600 ml-auto" />}
      </button>

      {expanded && (
        <div className="px-3 pb-3 space-y-2">
          {grouped.map((step, idx) => {
            const meta = TOOL_LABELS[step.call.name] || { label: step.call.name, emoji: '🔧' };
            const isExpanded = expandedSteps.has(idx);
            const hasResult = !!step.result;

            return (
              <div
                key={idx}
                className="bg-white border border-slate-200 rounded-md overflow-hidden text-xs"
              >
                <button
                  onClick={() => toggleStep(idx)}
                  className="w-full flex items-center gap-2 px-3 py-2 hover:bg-slate-50 transition-colors text-left"
                >
                  <span className="text-slate-400 font-mono">#{idx + 1}</span>
                  <span>{meta.emoji}</span>
                  <span className="font-medium text-slate-800">{meta.label}</span>
                  <span className="text-slate-400 ml-1">{step.call.name}</span>
                  {hasResult ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-green-500 ml-auto" />
                  ) : (
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-400 ml-auto" />
                  )}
                </button>

                {isExpanded && (
                  <div className="border-t border-slate-200 p-2 space-y-2 bg-slate-50/50">
                    <div>
                      <div className="text-slate-500 mb-1">参数：</div>
                      <pre className="bg-slate-100 p-2 rounded text-[10px] leading-relaxed overflow-x-auto">
                        {JSON.stringify(step.call.args, null, 2)}
                      </pre>
                    </div>
                    {hasResult && step.result?.result && (
                      <div>
                        <div className="text-slate-500 mb-1">返回结果：</div>
                        <pre className="bg-slate-100 p-2 rounded text-[10px] leading-relaxed whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
                          {step.result.result.length > 800
                            ? step.result.result.slice(0, 800) + '\n...(已截断)'
                            : step.result.result}
                        </pre>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {isRunning && grouped.every((g) => g.result) && (
            <div className="text-xs text-slate-500 italic text-center py-1">
              正在生成最终答案...
            </div>
          )}
        </div>
      )}
    </div>
  );
}
