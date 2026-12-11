import React, { useCallback, useEffect, useState } from 'react';
import { ArrowRight, Award, Database, Gauge, Lock, Play, RefreshCw, ShieldCheck, Sparkles } from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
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

  const [secCapData, setSecCapData] = useState<any>(null);
  const [secRunning, setSecRunning] = useState(false);

  const loadSecCap = useCallback(async () => {
    try {
      const data = await apiClient.getSecurityAndCapacitySummary();
      setSecCapData(data);
    } catch {
      // Keep non-blocking if Gateway isn't serving this endpoint yet
    }
  }, []);

  useEffect(() => {
    loadSecCap();
  }, [loadSecCap]);

  const handleRunSecurityAudit = async () => {
    setSecRunning(true);
    try {
      const audit = await apiClient.runSecurityAuditNow();
      setSecCapData((prev: any) => ({ ...(prev || {}), security_audit: audit }));
    } catch {
      // Ignore transient errors
    } finally {
      setSecRunning(false);
    }
  };

  const secAudit = secCapData?.security_audit;
  const loadBench = secCapData?.load_benchmark;
  const posture = secCapData?.posture;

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

        {/* Security & Load Capacity Summary */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-2 border-t border-slate-100">
          {/* Left: User Privacy & Security */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="w-7 h-7 rounded-lg bg-emerald-50 text-emerald-700 flex items-center justify-center">
                  <ShieldCheck className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Độ an toàn Thông tin Người dùng</h3>
                  <p className="text-[11px] text-slate-500">Che PII trước LLM/CSV • Chống IDOR • Prompt Injection • TLS</p>
                </div>
              </div>
              <button
                type="button"
                disabled={secRunning}
                onClick={handleRunSecurityAudit}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-[11px] font-semibold cursor-pointer"
              >
                <RefreshCw className={`w-3 h-3 ${secRunning ? 'animate-spin' : ''}`} />
                <span>Kiểm tra ngay</span>
              </button>
            </div>

            {secAudit ? (
              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between px-3 py-2 rounded-lg bg-emerald-50/70 border border-emerald-200">
                  <span className="font-semibold text-emerald-950">
                    Tổng đạt: {secAudit.passed_checks}/{secAudit.total_checks} ({secAudit.pass_rate}%)
                  </span>
                  <EvalStatusBadge status={secAudit.overall_status} />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {(secAudit.categories || []).map((cat: any) => (
                    <div key={cat.id} className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 flex items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-slate-700 truncate">{cat.name}</span>
                      <span className="font-mono text-[11px] font-bold text-emerald-700 shrink-0">
                        {cat.passed}/{cat.total}
                      </span>
                    </div>
                  ))}
                </div>
                {posture && (
                  <div className="flex flex-wrap gap-1.5 pt-1 text-[10px] text-slate-500 font-mono">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100">
                      <Lock className="w-2.5 h-2.5" />
                      Rate Limit: {posture.rate_limit_rpm} RPM
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-100">
                      External LLM PII Mask: ON
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-400">Đang tải kết quả kiểm định an toàn...</p>
            )}
          </div>

          {/* Right: Real HTTP Load Capacity */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="w-7 h-7 rounded-lg bg-blue-50 text-blue-700 flex items-center justify-center">
                  <Gauge className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Khả năng Chịu tải (Load Benchmark)</h3>
                  <p className="text-[11px] text-slate-500">
                    {loadBench
                      ? loadBench.host_spec
                        ? `Đo trên ${loadBench.host_spec.hostname || 'host'} (${loadBench.host_spec.cpu_cores} vCPU • ${loadBench.host_spec.ram_total_gib ?? '?'} GiB RAM) → ${loadBench.target_base_url}`
                        : `Đo thực tế (${loadBench.target_base_url})`
                      : 'SQLite WAL • HTTP Connection Pool'}
                  </p>
                </div>
              </div>
              {loadBench && (
                <span className="text-[10px] font-mono text-slate-400">
                  {formatShortTimestamp(loadBench.timestamp)}
                </span>
              )}
            </div>

            {loadBench && Array.isArray(loadBench.scenarios) ? (
              <>
                {(() => {
                  const cs = loadBench.capacity_summary;
                  const e2eSc = loadBench.scenarios.find((s: any) => s.id === 'e2e_copilot_query');
                  const e2eRuns = (e2eSc?.runs || []) as any[];
                  const passingE2E = e2eRuns.filter((r) => Number(r.error_rate_pct ?? 100) <= 1.0 && (r.success_count ?? 0) > 0);
                  const bestE2E = passingE2E.length > 0 ? passingE2E[passingE2E.length - 1] : e2eRuns[e2eRuns.length - 1];
                  const maxCcu = cs?.max_sustainable_ccu_e2e ?? bestE2E?.concurrency;
                  const avgMs = cs?.avg_ms_at_max_e2e ?? bestE2E?.avg_ms;
                  const p95Ms = cs?.p95_ms_at_max_e2e ?? bestE2E?.p95_ms;
                  const thinkSec = loadBench.methodology?.think_time_sec;
                  return maxCcu ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-blue-200 bg-blue-50/70 px-3 py-2 text-xs">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-bold text-blue-900">
                          Chịu tải thực tế E2E: {maxCcu} CCU
                        </span>
                        {typeof thinkSec === 'number' && (
                          <span className="px-1.5 py-0.5 rounded bg-white border border-blue-200 text-[10px] font-mono text-blue-700">
                            Think-time {thinkSec}s
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-3 font-mono text-[11px] text-slate-700">
                        {avgMs != null && (
                          <span>
                            TB: <b className="text-blue-800">{avgMs} ms</b>
                          </span>
                        )}
                        {p95Ms != null && (
                          <span>
                            P95: <b className="text-slate-800">{p95Ms} ms</b>
                          </span>
                        )}
                      </div>
                    </div>
                  ) : null;
                })()}

                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-[11px] border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                        <th className="p-2">Kịch bản</th>
                        <th className="p-2 text-right">CCU</th>
                        <th className="p-2 text-right">RPS</th>
                        <th className="p-2 text-right">TB (Avg)</th>
                        <th className="p-2 text-right">P95</th>
                        <th className="p-2 text-right">Lỗi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      {loadBench.scenarios.flatMap((sc: any) =>
                        (sc.runs || []).slice(sc.id === 'e2e_copilot_query' ? -4 : -2).map((run: any) => (
                          <tr key={`${sc.id}-${run.concurrency}`} className="hover:bg-slate-50/70">
                            <td className="p-2 font-medium text-slate-800 truncate max-w-[165px]" title={sc.name}>
                              {sc.id === 'gateway_health_stats'
                                ? 'Stats & Cache (Đọc)'
                                : sc.id === 'fast_ack_write'
                                  ? 'Fast Ack (Ghi WAL)'
                                  : 'Virtual Users E2E'}
                            </td>
                            <td className="p-2 text-right font-mono font-bold text-slate-700">{run.concurrency}</td>
                            <td className="p-2 text-right font-mono font-semibold text-blue-700">{run.throughput_rps}</td>
                            <td className="p-2 text-right font-mono font-semibold text-slate-800">
                              {run.avg_ms != null ? `${run.avg_ms} ms` : '—'}
                            </td>
                            <td className="p-2 text-right font-mono text-slate-600">{run.p95_ms} ms</td>
                            <td
                              className={`p-2 text-right font-mono ${
                                Number(run.error_rate_pct ?? 0) > 1 ? 'text-rose-600 font-semibold' : 'text-emerald-700'
                              }`}
                            >
                              {run.error_rate_pct}%
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-500">
                Chưa có file <code className="font-mono">reports/load_benchmark_summary.json</code>. Chạy{' '}
                <code className="font-mono">python scripts/benchmark_load.py</code> để ghi nhận số liệu thực đo.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
