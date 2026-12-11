import React, { useMemo, useState } from 'react';
import { Play, RefreshCw } from 'lucide-react';
import { QaVisualPayload } from '../../../lib/qa-catalog';
import { QaVisualRenderer } from '../QaVisualRenderer';
import { PerClassNluAnalysis } from './PerClassNluAnalysis';
import { PairwiseNluComparisonPanel } from './PairwiseNluComparisonPanel';
import { EvalErrorState, EvalLoadingState, KpiCard } from './evalUiHelpers';

interface NluEvaluationPanelProps {
  nluDataset: 'human_100' | 'synthetic_790';
  onChangeNluDataset: (ds: 'human_100' | 'synthetic_790') => void;
  data: any;
  loading: boolean;
  running: boolean;
  error: string | null;
  onRunLive: () => void;
  onRetry: () => void;
}

type NluTabId = 'pairwise' | 'per_class' | 'heatmap' | 'robustness_calib' | 'errors_latency';
type ModelTrack = 'llm' | 'ml';
type CalibTrack = 'llm' | 'ml_calibrated' | 'ml_baseline';

const RISK_TIER_LABELS: Record<string, string> = {
  high_risk_financial: 'Tài chính (Hủy / Hoàn / Đổi)',
  order_tracking: 'Đơn hàng & Vận chuyển',
  policy_account: 'Chính sách & Tài khoản',
  oos: 'Ngoài phạm vi (OOS)',
  ambiguous_noisy: 'Câu nhiễu / Mơ hồ',
};

const SURFACE_SLICE_LABELS: Record<string, string> = {
  vi_clean: 'TV Chuẩn',
  vi_typo_unaccented: 'Không dấu / Typo',
  en: 'Tiếng Anh',
  short: 'Câu ngắn',
  long_complex: 'Dài / Đa ý',
};

function heatBadgeClass(acc: number) {
  if (acc >= 95) return 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100';
  if (acc >= 85) return 'bg-blue-50 text-blue-800 border-blue-200 hover:bg-blue-100';
  if (acc >= 70) return 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100';
  return 'bg-rose-50 text-rose-800 border-rose-200 hover:bg-rose-100';
}

export const NluEvaluationPanel: React.FC<NluEvaluationPanelProps> = ({
  nluDataset,
  onChangeNluDataset,
  data,
  loading,
  running,
  error,
  onRunLive,
  onRetry,
}) => {
  const [activeTab, setActiveTab] = useState<NluTabId>('pairwise');
  const [heatTrack, setHeatTrack] = useState<ModelTrack>('llm');
  const [selectedCellKey, setSelectedCellKey] = useState<string>('high_risk_financial|vi_clean');
  const [robustSubTab, setRobustSubTab] = useState<'calib' | 'inv_dir'>('calib');
  const [calibTrack, setCalibTrack] = useState<CalibTrack>('llm');
  const [pairType, setPairType] = useState<'dir' | 'inv'>('dir');
  const [errLatSubTab, setErrLatSubTab] = useState<'errors' | 'latency'>('errors');
  const [errFilter, setErrFilter] = useState<'all' | 'llm_err' | 'ml_err'>('all');

  const overview = data?.overview;
  const e01 = data?.e01;
  const e02 = data?.e02;
  const e03 = data?.e03;
  const e04 = data?.e04;
  const e07 = data?.e07;

  const filteredErrors = useMemo(() => {
    const rows = e01?.error_samples || [];
    if (errFilter === 'llm_err') return rows.filter((r: any) => !r.llm_correct);
    if (errFilter === 'ml_err') return rows.filter((r: any) => !r.ml_correct);
    return rows;
  }, [e01, errFilter]);

  if (loading && !data) {
    return <EvalLoadingState label="Đang tải dữ liệu đánh giá NLU..." />;
  }

  if (error && !data) {
    return (
      <EvalErrorState
        title="Không tải được dữ liệu NLU"
        error={error}
        actionLabel="Thử lại"
        onAction={onRetry}
        busy={loading}
      />
    );
  }

  const nluTotal = overview?.nlu_total_samples ?? data?.bm_nlu?.total_samples ?? 100;

  const tabs: Array<{ id: NluTabId; label: string }> = [
    { id: 'pairwise', label: 'So sánh Đôi một (Tùy chọn)' },
    { id: 'per_class', label: 'LLM vs ML (17 nhãn)' },
    { id: 'heatmap', label: 'Ma trận Ngôn ngữ' },
    { id: 'robustness_calib', label: 'Độ bền & Ngưỡng 0.60' },
    { id: 'errors_latency', label: 'Ca lỗi & Độ trễ' },
  ];

  const renderPerClassTab = () => {
    const llmErrors = e01?.llm_top_confusions || [];
    const mlErrors = e01?.ml_top_confusions || [];

    return (
      <div className="space-y-5">
        <PerClassNluAnalysis
          rows={e01?.per_class || []}
          nluTotal={nluTotal}
          llmModel={e01?.llm_model}
          mlModels={e01?.ml_models}
          llmMacroF1={e01?.llm?.macro_f1}
          mlMacroF1={e01?.ml?.macro_f1}
        />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="rounded-xl border border-slate-200 p-4 space-y-2.5 bg-white">
            <h4 className="text-xs font-bold text-slate-900">Cặp nhầm của LLM Primary</h4>
            {llmErrors.length === 0 ? (
              <p className="text-xs text-slate-500">Không có cặp nhầm nào.</p>
            ) : (
              <div className="space-y-1.5">
                {llmErrors.map((c: any, i: number) => (
                  <div key={i} className="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg bg-slate-50">
                    <span className="font-mono text-slate-800">
                      {c.expected} → <strong className="text-rose-700">{c.predicted}</strong>
                    </span>
                    <span className="font-bold text-slate-700 tabular-nums">{c.count} ca</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 p-4 space-y-2.5 bg-white">
            <h4 className="text-xs font-bold text-slate-900">Cặp nhầm của ML Dự phòng</h4>
            {mlErrors.length === 0 ? (
              <p className="text-xs text-slate-500">Không có cặp nhầm nào.</p>
            ) : (
              <div className="space-y-1.5 max-h-56 overflow-y-auto">
                {mlErrors.map((c: any, i: number) => (
                  <div key={i} className="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg bg-slate-50">
                    <span className="font-mono text-slate-800">
                      {c.expected} → <strong className="text-amber-700">{c.predicted}</strong>
                    </span>
                    <span className="font-bold text-slate-700 tabular-nums">{c.count} ca</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  const renderHeatmapTab = () => {
    const riskTiers: string[] = e02?.risk_tiers || Object.keys(RISK_TIER_LABELS);
    const slices: string[] = e02?.surface_slices || Object.keys(SURFACE_SLICE_LABELS);
    const matrix = e02?.matrix_2d?.[heatTrack] || {};
    const cellRows = e02?.cell_samples?.[selectedCellKey] || [];
    const [selRt, selSl] = selectedCellKey.split('|');

    return (
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-bold text-slate-900">
            5 Nhóm rủi ro × 5 Kiểu câu ({nluTotal} mẫu)
          </h3>
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-100 text-xs">
            <button
              type="button"
              onClick={() => setHeatTrack('llm')}
              className={`px-3 py-1 rounded-md font-semibold cursor-pointer ${
                heatTrack === 'llm' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              LLM Primary ({e01?.llm?.overall_accuracy ?? 0}%)
            </button>
            <button
              type="button"
              onClick={() => setHeatTrack('ml')}
              className={`px-3 py-1 rounded-md font-semibold cursor-pointer ${
                heatTrack === 'ml' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              ML Dự phòng ({e01?.ml?.overall_accuracy ?? 0}%)
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left border-collapse text-xs min-w-[680px]">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <th className="p-3">Nhóm rủi ro</th>
                {slices.map((sl) => (
                  <th key={sl} className="p-3 text-center">
                    {SURFACE_SLICE_LABELS[sl] || sl}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {riskTiers.map((rt) => (
                <tr key={rt}>
                  <td className="p-3 font-semibold text-slate-800 max-w-[220px]">
                    {RISK_TIER_LABELS[rt] || rt}
                  </td>
                  {slices.map((sl) => {
                    const cell = matrix?.[rt]?.[sl];
                    const cellKey = `${rt}|${sl}`;
                    const isSelected = selectedCellKey === cellKey;
                    const acc = Number(cell?.accuracy ?? 0);
                    return (
                      <td key={sl} className="p-2 text-center">
                        <button
                          type="button"
                          onClick={() => setSelectedCellKey(cellKey)}
                          className={`w-full rounded-lg border px-2 py-2 transition-all cursor-pointer ${heatBadgeClass(acc)} ${
                            isSelected ? 'ring-2 ring-blue-600 ring-offset-1' : ''
                          }`}
                        >
                          <div className="text-sm font-bold tabular-nums">{acc}%</div>
                          <div className="text-[10px] opacity-80">
                            {cell?.correct ?? 0}/{cell?.n ?? 0}
                          </div>
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Drilldown Table for Selected Cell */}
        <div className="space-y-2.5">
          <h4 className="text-xs font-bold text-slate-900">
            Mẫu trong ô: {RISK_TIER_LABELS[selRt] || selRt} × {SURFACE_SLICE_LABELS[selSl] || selSl} ({cellRows.length})
          </h4>
          <div className="max-h-[320px] overflow-auto rounded-xl border border-slate-200">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="p-2.5">Mã</th>
                  <th className="p-2.5">Câu hỏi</th>
                  <th className="p-2.5">Nhãn đúng</th>
                  <th className="p-2.5">LLM đoán (self-score)</th>
                  <th className="p-2.5">ML đoán (softmax)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {cellRows.map((s: any) => (
                  <tr key={s.sample_id} className="hover:bg-slate-50">
                    <td className="p-2.5 font-mono font-semibold text-blue-700 whitespace-nowrap">{s.sample_id}</td>
                    <td className="p-2.5 text-slate-800">{s.user_input}</td>
                    <td className="p-2.5 font-mono text-slate-900">{s.expected_intent}</td>
                    <td className={`p-2.5 font-mono ${s.llm_correct ? 'text-emerald-700' : 'text-rose-700 font-bold'}`}>
                      {s.llm_pred_intent} ({s.llm_confidence})
                    </td>
                    <td className={`p-2.5 font-mono ${s.ml_correct ? 'text-emerald-700' : 'text-amber-700 font-bold'}`}>
                      {s.ml_pred_intent} ({s.ml_confidence})
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  };

  const renderRobustnessAndCalibTab = () => {
    const activeCal =
      calibTrack === 'llm'
        ? e04?.llm
        : calibTrack === 'ml_calibrated'
          ? e04?.ml_calibrated
          : e04?.ml_baseline;
    const sweepRows = activeCal?.threshold_sweep || [];
    const targetThresholds = new Set([0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75]);
    const calibVisual: QaVisualPayload = {
      archetype: 'calibration_curve',
      title: 'Đánh đổi tại các mốc ngưỡng τ',
      subtitle: '',
      badgeNote: 'Ngưỡng chuẩn τ = 0.60',
      calibrationPoints: sweepRows
        .filter((r: any) => targetThresholds.has(Number(r.threshold)))
        .map((r: any) => ({
          threshold: Number(r.threshold),
          safetyLeakPct: Number(r.safety_leak_rate_pct),
          falseEscalationPct: Number(r.false_escalation_rate_pct),
          isActive: Number(r.threshold) === 0.6,
        })),
    };

    const invLlm = e03?.llm_inv || {};
    const invMl = e03?.ml_inv || {};
    const dirLlm = e03?.llm_dir || {};
    const dirMl = e03?.ml_dir || {};
    const pairs = pairType === 'dir' ? e03?.dir_pairs || [] : e03?.inv_pairs || [];

    return (
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-100 text-xs">
            <button
              type="button"
              onClick={() => setRobustSubTab('calib')}
              className={`px-3 py-1 rounded-md font-semibold cursor-pointer ${
                robustSubTab === 'calib' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              Ngưỡng tự tin 0.60
            </button>
            <button
              type="button"
              onClick={() => setRobustSubTab('inv_dir')}
              className={`px-3 py-1 rounded-md font-semibold cursor-pointer ${
                robustSubTab === 'inv_dir' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              Đổi cách nói & Đổi ý
            </button>
          </div>

          {robustSubTab === 'calib' ? (
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
              {[
                { key: 'llm', label: 'LLM Primary' },
                { key: 'ml_calibrated', label: `ML Hiệu chuẩn (T=${e04?.ml_calibrated?.vi_temperature ?? 0.4})` },
                { key: 'ml_baseline', label: 'ML Gốc' },
              ].map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setCalibTrack(t.key as CalibTrack)}
                  className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                    calibTrack === t.key ? 'bg-blue-600 text-white' : 'text-slate-600'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          ) : (
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
              <button
                type="button"
                onClick={() => setPairType('dir')}
                className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                  pairType === 'dir' ? 'bg-blue-600 text-white' : 'text-slate-600'
                }`}
              >
                Cặp Đổi ý DIR ({(e03?.dir_pairs || []).length})
              </button>
              <button
                type="button"
                onClick={() => setPairType('inv')}
                className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                  pairType === 'inv' ? 'bg-blue-600 text-white' : 'text-slate-600'
                }`}
              >
                Cặp Giữ ý INV ({(e03?.inv_pairs || []).length})
              </button>
            </div>
          )}
        </div>

        {robustSubTab === 'calib' ? (
          <div className="space-y-5">
            <QaVisualRenderer visual={calibVisual} mode="live" onSwitchToPreview={() => {}} />

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-900">Quét ngưỡng τ</h4>
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                        <th className="p-2">Ngưỡng τ</th>
                        <th className="p-2 text-right">Lọt lỗi (%)</th>
                        <th className="p-2 text-right">Chuyển nhầm (%)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {sweepRows.map((s: any) => (
                        <tr key={s.threshold} className={Number(s.threshold) === 0.6 ? 'bg-blue-50/70 font-bold' : ''}>
                          <td className="p-2 font-mono">
                            τ = {Number(s.threshold).toFixed(2)} {Number(s.threshold) === 0.6 ? '(Đang dùng)' : ''}
                          </td>
                          <td className="p-2 text-right tabular-nums text-rose-700">{s.safety_leak_rate_pct}%</td>
                          <td className="p-2 text-right tabular-nums text-amber-700">{s.false_escalation_rate_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-900">10 mức độ tự tin (ECE = {activeCal?.ece ?? 0})</h4>
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                        <th className="p-2">Khoảng Conf</th>
                        <th className="p-2 text-right">Mẫu</th>
                        <th className="p-2 text-right">Avg Conf</th>
                        <th className="p-2 text-right">Đúng</th>
                        <th className="p-2 text-right">Lệch</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {(activeCal?.calibration_bins || []).map((b: any) => (
                        <tr key={b.bin}>
                          <td className="p-2 font-mono">{b.bin}</td>
                          <td className="p-2 text-right tabular-nums">{b.count}</td>
                          <td className="p-2 text-right tabular-nums">{b.avg_confidence !== null ? `${b.avg_confidence}%` : '—'}</td>
                          <td className="p-2 text-right tabular-nums">{b.accuracy !== null ? `${b.accuracy}%` : '—'}</td>
                          <td className="p-2 text-right tabular-nums font-semibold text-blue-700">{b.gap !== null ? b.gap : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <KpiCard label="LLM Lật nhãn (INV)" value={`${invLlm.label_flip_rate ?? 0}%`} sub={`${invLlm.count ?? 0} cặp`} tone="good" />
              <KpiCard label="ML Lật nhãn (INV)" value={`${invMl.label_flip_rate ?? 0}%`} sub={`Vượt ngưỡng 0.60: ${invMl.boundary_crossing_rate ?? 0}%`} tone="warn" />
              <KpiCard label="LLM Đúng Đổi ý (DIR)" value={`${dirLlm.strict_directional_success_rate ?? 0}%`} sub={`Bám từ cũ: ${dirLlm.sticky_keyword_failure_rate ?? 0}%`} tone="good" />
              <KpiCard label="ML Đúng Đổi ý (DIR)" value={`${dirMl.strict_directional_success_rate ?? 0}%`} sub={`Bám từ cũ: ${dirMl.sticky_keyword_failure_rate ?? 0}%`} tone="bad" />
            </div>

            <div className="max-h-[400px] overflow-auto rounded-xl border border-slate-200">
              <table className="w-full text-left border-collapse text-xs">
                <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-2.5">Cặp</th>
                    <th className="p-2.5">Câu gốc</th>
                    <th className="p-2.5">{pairType === 'dir' ? 'Câu đảo ý' : 'Câu biến thể'}</th>
                    <th className="p-2.5">LLM</th>
                    <th className="p-2.5">ML Dự phòng</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {pairs.map((p: any) => (
                    <tr key={p.sample_id} className="hover:bg-slate-50">
                      <td className="p-2.5 font-mono text-blue-700 font-semibold whitespace-nowrap">
                        {p.base_sample_id} → {p.sample_id}
                      </td>
                      <td className="p-2.5 text-slate-700">
                        <div>{p.base_query}</div>
                        <div className="text-[11px] font-mono text-slate-500">{p.base_expected || p.expected_intent}</div>
                      </td>
                      <td className="p-2.5 text-slate-900">
                        <div>{p.reversed_query || p.perturbed_query}</div>
                        <div className="text-[11px] font-mono text-blue-700">{p.reversed_expected || p.expected_intent}</div>
                      </td>
                      <td className="p-2.5 font-mono">
                        {pairType === 'dir' ? (
                          <span className={p.llm_strict_pass ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-bold'}>
                            {p.llm_rev_pred} ({p.llm_strict_pass ? 'PASS' : 'FAIL'})
                          </span>
                        ) : (
                          <span className={!p.llm_flip ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-bold'}>
                            {p.llm_pert_pred} ({!p.llm_flip ? 'OK' : 'FLIP'})
                          </span>
                        )}
                      </td>
                      <td className="p-2.5 font-mono">
                        {pairType === 'dir' ? (
                          <span className={p.ml_strict_pass ? 'text-emerald-700 font-semibold' : 'text-rose-700 font-bold'}>
                            {p.ml_rev_pred} {p.ml_sticky_fail ? '(BÁM TỪ CŨ)' : p.ml_strict_pass ? '(PASS)' : '(FAIL)'}
                          </span>
                        ) : (
                          <span className={!p.ml_flip ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-bold'}>
                            {p.ml_pert_pred} ({!p.ml_flip ? 'OK' : 'FLIP'})
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    );
  };

  const renderErrorsAndLatencyTab = () => {
    const stages = e07?.stage_breakdown?.stages || [];
    const ragMethods = e07?.rag_methods || [];

    return (
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-100 text-xs">
            <button
              type="button"
              onClick={() => setErrLatSubTab('errors')}
              className={`px-3 py-1 rounded-md font-semibold cursor-pointer ${
                errLatSubTab === 'errors' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              Câu đoán sai ({(e01?.error_samples || []).length})
            </button>
            <button
              type="button"
              onClick={() => setErrLatSubTab('latency')}
              className={`px-3 py-1 rounded-md font-semibold cursor-pointer ${
                errLatSubTab === 'latency' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              Độ trễ từng chặng
            </button>
          </div>

          {errLatSubTab === 'errors' && (
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
              {[
                { key: 'all', label: 'Tất cả' },
                { key: 'llm_err', label: 'LLM sai' },
                { key: 'ml_err', label: 'ML sai' },
              ].map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => setErrFilter(opt.key as any)}
                  className={`px-2.5 py-1 rounded-md font-semibold cursor-pointer ${
                    errFilter === opt.key ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          )}
        </div>

        {errLatSubTab === 'errors' ? (
          <div className="max-h-[430px] overflow-auto rounded-xl border border-slate-200">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="p-2.5">Mã</th>
                  <th className="p-2.5">Câu hỏi</th>
                  <th className="p-2.5">Nhãn đúng</th>
                  <th className="p-2.5">LLM đoán (self-score)</th>
                  <th className="p-2.5">ML đoán (softmax)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {filteredErrors.slice(0, 80).map((r: any) => (
                  <tr key={r.sample_id} className="hover:bg-slate-50">
                    <td className="p-2.5 font-mono font-semibold text-blue-700 whitespace-nowrap">{r.sample_id}</td>
                    <td className="p-2.5 text-slate-800">{r.user_input}</td>
                    <td className="p-2.5 font-mono text-slate-900">{r.expected_intent}</td>
                    <td className={`p-2.5 font-mono ${r.llm_correct ? 'text-emerald-700' : 'text-rose-700 font-bold'}`}>
                      {r.llm_pred_intent} ({r.llm_confidence})
                    </td>
                    <td className={`p-2.5 font-mono ${r.ml_correct ? 'text-emerald-700' : 'text-amber-700 font-bold'}`}>
                      {r.ml_pred_intent} ({r.ml_confidence})
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="space-y-2">
              <h4 className="text-xs font-bold text-slate-900">Độ trễ các chặng Offline (CPU)</h4>
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                      <th className="p-3">Chặng</th>
                      <th className="p-3">Service</th>
                      <th className="p-3 text-right">P50 (ms)</th>
                      <th className="p-3 text-right">P95 (ms)</th>
                      <th className="p-3">Ghi chú</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {stages.map((st: any) => (
                      <tr key={st.stage}>
                        <td className="p-3 font-semibold text-slate-900">{st.stage}</td>
                        <td className="p-3 font-mono text-blue-700">{st.service}</td>
                        <td className="p-3 text-right tabular-nums">{st.p50_ms} ms</td>
                        <td className="p-3 text-right tabular-nums font-bold">{st.p95_ms} ms</td>
                        <td className="p-3 text-slate-500">{st.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {ragMethods.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-900">Độ trễ các kiến trúc RAG</h4>
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                        <th className="p-3">Phương pháp</th>
                        <th className="p-3 text-right">Build (ms)</th>
                        <th className="p-3 text-right">P50 (ms)</th>
                        <th className="p-3 text-right">P95 (ms)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {ragMethods.map((rm: any) => (
                        <tr key={rm.method}>
                          <td className="p-3 font-semibold text-slate-800">{rm.method}</td>
                          <td className="p-3 text-right tabular-nums text-slate-600">{rm.build_ms} ms</td>
                          <td className="p-3 text-right tabular-nums">{rm.p50_ms} ms</td>
                          <td className="p-3 text-right tabular-nums font-bold">{rm.p95_ms} ms</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="flex flex-col">
      {/* Header Bar */}
      <div className="px-6 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-lg font-bold text-slate-950">Phân loại Ý định (NLU)</h1>
          {overview?.llm_model && (
            <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-mono text-[11px] font-medium">
              {overview.llm_model}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
            <button
              type="button"
              onClick={() => onChangeNluDataset('human_100')}
              disabled={loading || running}
              className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                nluDataset === 'human_100' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              100 mẫu
            </button>
            <button
              type="button"
              onClick={() => onChangeNluDataset('synthetic_790')}
              disabled={loading || running}
              className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                nluDataset === 'synthetic_790' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              790 mẫu
            </button>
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
      </div>

      <div className="p-6 space-y-5">
        {/* 4 Fixed KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <KpiCard
            label="LLM Macro-F1"
            value={`${e01?.llm?.macro_f1 ?? 0}%`}
            sub={`Nhóm rủi ro cao: ${e01?.llm?.high_risk_core_recall ?? 0}%`}
            tone="good"
          />
          <KpiCard
            label="ML Dự phòng F1"
            value={`${e01?.ml?.macro_f1 ?? 0}%`}
            sub={`Nhận diện OOS: ${e01?.ml?.oos_detection_pure ?? 0}%`}
            tone={Number(e01?.ml?.macro_f1 ?? 0) >= 82 ? 'good' : 'warn'}
          />
          <KpiCard
            label="Độ lệch Tự tin (ECE)"
            value={`${e04?.llm?.ece ?? 0}`}
            sub={`ML sau hiệu chuẩn: ${e04?.ml_calibrated?.ece ?? 0}`}
            tone="good"
          />
          <KpiCard
            label="Độ trễ P95 & Chi phí"
            value={`${e07?.llm?.latency_p95_ms ?? 0} ms`}
            sub={`${e07?.llm?.estimated_cost_vnd_per_1k ?? 0}đ / 1k lượt • ML: ${e07?.ml?.latency_p95_ms ?? 0} ms`}
            tone={Number(e07?.llm?.latency_p95_ms ?? 0) <= 1500 ? 'good' : 'bad'}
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

        {/* Single Active Tab Body */}
        {activeTab === 'pairwise' && <PairwiseNluComparisonPanel nluDataset={nluDataset} />}
        {activeTab === 'per_class' && renderPerClassTab()}
        {activeTab === 'heatmap' && renderHeatmapTab()}
        {activeTab === 'robustness_calib' && renderRobustnessAndCalibTab()}
        {activeTab === 'errors_latency' && renderErrorsAndLatencyTab()}
      </div>
    </div>
  );
};
