import React from 'react';
import { ArrowRight, Award, Database, Play, RefreshCw, Sparkles } from 'lucide-react';
import {
  EvalErrorState,
  EvalLoadingState,
  EvalStatusBadge,
  fmt2,
  fmtMs,
  formatShortTimestamp,
} from './evalUiHelpers';

interface EvaluationOverviewPanelProps {
  nluDataset: 'human_100' | 'synthetic_790';
  onChangeNluDataset: (ds: 'human_100' | 'synthetic_790') => void;
  tier1Data: any;
  tier1Loading: boolean;
  tier1Running: boolean;
  tier1Error: string | null;
  onRunTier1: () => void;
  onReloadTier1: () => void;
  e2eData: any;
  e2eLoading: boolean;
  e2eError: string | null;
  onSelectSection: (id: 'eval:nlu' | 'eval:rag' | 'eval:e2e') => void;
}

function mapGateGroupLabel(itemCode: unknown): { label: string; cls: string } {
  const code = String(itemCode || '').toUpperCase();
  if (code === 'E-05' || code === 'E-06') {
    return { label: 'RAG', cls: 'bg-teal-50 text-teal-800 border-teal-200' };
  }
  if (code === 'E2E') {
    return { label: 'End-to-End', cls: 'bg-indigo-50 text-indigo-800 border-indigo-200' };
  }
  return { label: 'NLU', cls: 'bg-blue-50 text-blue-700 border-blue-200' };
}

function cleanGateText(text: unknown): string {
  return String(text || '')
    .replace(/\s*\(OD-\d+\)/gi, '')
    .replace(/\s*\(Mục tiêu phụ\)/gi, '')
    .trim();
}

export const EvaluationOverviewPanel: React.FC<EvaluationOverviewPanelProps> = ({
  nluDataset,
  onChangeNluDataset,
  tier1Data,
  tier1Loading,
  tier1Running,
  tier1Error,
  onRunTier1,
  onReloadTier1,
  e2eData,
  e2eLoading,
  e2eError,
  onSelectSection,
}) => {
  if (tier1Loading && !tier1Data) {
    return <EvalLoadingState label="Đang tải tổng quan đánh giá..." />;
  }

  if (tier1Error && !tier1Data) {
    return (
      <EvalErrorState
        title="Không tải được dữ liệu đánh giá"
        error={tier1Error}
        actionLabel="Thử lại"
        onAction={onReloadTier1}
        busy={tier1Loading}
      />
    );
  }

  const overview = tier1Data?.overview;
  const e01 = tier1Data?.e01;
  const e05 = tier1Data?.e05;
  const gates: any[] = overview?.gates || [];
  const updatedAt =
    formatShortTimestamp(tier1Data?.nlu_summary_timestamp) ||
    formatShortTimestamp(tier1Data?.rag_summary_timestamp);
  const e2eMetrics = e2eData?.metrics;

  return (
    <div className="flex flex-col">
      {/* Header Bar */}
      <div className="px-6 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-950">Tổng quan Đánh giá</h1>
          {updatedAt && <p className="text-xs text-slate-500 mt-0.5">Cập nhật: {updatedAt}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
            <button
              type="button"
              onClick={() => onChangeNluDataset('human_100')}
              disabled={tier1Loading || tier1Running}
              className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                nluDataset === 'human_100' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              100 mẫu
            </button>
            <button
              type="button"
              onClick={() => onChangeNluDataset('synthetic_790')}
              disabled={tier1Loading || tier1Running}
              className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                nluDataset === 'synthetic_790' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              790 mẫu
            </button>
          </div>

          <button
            type="button"
            onClick={onRunTier1}
            disabled={tier1Running}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 transition-colors cursor-pointer shadow-xs"
          >
            {tier1Running ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            {tier1Running ? 'Đang chạy NLU/RAG...' : 'Chạy lại NLU/RAG (CPU)'}
          </button>
        </div>
      </div>

      <div className="p-6 space-y-6">
        {/* 3 Pillar Summary Cards */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Card 1: NLU */}
          <button
            type="button"
            onClick={() => onSelectSection('eval:nlu')}
            className="group rounded-xl border border-slate-200 bg-white hover:border-blue-300 hover:bg-blue-50/20 p-5 text-left transition-all cursor-pointer space-y-3"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="w-8 h-8 rounded-lg bg-blue-50 text-blue-700 flex items-center justify-center">
                  <Sparkles className="w-4 h-4" />
                </span>
                <div>
                  <div className="text-sm font-bold text-slate-900">Phân loại Ý định (NLU)</div>
                  <div className="text-[11px] font-mono text-slate-400">intent_service</div>
                </div>
              </div>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 group-hover:translate-x-0.5 transition-transform">
                Xem chi tiết <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </div>

            <div>
              <div className="text-xs text-slate-500">LLM Macro-F1</div>
              <div className="text-2xl font-bold text-slate-950 tabular-nums">
                {e01?.llm?.macro_f1 !== undefined ? `${e01.llm.macro_f1}%` : '—'}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 pt-2 border-t border-slate-100 tabular-nums">
              <span>ML Dự phòng: <strong>{e01?.ml?.macro_f1 ?? '—'}%</strong></span>
              <span>Rủi ro cao: <strong>{e01?.llm?.high_risk_core_recall ?? '—'}%</strong></span>
              <span>{overview?.nlu_total_samples ?? 0} mẫu</span>
            </div>
          </button>

          {/* Card 2: RAG */}
          <button
            type="button"
            onClick={() => onSelectSection('eval:rag')}
            className="group rounded-xl border border-slate-200 bg-white hover:border-teal-300 hover:bg-teal-50/20 p-5 text-left transition-all cursor-pointer space-y-3"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="w-8 h-8 rounded-lg bg-teal-50 text-teal-700 flex items-center justify-center">
                  <Database className="w-4 h-4" />
                </span>
                <div>
                  <div className="text-sm font-bold text-slate-900">Truy xuất Chính sách (RAG)</div>
                  <div className="text-[11px] font-mono text-slate-400">rag_service</div>
                </div>
              </div>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 group-hover:translate-x-0.5 transition-transform">
                Xem chi tiết <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </div>

            <div>
              <div className="text-xs text-slate-500">Recall@3 (BM25)</div>
              <div className="text-2xl font-bold text-slate-950 tabular-nums">
                {e05?.production_bm25?.recall_at_3_pct !== undefined
                  ? `${e05.production_bm25.recall_at_3_pct}%`
                  : '—'}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 pt-2 border-t border-slate-100 tabular-nums">
              <span>MRR@3: <strong>{e05?.production_bm25?.mrr_at_3 ?? '—'}</strong></span>
              <span>Lọt hết hạn: <strong>{e05?.production_bm25?.expired_superseded_leak_rate_pct ?? '—'}%</strong></span>
              <span>P95: <strong>{e05?.production_bm25?.latency_p95_ms ?? '—'} ms</strong></span>
            </div>
          </button>

          {/* Card 3: E2E */}
          <button
            type="button"
            onClick={() => onSelectSection('eval:e2e')}
            className="group rounded-xl border border-slate-200 bg-white hover:border-indigo-300 hover:bg-indigo-50/20 p-5 text-left transition-all cursor-pointer space-y-3"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-700 flex items-center justify-center">
                  <Award className="w-4 h-4" />
                </span>
                <div>
                  <div className="text-sm font-bold text-slate-900">Toàn Hệ thống (End-to-End)</div>
                  <div className="text-[11px] font-mono text-slate-400">7 services</div>
                </div>
              </div>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 group-hover:translate-x-0.5 transition-transform">
                Xem chi tiết <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </div>

            {e2eData && e2eMetrics ? (
              <>
                <div>
                  <div className="text-xs text-slate-500">Bản nháp dùng được</div>
                  <div className="text-2xl font-bold text-slate-950 tabular-nums">
                    {fmt2(e2eMetrics.strict_usable_pass_pct)}%
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 pt-2 border-t border-slate-100 tabular-nums">
                  <span>Toàn chuỗi: <strong>{fmt2(e2eMetrics.joint_pipeline_pass_pct)}%</strong></span>
                  <span>Hard Gates: <strong>{fmt2(e2eMetrics.hard_oracle_pass_pct)}%</strong></span>
                  <span>P50: <strong>{fmtMs(e2eMetrics.latency_p50_ms)} ms</strong></span>
                </div>
              </>
            ) : (
              <div className="py-3 text-xs text-slate-500">
                {e2eLoading
                  ? 'Đang tải kết quả E2E...'
                  : e2eError
                    ? 'Chưa có kết quả lưu sẵn (bấm để chạy trực tiếp).'
                    : 'Chưa có kết quả lưu sẵn.'}
              </div>
            )}
          </button>
        </div>

        {/* Clean Quality Gate Table */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900">Ngưỡng Đạt & Cảnh báo</h2>
            <span className="text-xs text-slate-500 tabular-nums">
              {overview?.gates_passed ?? 0}/{overview?.gates_total ?? gates.length} PASS •{' '}
              {overview?.gates_warn ?? 0} WARN • {overview?.gates_failed ?? 0} FAIL
            </span>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full text-left border-collapse text-xs min-w-[660px]">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <th className="p-3 w-28">Mảng</th>
                  <th className="p-3">Tiêu chí</th>
                  <th className="p-3">Ngưỡng</th>
                  <th className="p-3">Thực đo</th>
                  <th className="p-3 w-24">KQ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 bg-white">
                {gates.map((g: any) => {
                  const tag = mapGateGroupLabel(g.item);
                  return (
                    <tr key={g.id} className="hover:bg-slate-50/70">
                      <td className="p-3">
                        <span className={`inline-block px-2 py-0.5 rounded-md border text-[11px] font-semibold ${tag.cls}`}>
                          {tag.label}
                        </span>
                      </td>
                      <td className="p-3 font-medium text-slate-900">{cleanGateText(g.criterion)}</td>
                      <td className="p-3 text-slate-600 tabular-nums">{g.target}</td>
                      <td className="p-3 font-semibold text-slate-900 tabular-nums">{g.actual}</td>
                      <td className="p-3">
                        <EvalStatusBadge status={g.status} />
                      </td>
                    </tr>
                  );
                })}
                {e2eData && e2eMetrics && (
                  <tr className="hover:bg-slate-50/70">
                    <td className="p-3">
                      <span className="inline-block px-2 py-0.5 rounded-md border text-[11px] font-semibold bg-indigo-50 text-indigo-800 border-indigo-200">
                        End-to-End
                      </span>
                    </td>
                    <td className="p-3 font-medium text-slate-900">
                      Bản nháp dùng được đầu-cuối ({e2eData.total_scenarios ?? 100} kịch bản)
                    </td>
                    <td className="p-3 text-slate-600 tabular-nums">Strict Pass & Hard Oracle</td>
                    <td className="p-3 font-semibold text-slate-900 tabular-nums">
                      Strict={fmt2(e2eMetrics.strict_usable_pass_pct)}% • Hard={fmt2(e2eMetrics.hard_oracle_pass_pct)}%
                    </td>
                    <td className="p-3">
                      <EvalStatusBadge
                        status={Number(e2eMetrics.strict_usable_pass_pct ?? 0) >= 70 ? 'PASS' : 'WARN'}
                      />
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
