'use client';

import { useState, useEffect } from 'react';
import {
  BarChart3, Plus, Trash2, Play, FileText, Clock, CheckCircle2,
  Loader2, AlertCircle, X, ChevronDown, ChevronRight,
} from 'lucide-react';
import {
  api, EvalDataset, EvalDatasetDetail, EvalConfig, EvalRun, EvalRunDetail,
  DocumentInfo,
} from '@/lib/api';

type Tab = 'datasets' | 'runs' | 'compare';

interface Props {
  onClose: () => void;
}

export default function EvalPanel({ onClose }: Props) {
  const [tab, setTab] = useState<Tab>('datasets');

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl w-full max-w-6xl h-[90vh] flex flex-col overflow-hidden">
        {/* 顶栏 */}
        <div className="border-b border-slate-200 px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-brand-600" />
            <h2 className="text-lg font-semibold">评测系统</h2>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab 切换 */}
        <div className="border-b border-slate-200 px-6 flex gap-1">
          {([
            ['datasets', '📦 测试集管理'],
            ['runs', '🚀 评测运行'],
            ['compare', '📊 配置对比'],
          ] as [Tab, string][]).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                tab === key
                  ? 'border-brand-600 text-brand-700'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* 内容 */}
        <div className="flex-1 overflow-y-auto p-6">
          {tab === 'datasets' && <DatasetsTab />}
          {tab === 'runs' && <RunsTab />}
          {tab === 'compare' && <CompareTab />}
        </div>
      </div>
    </div>
  );
}

// ============================================================
// Tab 1：测试集管理
// ============================================================
function DatasetsTab() {
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [selected, setSelected] = useState<EvalDatasetDetail | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showAddSample, setShowAddSample] = useState(false);
  const [docs, setDocs] = useState<DocumentInfo[]>([]);

  useEffect(() => { loadDatasets(); loadDocs(); }, []);

  const loadDatasets = async () => {
    try {
      const data = await api.listDatasets();
      setDatasets(data);
    } catch (e) { console.error(e); }
  };

  const loadDocs = async () => {
    try {
      const data = await api.listDocuments();
      setDocs(data);
    } catch (e) { console.error(e); }
  };

  const loadDataset = async (id: number) => {
    try {
      const data = await api.getDataset(id);
      setSelected(data);
    } catch (e) { console.error(e); }
  };

  return (
    <div className="grid grid-cols-12 gap-4 h-full">
      {/* 左侧：数据集列表 */}
      <div className="col-span-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold">测试集</h3>
          <button
            onClick={() => setShowCreate(true)}
            className="text-xs flex items-center gap-1 px-2 py-1 bg-brand-600 text-white rounded hover:bg-brand-700"
          >
            <Plus className="w-3 h-3" /> 新建
          </button>
        </div>
        <div className="space-y-2">
          {datasets.length === 0 ? (
            <p className="text-sm text-slate-400 text-center py-6">暂无测试集</p>
          ) : datasets.map(d => (
            <div
              key={d.id}
              onClick={() => loadDataset(d.id)}
              className={`p-3 border rounded-lg cursor-pointer transition-colors ${
                selected?.id === d.id ? 'bg-brand-50 border-brand-500' : 'hover:bg-slate-50'
              }`}
            >
              <p className="text-sm font-medium">{d.name}</p>
              <p className="text-xs text-slate-500 mt-1">{d.sample_count} 个样本</p>
              {d.description && <p className="text-xs text-slate-500 mt-1">{d.description}</p>}
            </div>
          ))}
        </div>
      </div>

      {/* 右侧：样本列表 */}
      <div className="col-span-8 border-l border-slate-200 pl-4">
        {selected ? (
          <>
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold">{selected.name} - 样本</h3>
              <button
                onClick={() => setShowAddSample(true)}
                className="text-xs flex items-center gap-1 px-2 py-1 bg-brand-600 text-white rounded hover:bg-brand-700"
              >
                <Plus className="w-3 h-3" /> 添加样本
              </button>
            </div>
            <div className="space-y-2">
              {selected.samples.length === 0 ? (
                <p className="text-sm text-slate-400 text-center py-6">还没有样本，点击右上角添加</p>
              ) : selected.samples.map((s, i) => (
                <div key={s.id} className="p-3 bg-slate-50 rounded-lg text-sm">
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs text-slate-400 mt-0.5">#{i + 1}</span>
                    <div className="flex-1">
                      <p className="font-medium text-slate-800">Q: {s.question}</p>
                      <p className="text-slate-600 mt-1 text-xs">期望答案: {s.expected_answer}</p>
                      {s.expected_keywords.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-2">
                          {s.expected_keywords.map((k, j) => (
                            <span key={j} className="text-[10px] bg-slate-200 px-1.5 py-0.5 rounded">
                              {k}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                    <button
                      onClick={async () => {
                        if (confirm('删除此样本？')) {
                          await api.deleteSample(selected.id, s.id);
                          loadDataset(selected.id);
                        }
                      }}
                      className="text-slate-400 hover:text-red-500"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </>
        ) : (
          <div className="text-center text-slate-400 py-12">← 选择左侧的测试集查看样本</div>
        )}
      </div>

      {showCreate && (
        <CreateDatasetModal
          onClose={() => setShowCreate(false)}
          onCreated={() => { loadDatasets(); setShowCreate(false); }}
        />
      )}

      {showAddSample && selected && (
        <AddSampleModal
          datasetId={selected.id}
          docs={docs}
          onClose={() => setShowAddSample(false)}
          onAdded={() => { loadDataset(selected.id); setShowAddSample(false); }}
        />
      )}
    </div>
  );
}

function CreateDatasetModal({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');

  const handleCreate = async () => {
    if (!name.trim()) return;
    try {
      await api.createDataset({ name: name.trim(), description: desc.trim() || undefined });
      onCreated();
    } catch (e: any) {
      alert(e.message);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 z-[60] flex items-center justify-center">
      <div className="bg-white rounded-xl shadow-2xl w-96 p-6">
        <h3 className="font-semibold mb-4">新建测试集</h3>
        <div className="space-y-3">
          <input
            value={name} onChange={e => setName(e.target.value)}
            placeholder="名称，如「论文 QA 基础测试」"
            className="w-full px-3 py-2 border border-slate-300 rounded text-sm"
          />
          <textarea
            value={desc} onChange={e => setDesc(e.target.value)}
            placeholder="描述（可选）"
            rows={3}
            className="w-full px-3 py-2 border border-slate-300 rounded text-sm"
          />
        </div>
        <div className="flex gap-2 mt-4 justify-end">
          <button onClick={onClose} className="px-4 py-2 text-sm text-slate-600">取消</button>
          <button onClick={handleCreate} className="px-4 py-2 text-sm bg-brand-600 text-white rounded">
            创建
          </button>
        </div>
      </div>
    </div>
  );
}

function AddSampleModal({
  datasetId, docs, onClose, onAdded,
}: {
  datasetId: number; docs: DocumentInfo[]; onClose: () => void; onAdded: () => void;
}) {
  const [question, setQuestion] = useState('');
  const [expected, setExpected] = useState('');
  const [keywords, setKeywords] = useState('');
  const [docIds, setDocIds] = useState<string[]>([]);

  const handleAdd = async () => {
    if (!question.trim() || !expected.trim()) {
      alert('问题和期望答案必填');
      return;
    }
    try {
      await api.addSample(datasetId, {
        question: question.trim(),
        expected_answer: expected.trim(),
        expected_keywords: keywords.split(',').map(s => s.trim()).filter(Boolean),
        doc_ids: docIds,
      });
      onAdded();
    } catch (e: any) {
      alert(e.message);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 z-[60] flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl w-[600px] max-h-[90vh] overflow-y-auto p-6">
        <h3 className="font-semibold mb-4">添加测试样本</h3>
        <div className="space-y-3">
          <div>
            <label className="block text-xs text-slate-600 mb-1">问题 *</label>
            <textarea
              value={question} onChange={e => setQuestion(e.target.value)}
              rows={2}
              className="w-full px-3 py-2 border border-slate-300 rounded text-sm"
              placeholder="例：这篇论文的主要贡献是什么？"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">期望答案 *</label>
            <textarea
              value={expected} onChange={e => setExpected(e.target.value)}
              rows={3}
              className="w-full px-3 py-2 border border-slate-300 rounded text-sm"
              placeholder="例：本文提出了 X 方法，主要贡献是 Y..."
            />
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">
              期望关键词（英文逗号分隔，用于快速命中检测）
            </label>
            <input
              value={keywords} onChange={e => setKeywords(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded text-sm"
              placeholder="例：Arm CCA, CAEC, 209x"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-600 mb-1">
              限定文档（不选则在所有文档中搜索）
            </label>
            <div className="space-y-1 max-h-32 overflow-y-auto border border-slate-200 rounded p-2">
              {docs.map(d => (
                <label key={d.doc_id} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={docIds.includes(d.doc_id)}
                    onChange={e => {
                      setDocIds(prev =>
                        e.target.checked
                          ? [...prev, d.doc_id]
                          : prev.filter(id => id !== d.doc_id)
                      );
                    }}
                  />
                  {d.doc_name}
                </label>
              ))}
            </div>
          </div>
        </div>
        <div className="flex gap-2 mt-5 justify-end">
          <button onClick={onClose} className="px-4 py-2 text-sm text-slate-600">取消</button>
          <button onClick={handleAdd} className="px-4 py-2 text-sm bg-brand-600 text-white rounded">
            添加
          </button>
        </div>
      </div>
    </div>
  );
}

// ============================================================
// Tab 2：评测运行
// ============================================================
function RunsTab() {
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [configs, setConfigs] = useState<EvalConfig[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [selectedDataset, setSelectedDataset] = useState<number | null>(null);
  const [selectedConfig, setSelectedConfig] = useState<string>('hybrid');
  const [selectedRun, setSelectedRun] = useState<EvalRunDetail | null>(null);

  useEffect(() => {
    Promise.all([api.listDatasets(), api.listConfigs(), api.listRuns()])
      .then(([d, c, r]) => {
        setDatasets(d);
        setConfigs(c);
        setRuns(r);
      })
      .catch(console.error);
  }, []);

  // 轮询 running 状态的 run
  useEffect(() => {
    const hasRunning = runs.some(r => r.status === 'running' || r.status === 'pending');
    if (!hasRunning) return;
    const timer = setInterval(async () => {
      const data = await api.listRuns();
      setRuns(data);
    }, 2000);
    return () => clearInterval(timer);
  }, [runs]);

  const handleRun = async () => {
    if (!selectedDataset) {
      alert('请先选择测试集');
      return;
    }
    try {
      await api.createRun({ dataset_id: selectedDataset, config_name: selectedConfig });
      const data = await api.listRuns();
      setRuns(data);
    } catch (e: any) {
      alert(e.message);
    }
  };

  const handleViewRun = async (id: number) => {
    try {
      const data = await api.getRun(id);
      setSelectedRun(data);
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="space-y-4">
      {/* 启动评测 */}
      <div className="p-4 bg-slate-50 rounded-lg border border-slate-200">
        <h3 className="font-semibold text-sm mb-3">启动新评测</h3>
        <div className="grid grid-cols-3 gap-3">
          <select
            value={selectedDataset || ''}
            onChange={e => setSelectedDataset(e.target.value ? Number(e.target.value) : null)}
            className="px-3 py-2 border border-slate-300 rounded text-sm"
          >
            <option value="">选择测试集</option>
            {datasets.map(d => (
              <option key={d.id} value={d.id}>{d.name} ({d.sample_count})</option>
            ))}
          </select>
          <select
            value={selectedConfig}
            onChange={e => setSelectedConfig(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded text-sm"
          >
            {configs.map(c => (
              <option key={c.key} value={c.key}>{c.name}</option>
            ))}
          </select>
          <button
            onClick={handleRun}
            disabled={!selectedDataset}
            className="flex items-center justify-center gap-2 px-4 py-2 bg-brand-600 text-white rounded text-sm hover:bg-brand-700 disabled:opacity-50"
          >
            <Play className="w-4 h-4" /> 开始评测
          </button>
        </div>
      </div>

      {/* 历史 runs */}
      <div>
        <h3 className="font-semibold text-sm mb-3">评测历史</h3>
        {runs.length === 0 ? (
          <p className="text-sm text-slate-400 text-center py-6">暂无评测记录</p>
        ) : (
          <div className="border border-slate-200 rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs">
                <tr>
                  <th className="text-left px-3 py-2 font-medium">ID</th>
                  <th className="text-left px-3 py-2 font-medium">配置</th>
                  <th className="text-left px-3 py-2 font-medium">状态</th>
                  <th className="text-left px-3 py-2 font-medium">进度</th>
                  <th className="text-left px-3 py-2 font-medium">关键词命中</th>
                  <th className="text-left px-3 py-2 font-medium">忠实度</th>
                  <th className="text-left px-3 py-2 font-medium">相关度</th>
                  <th className="text-left px-3 py-2 font-medium">延迟</th>
                  <th className="text-left px-3 py-2 font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {runs.map(r => (
                  <tr key={r.id} className="border-t border-slate-200 hover:bg-slate-50">
                    <td className="px-3 py-2 text-xs text-slate-500">#{r.id}</td>
                    <td className="px-3 py-2">{r.config_label}</td>
                    <td className="px-3 py-2"><StatusBadge status={r.status} /></td>
                    <td className="px-3 py-2 text-xs">
                      {r.completed_samples}/{r.total_samples}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {r.status === 'done' ? `${(r.keyword_hit_rate * 100).toFixed(0)}%` : '-'}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {r.status === 'done' ? r.faithfulness_avg.toFixed(2) : '-'}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {r.status === 'done' ? r.relevance_avg.toFixed(2) : '-'}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {r.status === 'done' ? `${r.latency_avg_ms.toFixed(0)}ms` : '-'}
                    </td>
                    <td className="px-3 py-2">
                      <button
                        onClick={() => handleViewRun(r.id)}
                        className="text-xs text-brand-600 hover:underline"
                      >
                        查看详情
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selectedRun && (
        <RunDetailModal run={selectedRun} onClose={() => setSelectedRun(null)} />
      )}
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { label: string; cls: string; icon: any }> = {
    pending: { label: '等待', cls: 'bg-slate-100 text-slate-600', icon: Clock },
    running: { label: '运行中', cls: 'bg-blue-50 text-blue-700', icon: Loader2 },
    done: { label: '完成', cls: 'bg-green-50 text-green-700', icon: CheckCircle2 },
    failed: { label: '失败', cls: 'bg-red-50 text-red-700', icon: AlertCircle },
  };
  const meta = map[status] || map.pending;
  const Icon = meta.icon;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs ${meta.cls}`}>
      <Icon className={`w-3 h-3 ${status === 'running' ? 'animate-spin' : ''}`} />
      {meta.label}
    </span>
  );
}

function RunDetailModal({ run, onClose }: { run: EvalRunDetail; onClose: () => void }) {
  return (
    <div className="fixed inset-0 bg-black/40 z-[60] flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl w-[900px] max-h-[85vh] overflow-y-auto p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-semibold">
            评测详情 #{run.run.id} - {run.run.config_label}
          </h3>
          <button onClick={onClose}><X className="w-5 h-5" /></button>
        </div>

        <div className="grid grid-cols-4 gap-3 mb-4">
          <MetricCard label="关键词命中" value={`${(run.run.keyword_hit_rate * 100).toFixed(0)}%`} />
          <MetricCard label="忠实度" value={run.run.faithfulness_avg.toFixed(2)} />
          <MetricCard label="相关度" value={run.run.relevance_avg.toFixed(2)} />
          <MetricCard label="平均延迟" value={`${run.run.latency_avg_ms.toFixed(0)}ms`} />
        </div>

        <div className="space-y-2">
          {run.results.map((r, i) => (
            <details key={r.id} className="border border-slate-200 rounded-lg p-3 text-sm">
              <summary className="cursor-pointer flex items-center gap-2">
                <span className="text-xs text-slate-400">#{i + 1}</span>
                <span className="font-medium truncate flex-1">{r.question}</span>
                <span className="text-xs">
                  关键词 {r.keyword_hits}/{r.keyword_total}
                  · 忠实 {r.faithfulness.toFixed(2)}
                  · 相关 {r.relevance.toFixed(2)}
                </span>
              </summary>
              <div className="mt-3 space-y-2 text-xs">
                <div>
                  <span className="text-slate-500">期望答案：</span>
                  <p className="mt-1 bg-slate-50 p-2 rounded">{r.expected_answer}</p>
                </div>
                <div>
                  <span className="text-slate-500">实际答案：</span>
                  <p className="mt-1 bg-slate-50 p-2 rounded">{r.actual_answer}</p>
                </div>
                {r.judge_reason && (
                  <div>
                    <span className="text-slate-500">评判理由：</span>
                    <p className="mt-1 italic text-slate-600">{r.judge_reason}</p>
                  </div>
                )}
              </div>
            </details>
          ))}
        </div>
      </div>
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-slate-50 rounded-lg p-3 text-center">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold mt-1 text-brand-700">{value}</p>
    </div>
  );
}

// ============================================================
// Tab 3：配置对比
// ============================================================
function CompareTab() {
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [selectedDataset, setSelectedDataset] = useState<number | null>(null);
  const [runs, setRuns] = useState<EvalRun[]>([]);

  useEffect(() => {
    api.listDatasets().then(setDatasets);
  }, []);

  useEffect(() => {
    if (!selectedDataset) return;
    api.listRuns(selectedDataset).then(setRuns);
  }, [selectedDataset]);

  const doneRuns = runs.filter(r => r.status === 'done');

  return (
    <div className="space-y-4">
      <div>
        <label className="block text-xs text-slate-600 mb-1">选择测试集</label>
        <select
          value={selectedDataset || ''}
          onChange={e => setSelectedDataset(e.target.value ? Number(e.target.value) : null)}
          className="px-3 py-2 border border-slate-300 rounded text-sm w-full max-w-md"
        >
          <option value="">选择测试集</option>
          {datasets.map(d => (
            <option key={d.id} value={d.id}>{d.name}</option>
          ))}
        </select>
      </div>

      {selectedDataset && doneRuns.length === 0 && (
        <p className="text-sm text-slate-400 text-center py-12">
          此测试集还没有完成的评测，请先去「评测运行」跑几次
        </p>
      )}

      {doneRuns.length > 0 && (
        <>
          <h3 className="font-semibold text-sm">指标对比</h3>
          <div className="border border-slate-200 rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs">
                <tr>
                  <th className="text-left px-3 py-2">配置</th>
                  <th className="text-left px-3 py-2">关键词命中</th>
                  <th className="text-left px-3 py-2">忠实度</th>
                  <th className="text-left px-3 py-2">相关度</th>
                  <th className="text-left px-3 py-2">平均延迟</th>
                </tr>
              </thead>
              <tbody>
                {doneRuns.map(r => (
                  <tr key={r.id} className="border-t border-slate-200">
                    <td className="px-3 py-2 font-medium">{r.config_label}</td>
                    <td className="px-3 py-2">
                      <BarMetric value={r.keyword_hit_rate} label={`${(r.keyword_hit_rate * 100).toFixed(0)}%`} />
                    </td>
                    <td className="px-3 py-2">
                      <BarMetric value={r.faithfulness_avg} label={r.faithfulness_avg.toFixed(2)} />
                    </td>
                    <td className="px-3 py-2">
                      <BarMetric value={r.relevance_avg} label={r.relevance_avg.toFixed(2)} />
                    </td>
                    <td className="px-3 py-2">{r.latency_avg_ms.toFixed(0)}ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-xs text-slate-500 mt-4">
            💡 提示：可以把此对比表截图放进项目 README 或简历，是非常有说服力的工程化证据
          </p>
        </>
      )}
    </div>
  );
}

function BarMetric({ value, label }: { value: number; label: string }) {
  const pct = Math.min(100, Math.max(0, value * 100));
  return (
    <div className="flex items-center gap-2">
      <div className="w-24 h-2 bg-slate-100 rounded overflow-hidden">
        <div className="h-full bg-brand-500" style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs w-12">{label}</span>
    </div>
  );
}
