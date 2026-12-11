import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowLeftRight, CheckCircle2, Filter, RefreshCw, Sparkles, XCircle } from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
import { EvalErrorState, EvalLoadingState, fmt2 } from './evalUiHelpers';
import { PerClassNluAnalysis } from './PerClassNluAnalysis';

interface PairwiseNluComparisonPanelProps {
  nluDataset: 'human_100' | 'synthetic_790';
}

type DisagreementFilter = 'all' | 'A' | 'B' | 'NONE';

interface KpiRowSpec {
  label: string;
  getValue: (m: any) => number;
  unit: string;
  higherIsBetter: boolean;
  decimals?: number;
}

const KPI_ROWS: KpiRowSpec[] = [
  { label: 'Độ chính xác tổng thể (Accuracy)', getValue: (m) => Number(m?.overall_accuracy ?? 0), unit: '%', higherIsBetter: true },
  { label: 'Macro-F₁ trên tập nhãn đang xét', getValue: (m) => Number(m?.macro_f1 ?? 0), unit: '%', higherIsBetter: true },
  { label: 'High-Risk Core Recall (Hủy / Hoàn / TT)', getValue: (m) => Number(m?.high_risk_core_recall ?? 0), unit: '%', higherIsBetter: true },
  { label: 'Nhận diện Ngoài phạm vi (Pure OOS)', getValue: (m) => Number(m?.oos_detection_pure ?? 0), unit: '%', higherIsBetter: true },
  { label: 'Độ ổn định Typo / Paraphrase (INV Flip ↓)', getValue: (m) => Number(m?.inv?.label_flip_rate ?? 0), unit: '%', higherIsBetter: false },
  { label: 'Độ hiểu đảo chiều ý định (DIR Strict ↑)', getValue: (m) => Number(m?.dir?.strict_directional_success_rate ?? 0), unit: '%', higherIsBetter: true },
  { label: 'Lỗi quá tự tin (Overconfidence ≥ 0.60 ↓)', getValue: (m) => Number(m?.overconfidence_error_pct ?? 0), unit: '%', higherIsBetter: false },
  { label: 'Độ lệch xác suất ECE (↓)', getValue: (m) => Number(m?.ece ?? 0), unit: '', higherIsBetter: false, decimals: 4 },
  { label: 'Độ trễ CPU P50', getValue: (m) => Number(m?.latency_p50_ms ?? 0), unit: ' ms', higherIsBetter: false },
  { label: 'Độ trễ CPU P95', getValue: (m) => Number(m?.latency_p95_ms ?? 0), unit: ' ms', higherIsBetter: false },
];

export const PairwiseNluComparisonPanel: React.FC<PairwiseNluComparisonPanelProps> = ({ nluDataset }) => {
  const [modelA, setModelA] = useState<string>('ml_onnx_xlmr_roberta');
  const [modelB, setModelB] = useState<string>('ml_tfidf_numpy');
  const [commonIntentsOnly, setCommonIntentsOnly] = useState<boolean>(true);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [disagreeFilter, setDisagreeFilter] = useState<DisagreementFilter>('all');

  const fetchComparison = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getPairwiseNluComparison({
        modelA,
        modelB,
        dataset: nluDataset,
        commonIntentsOnly,
      });
      setData(res);
      if (res?.model_a?.id && res.model_a.id !== modelA) setModelA(res.model_a.id);
      if (res?.model_b?.id && res.model_b.id !== modelB) setModelB(res.model_b.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không tải được dữ liệu so sánh đôi một');
    } finally {
      setLoading(false);
    }
  }, [modelA, modelB, nluDataset, commonIntentsOnly]);

  useEffect(() => {
    fetchComparison();
  }, [fetchComparison]);

  const filteredDisagreements = useMemo(() => {
    const rows = data?.disagreements || [];
    if (disagreeFilter === 'all') return rows;
    return rows.filter((r: any) => r.winner === disagreeFilter);
  }, [data, disagreeFilter]);

  if (loading && !data) {
    return <EvalLoadingState label="Đang tổng hợp so sánh đôi một..." />;
  }

  if (error && !data) {
    return (
      <EvalErrorState
        title="Không tải được so sánh đôi một"
        error={error}
        actionLabel="Thử lại"
        onAction={fetchComparison}
        busy={loading}
      />
    );
  }

  const availableModels: any[] = data?.available_models || [];
  const a = data?.model_a;
  const b = data?.model_b;
  const excludedIntents: string[] = data?.excluded_intents || [];
  const agree = data?.agreement_summary || {};

  const presets = [
    { label: 'ONNX mới vs TF-IDF cũ', a: 'ml_onnx_xlmr_roberta', b: 'ml_tfidf_numpy' },
    { label: 'LLM Primary vs ONNX mới', a: 'llm_primary', b: 'ml_onnx_xlmr_roberta' },
    { label: 'XLM-R+RoBERTa vs DistilRoBERTa', a: 'ml_onnx_xlmr_roberta', b: 'ml_onnx_xlmr_distilroberta' },
    { label: 'XLM-R+RoBERTa vs XLM-R đơn lẻ', a: 'ml_onnx_xlmr_roberta', b: 'ml_onnx_xlmr_only' },
  ].filter(
    (p) => availableModels.some((m) => m.id === p.a) && availableModels.some((m) => m.id === p.b)
  );

  return (
    <div className="space-y-5">
      {/* Control Card: Model Selectors + Presets + Fair Label Filter */}
      <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Chọn cặp mô hình để đối chiếu trực tiếp
            </h3>
            {loading && <RefreshCw className="w-3.5 h-3.5 text-blue-600 animate-spin" />}
          </div>

          <label className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-800 cursor-pointer select-none shadow-2xs">
            <input
              type="checkbox"
              checked={commonIntentsOnly}
              onChange={(e) => setCommonIntentsOnly(e.target.checked)}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
            />
            <Filter className="w-3.5 h-3.5 text-blue-600" />
            <span>Chỉ chấm các nhãn cả 2 model đều được train</span>
          </label>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] items-center gap-3">
          <div className="bg-white rounded-lg border border-blue-200 p-2.5">
            <label className="block text-[11px] font-bold uppercase tracking-wider text-[#0072B2] mb-1">
              Model A (Màu xanh)
            </label>
            <select
              value={a?.id || modelA}
              onChange={(e) => setModelA(e.target.value)}
              aria-label="Chọn Model A"
              className="w-full text-xs font-semibold text-slate-900 bg-transparent focus:outline-none cursor-pointer"
            >
              {availableModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label} ({m.trained_intents_count}/17 nhãn)
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={() => {
              const prevA = a?.id || modelA;
              const prevB = b?.id || modelB;
              setModelA(prevB);
              setModelB(prevA);
            }}
            title="Hoán đổi Model A ↔ Model B"
            className="mx-auto inline-flex items-center justify-center w-9 h-9 rounded-full border border-slate-200 bg-white hover:bg-blue-50 text-slate-700 hover:text-blue-700 transition-colors cursor-pointer shadow-2xs"
          >
            <ArrowLeftRight className="w-4 h-4" />
          </button>

          <div className="bg-white rounded-lg border border-amber-200 p-2.5">
            <label className="block text-[11px] font-bold uppercase tracking-wider text-[#D55E00] mb-1">
              Model B (Màu cam)
            </label>
            <select
              value={b?.id || modelB}
              onChange={(e) => setModelB(e.target.value)}
              aria-label="Chọn Model B"
              className="w-full text-xs font-semibold text-slate-900 bg-transparent focus:outline-none cursor-pointer"
            >
              {availableModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label} ({m.trained_intents_count}/17 nhãn)
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Presets + Filter Status Banner */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          {presets.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-semibold text-slate-500 mr-1">Cặp gợi ý:</span>
              {presets.map((p) => {
                const active = (a?.id || modelA) === p.a && (b?.id || modelB) === p.b;
                return (
                  <button
                    key={p.label}
                    type="button"
                    onClick={() => {
                      setModelA(p.a);
                      setModelB(p.b);
                    }}
                    className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors cursor-pointer ${
                      active
                        ? 'bg-blue-600 text-white border-blue-600'
                        : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          )}

          <div className="text-[11px] text-slate-700 bg-white border border-slate-200 rounded-lg px-2.5 py-1">
            Đang đối chiếu trên{' '}
            <strong>
              {data?.included_samples ?? 0}/{data?.total_samples_dataset ?? 0} mẫu
            </strong>{' '}
            ({data?.included_intents?.length ?? 0}/17 nhãn)
            {excludedIntents.length > 0 ? (
              <span className="text-amber-800 font-medium">
                {' '}
                — đã loại {data?.excluded_samples ?? 0} mẫu thuộc nhãn chưa train:{' '}
                <span className="font-mono">{excludedIntents.join(', ')}</span>
              </span>
            ) : (
              <span className="text-emerald-700 font-medium"> — đầy đủ 17 nhãn</span>
            )}
          </div>
        </div>
      </div>

      {/* Head-to-Head KPI Table */}
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-xs font-bold text-slate-900">
            Bảng đối chiếu chỉ số tổng hợp ({data?.included_samples ?? 0} mẫu)
          </h4>
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 font-semibold">
              Cả 2 đúng: {agree.both_correct ?? 0}
            </span>
            <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-800 font-semibold">
              Chỉ {a?.short_label} đúng: {agree.a_only_correct ?? 0}
            </span>
            <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 font-semibold">
              Chỉ {b?.short_label} đúng: {agree.b_only_correct ?? 0}
            </span>
            <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-800 font-semibold">
              Cả 2 sai: {agree.both_wrong ?? 0}
            </span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold">
                <th className="py-2.5 px-4">Chỉ số đánh giá</th>
                <th className="py-2.5 px-4 text-right text-[#0072B2]">{a?.short_label} (A)</th>
                <th className="py-2.5 px-4 text-right text-[#D55E00]">{b?.short_label} (B)</th>
                <th className="py-2.5 px-4 text-right">Chênh lệch (A − B)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {KPI_ROWS.map((row) => {
                const va = row.getValue(a);
                const vb = row.getValue(b);
                const diff = va - vb;
                const d = row.decimals ?? 2;
                const aWins = row.higherIsBetter ? diff > 0.0001 : diff < -0.0001;
                const bWins = row.higherIsBetter ? diff < -0.0001 : diff > 0.0001;
                const sign = diff > 0 ? '+' : '';
                return (
                  <tr key={row.label} className="hover:bg-slate-50/70">
                    <td className="py-2 px-4 font-medium text-slate-800">{row.label}</td>
                    <td className={`py-2 px-4 text-right tabular-nums ${aWins ? 'font-bold text-emerald-700' : 'text-slate-700'}`}>
                      {va.toFixed(d)}{row.unit}
                    </td>
                    <td className={`py-2 px-4 text-right tabular-nums ${bWins ? 'font-bold text-emerald-700' : 'text-slate-700'}`}>
                      {vb.toFixed(d)}{row.unit}
                    </td>
                    <td
                      className={`py-2 px-4 text-right tabular-nums font-bold ${
                        aWins ? 'text-emerald-700' : bWins ? 'text-rose-700' : 'text-slate-500'
                      }`}
                    >
                      {sign}{diff.toFixed(d)}{row.unit}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Per-Class F1 Chart (reused component with custom A/B labels) */}
      <PerClassNluAnalysis
        rows={data?.per_class || []}
        nluTotal={data?.included_samples ?? 0}
        llmModel={a?.short_label}
        mlModels={b?.short_label}
        labelA={a?.short_label || 'Model A'}
        labelB={b?.short_label || 'Model B'}
        llmMacroF1={a?.macro_f1}
        mlMacroF1={b?.macro_f1}
      />

      {/* Disagreement Cases Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-xs font-bold text-slate-900">
            Đối chiếu các câu khác biệt hoặc cùng sai ({filteredDisagreements.length} mẫu)
          </h4>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {(
              [
                ['all', `Tất cả (${(data?.disagreements || []).length})`],
                ['A', `Chỉ ${a?.short_label} đúng (${agree.a_only_correct ?? 0})`],
                ['B', `Chỉ ${b?.short_label} đúng (${agree.b_only_correct ?? 0})`],
                ['NONE', `Cả 2 sai (${agree.both_wrong ?? 0})`],
              ] as Array<[DisagreementFilter, string]>
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setDisagreeFilter(k)}
                className={`px-2.5 py-1 rounded-lg border font-semibold cursor-pointer ${
                  disagreeFilter === k
                    ? 'bg-blue-600 text-white border-blue-600'
                    : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        {filteredDisagreements.length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center">Không có mẫu nào trong nhóm lọc này.</p>
        ) : (
          <div className="max-h-[360px] overflow-auto rounded-lg border border-slate-200">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="p-2.5">Mã</th>
                  <th className="p-2.5">Câu hỏi</th>
                  <th className="p-2.5">Nhãn chuẩn</th>
                  <th className="p-2.5 text-[#0072B2]">{a?.short_label} (A)</th>
                  <th className="p-2.5 text-[#D55E00]">{b?.short_label} (B)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {filteredDisagreements.map((r: any) => (
                  <tr key={r.sample_id} className="hover:bg-slate-50">
                    <td className="p-2.5 font-mono font-semibold text-blue-700 whitespace-nowrap">{r.sample_id}</td>
                    <td className="p-2.5 text-slate-800 max-w-md">{r.user_input}</td>
                    <td className="p-2.5 font-mono font-semibold text-slate-900 whitespace-nowrap">{r.expected_intent}</td>
                    <td className="p-2.5 font-mono whitespace-nowrap">
                      <span className={`inline-flex items-center gap-1 ${r.a_correct ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-bold'}`}>
                        {r.a_correct ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                        {r.a_pred} ({fmt2(r.a_conf)})
                      </span>
                    </td>
                    <td className="p-2.5 font-mono whitespace-nowrap">
                      <span className={`inline-flex items-center gap-1 ${r.b_correct ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-bold'}`}>
                        {r.b_correct ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                        {r.b_pred} ({fmt2(r.b_conf)})
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
