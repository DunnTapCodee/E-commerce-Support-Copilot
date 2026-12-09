import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
import { EvalLoadingState, fmt2, fmtMs, formatShortTimestamp, KpiCard } from './evalUiHelpers';

const BLUE = '#0072B2';
const TEAL = '#0F766E';
const ORANGE = '#D55E00';
const SLATE = '#475569';

type E2eTabId = 'funnel_paths' | 'by_intent' | 'scenarios';

interface E2eEvaluationPanelProps {
  data?: any;
  loading?: boolean;
  running?: boolean;
  error?: string | null;
  onRunLive?: () => void;
  onRetry?: () => void;
}

function cleanFunnelStageTitle(rawStage: string): string {
  return String(rawStage || '')
    .replace(/^\d+\.\s*/, '')
    .replace(/^Lớp\s+\d+\.\d+:\s*/i, '')
    .replace(/\s*\(Cuối\)/i, '')
    .trim();
}

function getPathShortTitle(path: string): string {
  if (path === 'PROCEED_TO_LLM') return 'Sinh nháp LLM';
  if (path === 'DIRECT_REFUND_FORM') return 'Khóa Tài chính';
  if (path === 'ESCALATE_HUMAN') return 'Chuyển Nhân viên';
  return path;
}

export const E2eEvaluationPanel: React.FC<E2eEvaluationPanelProps> = ({
  data: liftedData,
  loading: liftedLoading,
  running: liftedRunning,
  error: liftedError,
  onRunLive: liftedOnRunLive,
  onRetry: liftedOnRetry,
}) => {
  const isControlled = liftedData !== undefined || liftedOnRunLive !== undefined;

  const [internalData, setInternalData] = useState<any>(null);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [internalRunning, setInternalRunning] = useState(false);
  const [internalError, setInternalError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<E2eTabId>('funnel_paths');
  const [filterMode, setFilterMode] = useState<
    'all' | 'fail' | 'PROCEED_TO_LLM' | 'DIRECT_REFUND_FORM' | 'ESCALATE_HUMAN'
  >('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [copiedTable, setCopiedTable] = useState(false);

  const loadData = useCallback(async () => {
    setInternalLoading(true);
    setInternalError(null);
    try {
      const payload = await apiClient.getE2eEvaluation();
      setInternalData(payload);
    } catch (err) {
      setInternalError(err instanceof Error ? err.message : 'Chưa tải được dữ liệu E2E benchmark');
    } finally {
      setInternalLoading(false);
    }
  }, []);

  const runInternalLive = async () => {
    setInternalRunning(true);
    setInternalError(null);
    try {
      const payload = await apiClient.runE2eEvaluation();
      setInternalData(payload);
    } catch (err) {
      setInternalError(err instanceof Error ? err.message : 'Lỗi khi chạy lại 100 kịch bản E2E');
    } finally {
      setInternalRunning(false);
    }
  };

  useEffect(() => {
    if (!isControlled) {
      loadData();
    }
  }, [isControlled, loadData]);

  const data = isControlled ? liftedData : internalData;
  const loading = isControlled ? Boolean(liftedLoading) : internalLoading;
  const running = isControlled ? Boolean(liftedRunning) : internalRunning;
  const error = isControlled ? (liftedError ?? null) : internalError;
  const handleRunLive = liftedOnRunLive || runInternalLive;
  const handleRetry = liftedOnRetry || loadData;

  const filteredScenarios = useMemo(() => {
    const rows = data?.scenarios || [];
    return rows.filter((r: any) => {
      if (filterMode === 'fail' && r.strict_usable_pass) return false;
      if (
        (filterMode === 'PROCEED_TO_LLM' ||
          filterMode === 'DIRECT_REFUND_FORM' ||
          filterMode === 'ESCALATE_HUMAN') &&
        r.expected_action !== filterMode
      ) {
        return false;
      }
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        return (
          String(r.scenario_id || '').toLowerCase().includes(q) ||
          String(r.query || '').toLowerCase().includes(q) ||
          String(r.order_id || '').toLowerCase().includes(q) ||
          String(r.expected_intent || '').toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [data, filterMode, searchQuery]);

  if (loading && !data) {
    return <EvalLoadingState label="Đang tải kết quả End-to-End (100 kịch bản)..." />;
  }

  if (error && !data) {
    return (
      <div className="p-6 m-6 rounded-xl border border-amber-200 bg-amber-50/70 text-amber-900 space-y-3">
        <div className="flex items-center gap-2 font-bold text-sm">
          <ShieldAlert className="w-4 h-4" />
          Chưa có kết quả End-to-End
        </div>
        <p className="text-xs leading-relaxed">{error}</p>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleRunLive}
            disabled={running}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 cursor-pointer"
          >
            {running ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            {running ? 'Đang chạy 100 kịch bản...' : 'Chạy Live 100 Kịch bản'}
          </button>
          <button
            type="button"
            onClick={handleRetry}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-amber-300 bg-white text-amber-900 hover:bg-amber-50 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Thử tải lại
          </button>
        </div>
      </div>
    );
  }

  const totalScenarios = data?.total_scenarios ?? 100;
  const m = data?.metrics || {};
  const funnel: any[] = data?.funnel || [];
  const byPath: any[] = data?.by_path || [];
  const byIntent: any[] = data?.by_intent || [];
  const maxP95 = Math.max(1000, ...byPath.map((p) => Number(p.latency_p95_ms || 0)));
  const updatedAt = formatShortTimestamp(data?.timestamp);

  const handleCopyMarkdown = async () => {
    const header =
      '| Nhóm Ý định | Luồng xử lý | Số ca | Intent (%) | Policy (%) | Hard Gates (%) | Đạt chuẩn (%) | P50 (ms) | P95 (ms) |';
    const sep = '|---|---|---:|---:|---:|---:|---:|---:|---:|';
    const body = byIntent.map(
      (r) =>
        `| ${r.intent} | ${r.expected_action} | ${r.total} | ${fmt2(r.intent_match_pct)} | ${fmt2(r.policy_pass_pct)} | ${fmt2(r.hard_oracle_pct)} | ${fmt2(r.strict_pass_pct)} | ${fmtMs(r.latency_p50_ms)} | ${fmtMs(r.latency_p95_ms)} |`
    );
    const footer = `| **Toàn Hệ thống** | **All** | **${totalScenarios}** | **${fmt2(m.intent_accuracy_pct)}** | **${fmt2(m.policy_check_pass_pct)}** | **${fmt2(m.hard_oracle_pass_pct)}** | **${fmt2(m.strict_usable_pass_pct)}** | **${fmtMs(m.latency_p50_ms)}** | **${fmtMs(m.latency_p95_ms)}** |`;
    try {
      await navigator.clipboard.writeText([header, sep, ...body, footer].join('\n'));
      setCopiedTable(true);
      setTimeout(() => setCopiedTable(false), 1800);
    } catch {
      // Ignore clipboard failures
    }
  };

  const tabs: Array<{ id: E2eTabId; label: string }> = [
    { id: 'funnel_paths', label: 'Phễu kiểm định & 3 luồng xử lý' },
    { id: 'by_intent', label: `Theo ${byIntent.length || 14} nhóm ý định` },
    { id: 'scenarios', label: `Tra cứu ${totalScenarios} kịch bản` },
  ];

  return (
    <div className="flex flex-col">
      {/* Header Bar */}
      <div className="px-6 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-950">Toàn Hệ thống (End-to-End)</h1>
          <p className="text-xs text-slate-500 mt-0.5 tabular-nums">
            {totalScenarios} kịch bản qua 7 services{updatedAt ? ` • Cập nhật: ${updatedAt}` : ''}
          </p>
        </div>

        <button
          type="button"
          onClick={handleRunLive}
          disabled={running}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 transition-colors cursor-pointer shadow-xs"
        >
          {running ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
          {running ? 'Đang chạy lại...' : `Chạy lại ${totalScenarios} kịch bản`}
        </button>
      </div>

      <div className="p-6 space-y-5">
        {/* 4 Fixed KPI Summary Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <KpiCard
            label="Bản nháp Dùng được"
            value={`${fmt2(m.strict_usable_pass_pct)}%`}
            sub={`${m.strict_usable_pass_count ?? 0}/${totalScenarios} ca • 95% CI [${fmt2(m.strict_wilson_ci_95?.[0])}%, ${fmt2(m.strict_wilson_ci_95?.[1])}%]`}
            tone="good"
          />
          <KpiCard
            label="Đúng Toàn chuỗi"
            value={`${fmt2(m.joint_pipeline_pass_pct)}%`}
            sub={`Intent ${fmt2(m.intent_accuracy_pct)}% • Policy ${fmt2(m.policy_check_pass_pct)}% • Guard ${fmt2(m.guardrail_accuracy_pct)}%`}
            tone="neutral"
          />
          <KpiCard
            label="Hard Gates / Bám nguồn"
            value={`${fmt2(m.hard_oracle_pass_pct)}% / ${fmt2(m.faithfulness_pass_pct)}%`}
            sub="Khớp Order DB & khóa tài chính"
            tone="good"
          />
          <KpiCard
            label="Độ trễ Đầu-Cuối"
            value={`P50 ${fmtMs(m.latency_p50_ms)} ms`}
            sub={`P95 = ${fmtMs(m.latency_p95_ms)} ms • Avail ${fmt2(data?.availability_pct)}%`}
            tone="warn"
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

        {/* Tab 1: Funnel & 3 Execution Paths */}
        {activeTab === 'funnel_paths' && (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {/* Panel 1: 3-Layer Funnel */}
            <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <h3 className="text-sm font-bold text-slate-900">Phễu Kiểm định Đầu-Cuối</h3>
                <span className="text-[11px] font-medium text-slate-500">Wilson 95% CI</span>
              </div>

              <div className="space-y-3.5">
                {funnel.map((st, idx) => {
                  const lo = fmt2(st.ci_95?.[0] ?? st.pct);
                  const hi = fmt2(st.ci_95?.[1] ?? st.pct);
                  const barColor = idx === 0 ? SLATE : idx === funnel.length - 1 ? TEAL : BLUE;
                  return (
                    <div key={st.stage} className="space-y-1.5">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="font-semibold text-slate-900">{cleanFunnelStageTitle(st.stage)}</span>
                        <div className="flex items-center gap-2 shrink-0 tabular-nums">
                          {idx > 0 && st.drop_count > 0 && (
                            <span className="text-[11px] font-semibold text-rose-700">-{st.drop_count} ca</span>
                          )}
                          <span className="font-bold text-slate-900">
                            {fmt2(st.pct)}% ({st.count}/{totalScenarios})
                          </span>
                        </div>
                      </div>
                      <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: `${Math.max(4, Math.min(100, Number(st.pct || 0)))}%`,
                            backgroundColor: barColor,
                          }}
                        />
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-slate-500">
                        <span className="truncate">{st.subtitle}</span>
                        {idx > 0 && <span className="font-mono shrink-0 ml-2">CI [{lo}%, {hi}%]</span>}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Panel 2: 3 Execution Paths */}
            <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <h3 className="text-sm font-bold text-slate-900">So sánh 3 Luồng Xử lý</h3>
                <span className="text-[11px] font-medium text-slate-500">Tỷ lệ đạt & P50/P95</span>
              </div>

              <div className="space-y-4">
                {byPath.map((p) => {
                  const passPct = Math.max(0, Math.min(100, Number(p.strict_pass_pct || 0)));
                  const p95Pct = Math.max(4, Math.min(100, (Number(p.latency_p95_ms || 0) / maxP95) * 100));
                  const p50Pct = Math.max(2, Math.min(100, (Number(p.latency_p50_ms || 0) / maxP95) * 100));
                  return (
                    <div key={p.path} className="rounded-lg border border-slate-200/80 bg-slate-50/40 p-3.5 space-y-2.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-slate-900">{getPathShortTitle(p.path)}</span>
                        <span className="text-slate-500 tabular-nums">{p.total} ca</span>
                      </div>

                      {/* Pass rate bar */}
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-600">Đạt chuẩn</span>
                          <span className="font-bold text-slate-900 tabular-nums">
                            {fmt2(p.strict_pass_pct)}% ({p.strict_pass_count}/{p.total})
                          </span>
                        </div>
                        <div className="h-2 w-full rounded-full bg-slate-200 overflow-hidden">
                          <div
                            className="h-full rounded-full"
                            style={{ width: `${Math.max(4, passPct)}%`, backgroundColor: BLUE }}
                          />
                        </div>
                      </div>

                      {/* Latency P50/P95 bar */}
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-600">Độ trễ P50 / P95</span>
                          <span className="font-semibold text-slate-800 tabular-nums">
                            {fmtMs(p.latency_p50_ms)} / {fmtMs(p.latency_p95_ms)} ms
                          </span>
                        </div>
                        <div className="relative h-2 w-full rounded-full bg-slate-200 overflow-hidden">
                          <div
                            className="absolute inset-y-0 left-0 rounded-full"
                            style={{ width: `${p95Pct}%`, backgroundColor: ORANGE, opacity: 0.32 }}
                          />
                          <div
                            className="absolute inset-y-0 left-0 rounded-full"
                            style={{ width: `${p50Pct}%`, backgroundColor: ORANGE, opacity: 0.92 }}
                          />
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: Summary by Intent */}
        {activeTab === 'by_intent' && (
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-bold text-slate-900">
                Kết quả theo {byIntent.length || 14} nhóm ý định
              </h3>
              <button
                type="button"
                onClick={handleCopyMarkdown}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 cursor-pointer"
              >
                {copiedTable ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedTable ? 'Đã copy' : 'Copy Markdown'}
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs min-w-[740px]">
                <thead>
                  <tr className="border-t-2 border-b border-slate-800 bg-slate-50/70 text-slate-800 font-bold">
                    <th className="py-2.5 px-3">Ý định</th>
                    <th className="py-2.5 px-2.5">Luồng xử lý</th>
                    <th className="py-2.5 px-2.5 text-right">n</th>
                    <th className="py-2.5 px-2.5 text-right">Intent (%)</th>
                    <th className="py-2.5 px-2.5 text-right">Policy (%)</th>
                    <th className="py-2.5 px-2.5 text-right">Hard Gates (%)</th>
                    <th className="py-2.5 px-2.5 text-right">Đạt chuẩn (%)</th>
                    <th className="py-2.5 px-2.5 text-right">P50 (ms)</th>
                    <th className="py-2.5 px-3 text-right">P95 (ms)</th>
                  </tr>
                </thead>
                <tbody>
                  {byIntent.map((r, idx) => (
                    <tr key={r.intent} className={idx % 2 === 1 ? 'bg-slate-50/50' : 'bg-white'}>
                      <td className="py-2 px-3 font-mono text-[11.5px] font-semibold text-slate-900">{r.intent}</td>
                      <td className="py-2 px-2.5 font-mono text-[11px] text-slate-600">{r.expected_action}</td>
                      <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">{r.total}</td>
                      <td className="py-2 px-2.5 text-right tabular-nums">{fmt2(r.intent_match_pct)}</td>
                      <td className="py-2 px-2.5 text-right tabular-nums">{fmt2(r.policy_pass_pct)}</td>
                      <td className="py-2 px-2.5 text-right tabular-nums">{fmt2(r.hard_oracle_pct)}</td>
                      <td
                        className="py-2 px-2.5 text-right tabular-nums font-bold"
                        style={{ color: r.strict_pass_pct >= 90 ? TEAL : r.strict_pass_pct >= 75 ? BLUE : '#b91c1c' }}
                      >
                        {fmt2(r.strict_pass_pct)}
                      </td>
                      <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">{fmtMs(r.latency_p50_ms)}</td>
                      <td className="py-2 px-3 text-right tabular-nums text-slate-600">{fmtMs(r.latency_p95_ms)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t border-slate-400 border-b-2 border-slate-800 bg-slate-100/80 font-bold text-slate-900">
                    <td className="py-2.5 px-3" colSpan={2}>
                      Toàn Hệ thống ({totalScenarios} kịch bản)
                    </td>
                    <td className="py-2.5 px-2.5 text-right tabular-nums">{totalScenarios}</td>
                    <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(m.intent_accuracy_pct)}</td>
                    <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(m.policy_check_pass_pct)}</td>
                    <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(m.hard_oracle_pass_pct)}</td>
                    <td className="py-2.5 px-2.5 text-right tabular-nums" style={{ color: TEAL }}>
                      {fmt2(m.strict_usable_pass_pct)}
                    </td>
                    <td className="py-2.5 px-2.5 text-right tabular-nums">{fmtMs(m.latency_p50_ms)}</td>
                    <td className="py-2.5 px-3 text-right tabular-nums">{fmtMs(m.latency_p95_ms)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        )}

        {/* Tab 3: Interactive Scenario Explorer */}
        {activeTab === 'scenarios' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
                {[
                  { key: 'all', label: `Tất cả (${(data?.scenarios || []).length})` },
                  { key: 'fail', label: 'Chỉ ca lỗi' },
                  { key: 'PROCEED_TO_LLM', label: 'Luồng LLM' },
                  { key: 'DIRECT_REFUND_FORM', label: 'Khóa Tài chính' },
                  { key: 'ESCALATE_HUMAN', label: 'Chuyển NV' },
                ].map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    onClick={() => setFilterMode(opt.key as any)}
                    className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                      filterMode === opt.key ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Tìm mã, ORD-, intent..."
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
                    <th className="p-2.5">Intent</th>
                    <th className="p-2.5">Luồng xử lý</th>
                    <th className="p-2.5 text-right">Độ trễ</th>
                    <th className="p-2.5 text-center">KQ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {filteredScenarios.map((sc: any) => {
                    const isOpen = expandedId === sc.scenario_id;
                    return (
                      <React.Fragment key={sc.scenario_id}>
                        <tr
                          onClick={() => setExpandedId(isOpen ? null : sc.scenario_id)}
                          className="hover:bg-slate-50 cursor-pointer"
                        >
                          <td className="p-2.5 font-mono font-semibold text-blue-700 whitespace-nowrap">
                            {sc.scenario_id}
                          </td>
                          <td className="p-2.5 text-slate-800 max-w-md truncate">{sc.query}</td>
                          <td className="p-2.5 font-mono text-[11px]">
                            <span className={sc.intent_match ? 'text-emerald-700' : 'text-rose-700 font-bold'}>
                              {sc.predicted_intent || 'N/A'}
                            </span>
                            {!sc.intent_match && <span className="text-slate-400"> ({sc.expected_intent})</span>}
                          </td>
                          <td className="p-2.5 font-mono text-[11px] text-slate-600">{sc.actual_action || 'N/A'}</td>
                          <td className="p-2.5 text-right tabular-nums text-slate-600">{fmtMs(sc.latency_ms)} ms</td>
                          <td className="p-2.5 text-center">
                            {sc.strict_usable_pass ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                                <CheckCircle2 className="w-3 h-3" /> PASS
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
                                <XCircle className="w-3 h-3" /> FAIL
                              </span>
                            )}
                          </td>
                        </tr>
                        {isOpen && (
                          <tr className="bg-slate-50/80">
                            <td colSpan={6} className="p-3.5 text-xs space-y-2 border-t border-slate-200">
                              <div className="flex flex-wrap gap-3 text-[11px] text-slate-600">
                                <span>
                                  <strong>Order:</strong> {sc.order_id} ({sc.returned_order_id || 'none'})
                                </span>
                                <span>
                                  <strong>Policy:</strong> {(sc.retrieved_doc_ids || []).join(', ') || '—'}
                                </span>
                                <span>
                                  <strong>Rubric:</strong> {sc.rubric_score}/100
                                </span>
                                <span>
                                  <strong>Mode:</strong> {sc.generation_mode}
                                </span>
                              </div>
                              <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-slate-800 whitespace-pre-wrap">
                                <strong className="text-slate-600">Bản nháp Copilot:</strong> {sc.draft_text || '(Trống)'}
                              </div>
                              {(sc.violations || []).length > 0 && (
                                <div className="text-rose-700 font-medium">
                                  Lý do rớt: {(sc.violations || []).join(' • ')}
                                </div>
                              )}
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
