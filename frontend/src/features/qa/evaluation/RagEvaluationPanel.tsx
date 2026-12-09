import React, { useMemo, useState } from 'react';
import { Play, RefreshCw, Search } from 'lucide-react';
import { QaVisualPayload } from '../../../lib/qa-catalog';
import { QaVisualRenderer } from '../QaVisualRenderer';
import { EvalErrorState, EvalLoadingState, EvalStatusBadge, KpiCard } from './evalUiHelpers';

interface RagEvaluationPanelProps {
  data: any;
  loading: boolean;
  running: boolean;
  error: string | null;
  onRunLive: () => void;
  onRetry: () => void;
}

type RagTabId = 'slices' | 'ablation' | 'queries';

const RAG_SLICE_LABELS: Record<string, string> = {
  direct: 'Truy vấn trực tiếp',
  indirect_typo_en: 'Không dấu / Tiếng Anh',
  temporal_oos_trap: 'Bẫy hết hạn / Ngoài phạm vi',
};

export const RagEvaluationPanel: React.FC<RagEvaluationPanelProps> = ({
  data,
  loading,
  running,
  error,
  onRunLive,
  onRetry,
}) => {
  const [activeTab, setActiveTab] = useState<RagTabId>('slices');
  const [queryFilter, setQueryFilter] = useState<'all' | 'trap' | 'indirect' | 'miss'>('all');
  const [searchText, setSearchText] = useState('');

  const overview = data?.overview;
  const bmRag = data?.bm_rag;
  const e05 = data?.e05;
  const e06 = data?.e06;

  const filteredQueries = useMemo(() => {
    const rows = e05?.query_results || [];
    return rows.filter((r: any) => {
      if (queryFilter === 'trap' && r.slice !== 'temporal_oos_trap') return false;
      if (queryFilter === 'indirect' && r.slice !== 'indirect_typo_en') return false;
      if (queryFilter === 'miss' && r.status !== 'FAIL') return false;
      if (searchText.trim()) {
        const q = searchText.toLowerCase();
        return (
          String(r.query || '').toLowerCase().includes(q) ||
          String(r.query_id || '').toLowerCase().includes(q) ||
          (r.relevant_doc_ids || []).join(',').toLowerCase().includes(q) ||
          (r.retrieved_doc_ids || []).join(',').toLowerCase().includes(q) ||
          (r.trapped_doc_ids || []).join(',').toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [e05, queryFilter, searchText]);

  if (loading && !data) {
    return <EvalLoadingState label="Đang tải dữ liệu đánh giá RAG..." />;
  }

  if (error && !data) {
    return (
      <EvalErrorState
        title="Không tải được dữ liệu RAG"
        error={error}
        actionLabel="Thử lại"
        onAction={onRetry}
        busy={loading}
      />
    );
  }

  const prod = e05?.production_bm25 || {};
  const slices = prod.slices || {};
  const methods: any[] = e06?.ablation_methods || [];

  const sliceBarVisual: QaVisualPayload = {
    archetype: 'comparison_bars',
    title: 'Recall@3 theo 3 nhóm câu hỏi',
    subtitle: '',
    badgeNote: `Phủ ${e05?.corpus?.coverage_pct ?? 0}% policy`,
    comparisonRows: Object.entries(RAG_SLICE_LABELS).map(([k, lbl]) => {
      const s = slices[k] || {};
      const rec = Number(s.recall_at_3_pct ?? 0);
      return {
        label: `${lbl} (${s.total ?? 0} câu)`,
        primaryValue: rec,
        primaryLabel: `Recall@3: ${rec}%`,
        secondaryLabel: `MRR: ${s.mrr_at_3 ?? '—'} • Lọt cũ: ${s.expired_leak_rate_pct ?? 0}%`,
        status: rec >= 95 ? 'best' : rec >= 85 ? 'baseline' : 'warning',
      };
    }),
  };

  const ablationVisual: QaVisualPayload = {
    archetype: 'comparison_bars',
    title: 'So sánh 5 phương pháp truy xuất',
    subtitle: '',
    badgeNote: 'Mục tiêu CPU: P95 < 15 ms',
    comparisonRows: methods.map((m: any) => ({
      label: m.display_name,
      primaryValue: m.recall_at_3_pct,
      primaryLabel: `Recall@3: ${m.recall_at_3_pct}%`,
      secondaryLabel: `P95: ${m.p95_ms} ms (${m.source === 'live_cpu_70q' ? 'Live 70q' : 'Bench 55q'})`,
      status: m.p95_under_15ms && m.recall_at_3_pct >= 97 ? 'best' : m.p95_under_15ms ? 'baseline' : 'warning',
    })),
  };

  const tabs: Array<{ id: RagTabId; label: string }> = [
    { id: 'slices', label: 'Theo nhóm câu hỏi' },
    { id: 'ablation', label: 'So sánh 5 phương pháp' },
    { id: 'queries', label: `Tra cứu ${e05?.corpus?.total_queries ?? 70} câu hỏi` },
  ];

  return (
    <div className="flex flex-col">
      {/* Header Bar */}
      <div className="px-6 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-950">Truy xuất Chính sách (RAG)</h1>
          <p className="text-xs text-slate-500 mt-0.5 tabular-nums">
            {overview?.rag_total_queries ?? 70} câu hỏi • Phủ {e05?.corpus?.active_policies_covered ?? 0}/
            {e05?.corpus?.active_policies ?? 0} chính sách active
          </p>
        </div>

        <button
          type="button"
          onClick={onRunLive}
          disabled={running}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 transition-colors cursor-pointer shadow-xs"
        >
          {running ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
          {running ? 'Đang chạy...' : 'Chạy lại (CPU)'}
        </button>
      </div>

      <div className="p-6 space-y-5">
        {/* 4 Fixed KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <KpiCard
            label="Recall@3 (BM25)"
            value={`${prod.recall_at_3_pct ?? 0}%`}
            sub={`Hit@3: ${prod.hit_rate_at_3_pct ?? 0}%`}
            tone="good"
          />
          <KpiCard
            label="Thứ hạng MRR@3"
            value={`${prod.mrr_at_3 ?? 0}`}
            sub={`${prod.answerable_queries ?? 0} câu có đáp án`}
            tone="good"
          />
          <KpiCard
            label="Lọt Policy Hết hạn"
            value={`${prod.expired_superseded_leak_rate_pct ?? 0}%`}
            sub={`Ranh giới 00:00 +07:00: ${bmRag?.corpus?.temporal_midnight_boundary_pass ? 'PASS' : 'FAIL'}`}
            tone={Number(prod.expired_superseded_leak_rate_pct ?? 0) === 0 ? 'good' : 'bad'}
          />
          <KpiCard
            label="Tốc độ BM25 (CPU)"
            value={`P95 ${prod.latency_p95_ms ?? 0} ms`}
            sub={`P50 ${prod.latency_p50_ms ?? 0} ms • Build ${prod.build_ms ?? 0} ms`}
            tone={Number(prod.latency_p95_ms ?? 0) < 15 ? 'good' : 'warn'}
          />
        </div>

        {/* Horizontal Tab Bar */}
        <div className="border-b border-slate-200">
          <div className="flex flex-wrap gap-1.5 -mb-px">
            {tabs.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-3.5 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer ${
                    active
                      ? 'border-blue-600 text-blue-700'
                      : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Tab 1: Slices */}
        {activeTab === 'slices' && (
          <div className="space-y-5">
            <QaVisualRenderer visual={sliceBarVisual} mode="live" onSwitchToPreview={() => {}} />

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              {Object.entries(RAG_SLICE_LABELS).map(([k, lbl]) => {
                const s = slices[k] || {};
                return (
                  <div key={k} className="rounded-xl border border-slate-200 bg-white p-4 space-y-1.5">
                    <div className="text-xs font-semibold text-slate-700">{lbl}</div>
                    <div className="text-xl font-bold text-slate-950 tabular-nums">
                      {s.recall_at_3_pct !== undefined ? `${s.recall_at_3_pct}%` : '—'}
                    </div>
                    <div className="text-[11px] text-slate-500 tabular-nums">
                      {s.total ?? 0} câu • MRR: {s.mrr_at_3 ?? '—'} • Lọt cũ: {s.expired_leak_rate_pct ?? 0}%
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Tab 2: 5-Method Ablation */}
        {activeTab === 'ablation' && (
          <div className="space-y-5">
            <QaVisualRenderer visual={ablationVisual} mode="live" onSwitchToPreview={() => {}} />

            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full text-left border-collapse text-xs min-w-[740px]">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                    <th className="p-3">Phương pháp</th>
                    <th className="p-3">Nguồn đo</th>
                    <th className="p-3 text-right">Hit@3</th>
                    <th className="p-3 text-right">Recall@3</th>
                    <th className="p-3 text-right">MRR@3</th>
                    <th className="p-3 text-right">Build (ms)</th>
                    <th className="p-3 text-right">P50 (ms)</th>
                    <th className="p-3 text-right">P95 (ms)</th>
                    <th className="p-3">SLA &lt; 15ms</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {methods.map((m: any) => {
                    const isProd = m.method === 'bm25_prod_tags';
                    return (
                      <tr key={m.method} className={isProd ? 'bg-blue-50/40 font-semibold' : 'hover:bg-slate-50'}>
                        <td className="p-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-slate-900 font-semibold">{m.display_name}</span>
                            {isProd && (
                              <span className="px-1.5 py-0.5 rounded bg-blue-100 text-blue-700 text-[10px] font-bold">
                                Đang dùng
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-500 font-mono">{m.model}</div>
                        </td>
                        <td className="p-3">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                              m.source === 'live_cpu_70q'
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : 'bg-slate-100 text-slate-600 border-slate-200'
                            }`}
                          >
                            {m.source === 'live_cpu_70q' ? 'Live CPU (70q)' : 'Bench (55q)'}
                          </span>
                        </td>
                        <td className="p-3 text-right tabular-nums">{m.hit_rate_at_3_pct}%</td>
                        <td className="p-3 text-right tabular-nums font-bold text-slate-900">{m.recall_at_3_pct}%</td>
                        <td className="p-3 text-right tabular-nums">{m.mrr_at_3}</td>
                        <td className="p-3 text-right tabular-nums text-slate-600">{m.build_ms}</td>
                        <td className="p-3 text-right tabular-nums">{m.p50_ms}</td>
                        <td className="p-3 text-right tabular-nums font-bold">{m.p95_ms}</td>
                        <td className="p-3">
                          <EvalStatusBadge status={m.p95_under_15ms ? 'PASS' : 'FAIL'} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Tab 3: Unified 70-Query Explorer */}
        {activeTab === 'queries' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
                {[
                  { key: 'all', label: `Tất cả (${(e05?.query_results || []).length})` },
                  { key: 'trap', label: 'Bẫy hết hạn / OOS' },
                  { key: 'indirect', label: 'Không dấu / EN' },
                  { key: 'miss', label: 'Chưa khớp' },
                ].map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    onClick={() => setQueryFilter(opt.key as any)}
                    className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                      queryFilter === opt.key ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  placeholder="Tìm mã, từ khóa, POL-..."
                  className="pl-8 pr-3 py-1.5 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            <div className="max-h-[460px] overflow-auto rounded-xl border border-slate-200">
              <table className="w-full text-left border-collapse text-xs">
                <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-2.5">Mã</th>
                    <th className="p-2.5">Câu hỏi</th>
                    <th className="p-2.5">Policy đúng</th>
                    <th className="p-2.5">Top-3 trả về</th>
                    <th className="p-2.5">Bẫy cũ</th>
                    <th className="p-2.5">KQ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {filteredQueries.map((q: any) => (
                    <tr key={q.query_id} className="hover:bg-slate-50">
                      <td className="p-2.5 font-mono font-semibold text-blue-700 whitespace-nowrap">{q.query_id}</td>
                      <td className="p-2.5 text-slate-800">{q.query}</td>
                      <td className="p-2.5 font-mono text-[11px] text-emerald-700">
                        {(q.relevant_doc_ids || []).length ? q.relevant_doc_ids.join(', ') : '(Từ chối / OOS)'}
                      </td>
                      <td className="p-2.5 font-mono text-[11px] text-blue-800">
                        {(q.retrieved_doc_ids || []).join(', ') || '[]'}
                      </td>
                      <td className="p-2.5 font-mono text-[11px] text-rose-700">
                        {(q.trapped_doc_ids || []).join(', ') || '—'}
                      </td>
                      <td className="p-2.5">
                        <EvalStatusBadge status={q.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
