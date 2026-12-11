import React, { useMemo, useState } from 'react';
import { BarChart3, Check, Copy, GitCompareArrows, Table2 } from 'lucide-react';

export interface PerClassIntentRow {
  intent: string;
  support: number;
  llm_precision: number;
  llm_recall: number;
  llm_f1: number;
  ml_precision: number;
  ml_recall: number;
  ml_f1: number;
  delta_f1: number;
}

interface PerClassNluAnalysisProps {
  rows: PerClassIntentRow[];
  nluTotal: number;
  llmModel?: string;
  mlModels?: string;
  labelA?: string;
  labelB?: string;
  llmMacroF1?: number;
  mlMacroF1?: number;
}

type ChartViewMode = 'side_by_side' | 'dumbbell' | 'table';
type SortMode = 'ml_asc' | 'delta_desc' | 'support_desc' | 'alpha';

const HIGH_RISK_INTENTS = new Set([
  'cancel_order',
  'request_refund',
  'payment_issue',
  'return_product',
]);

// Okabe-Ito colorblind-safe publication palette
const LLM_COLOR = '#0072B2'; // Deep Academic Blue
const ML_COLOR = '#D55E00'; // Warm Academic Vermilion
const DELTA_POS_COLOR = '#0F766E';

function fmt2(v: number | undefined | null): string {
  const num = Number(v ?? 0);
  return Number.isFinite(num) ? num.toFixed(2) : '0.00';
}

export const PerClassNluAnalysis: React.FC<PerClassNluAnalysisProps> = ({
  rows,
  nluTotal,
  llmModel = 'LLM Primary',
  mlModels = 'ML Fallback',
  labelA = 'LLM Primary',
  labelB = 'ML Dự phòng',
  llmMacroF1,
  mlMacroF1,
}) => {
  const [chartMode, setChartMode] = useState<ChartViewMode>('side_by_side');
  const [sortMode, setSortMode] = useState<SortMode>('ml_asc');
  const [hoveredIntent, setHoveredIntent] = useState<string | null>(null);
  const [copiedTable, setCopiedTable] = useState(false);

  const sortedRows = useMemo(() => {
    const copy = [...rows];
    switch (sortMode) {
      case 'ml_asc':
        copy.sort((a, b) => a.ml_f1 - b.ml_f1 || b.delta_f1 - a.delta_f1);
        break;
      case 'delta_desc':
        copy.sort((a, b) => b.delta_f1 - a.delta_f1 || a.ml_f1 - b.ml_f1);
        break;
      case 'support_desc':
        copy.sort((a, b) => b.support - a.support || a.intent.localeCompare(b.intent));
        break;
      case 'alpha':
        copy.sort((a, b) => a.intent.localeCompare(b.intent));
        break;
    }
    return copy;
  }, [rows, sortMode]);

  const summaryStats = useMemo(() => {
    const active = rows.filter((r) => r.support > 0);
    const n = active.length || 1;
    const totalSupport = rows.reduce((acc, r) => acc + Number(r.support || 0), 0);
    const avg = (fn: (r: PerClassIntentRow) => number) =>
      active.reduce((acc, r) => acc + fn(r), 0) / n;

    const macroLlmP = avg((r) => r.llm_precision);
    const macroLlmR = avg((r) => r.llm_recall);
    const macroLlmF1 = llmMacroF1 ?? avg((r) => r.llm_f1);
    const macroMlP = avg((r) => r.ml_precision);
    const macroMlR = avg((r) => r.ml_recall);
    const macroMlF1 = mlMacroF1 ?? avg((r) => r.ml_f1);

    return {
      totalSupport,
      macroLlmP,
      macroLlmR,
      macroLlmF1,
      macroMlP,
      macroMlR,
      macroMlF1,
      macroDelta: macroLlmF1 - macroMlF1,
    };
  }, [rows, llmMacroF1, mlMacroF1]);

  if (!rows.length) return null;

  const hoveredRow = sortedRows.find((r) => r.intent === hoveredIntent) || null;

  const handleCopyMarkdown = async () => {
    const header =
      `| Intent | Support | ${labelA} P (%) | ${labelA} R (%) | ${labelA} F1 (%) | ${labelB} P (%) | ${labelB} R (%) | ${labelB} F1 (%) | ΔF1 (%) |`;
    const sep = '|---|---:|---:|---:|---:|---:|---:|---:|---:|';
    const body = sortedRows.map((r) => {
      const tag = HIGH_RISK_INTENTS.has(r.intent) ? `${r.intent}*` : r.intent;
      const sign = r.delta_f1 >= 0 ? '+' : '';
      return `| ${tag} | ${r.support} | ${fmt2(r.llm_precision)} | ${fmt2(r.llm_recall)} | ${fmt2(r.llm_f1)} | ${fmt2(r.ml_precision)} | ${fmt2(r.ml_recall)} | ${fmt2(r.ml_f1)} | ${sign}${fmt2(r.delta_f1)} |`;
    });
    const footer = `| **Macro Avg** | **${summaryStats.totalSupport}** | **${fmt2(summaryStats.macroLlmP)}** | **${fmt2(summaryStats.macroLlmR)}** | **${fmt2(summaryStats.macroLlmF1)}** | **${fmt2(summaryStats.macroMlP)}** | **${fmt2(summaryStats.macroMlR)}** | **${fmt2(summaryStats.macroMlF1)}** | **+${fmt2(summaryStats.macroDelta)}** |`;
    try {
      await navigator.clipboard.writeText([header, sep, ...body, footer].join('\n'));
      setCopiedTable(true);
      setTimeout(() => setCopiedTable(false), 1800);
    } catch {
      // Ignore clipboard failures in restricted contexts
    }
  };

  // Shared SVG geometry
  const rowH = 26;
  const padTop = 58;
  const padBottom = 42;
  const svgW = 960;
  const svgH = padTop + sortedRows.length * rowH + padBottom;
  const ticks = [0, 25, 50, 75, 100];

  // Side-by-side panel x-ranges
  const labelRightX = 186;
  const supportRightX = 224;
  const llmStartX = 242;
  const llmSpanW = 245; // 0..100% -> 245px; leaves 50px for value text
  const deltaCenterX = 568;
  const mlStartX = 616;
  const mlSpanW = 245;

  // Dumbbell wide x-range
  const dbStartX = 242;
  const dbSpanW = 610; // 0..100% -> 610px

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
        <div>
          <h3 className="text-sm font-bold text-slate-900">
            F₁ theo {sortedRows.length} nhãn ý định ({nluTotal} mẫu)
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs">
            <button
              type="button"
              onClick={() => setChartMode('side_by_side')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                chartMode === 'side_by_side'
                  ? 'bg-white text-slate-900 shadow-xs border border-slate-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5 text-[#0072B2]" />
              Biểu đồ song song
            </button>
            <button
              type="button"
              onClick={() => setChartMode('dumbbell')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                chartMode === 'dumbbell'
                  ? 'bg-white text-slate-900 shadow-xs border border-slate-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <GitCompareArrows className="w-3.5 h-3.5 text-[#D55E00]" />
              Độ lệch ΔF₁
            </button>
            <button
              type="button"
              onClick={() => setChartMode('table')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                chartMode === 'table'
                  ? 'bg-white text-slate-900 shadow-xs border border-slate-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Table2 className="w-3.5 h-3.5 text-slate-700" />
              Bảng chi tiết
            </button>
          </div>

          <select
            value={sortMode}
            onChange={(e) => setSortMode(e.target.value as SortMode)}
            aria-label="Sắp xếp nhãn ý định"
            className="px-2.5 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer"
          >
            <option value="ml_asc">Sắp xếp: ML F₁ tăng dần</option>
            <option value="delta_desc">Sắp xếp: Khoảng cách ΔF₁ giảm dần</option>
            <option value="support_desc">Sắp xếp: Số mẫu (n) giảm dần</option>
            <option value="alpha">Sắp xếp: Tên Intent (A–Z)</option>
          </select>

          <button
            type="button"
            onClick={handleCopyMarkdown}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 transition-colors cursor-pointer"
          >
            {copiedTable ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
            {copiedTable ? 'Đã copy' : 'Copy Markdown'}
          </button>
        </div>
      </div>

      {/* Compact Legend + Live Hover Inspector */}
      <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] bg-slate-50/70 border border-slate-200/80 rounded-lg px-3.5 py-2">
        <div className="flex flex-wrap items-center gap-4 text-slate-700">
          <span className="inline-flex items-center gap-1.5 font-semibold">
            <span className="w-3 h-3 rounded-xs inline-block" style={{ backgroundColor: LLM_COLOR }} />
            {labelA}: {fmt2(summaryStats.macroLlmF1)}%
          </span>
          <span className="inline-flex items-center gap-1.5 font-semibold">
            <span className="w-3 h-3 rounded-xs inline-block" style={{ backgroundColor: ML_COLOR }} />
            {labelB}: {fmt2(summaryStats.macroMlF1)}%
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-600">
            <span className="w-4 border-t-2 border-dashed border-slate-700 inline-block" />
            Macro-F₁
          </span>
          <span className="inline-flex items-center gap-1 text-rose-700 font-medium">
            <span>*</span> Nhóm rủi ro tài chính
          </span>
        </div>

        {hoveredRow && (
          <div className="font-mono text-[11px] text-slate-800 bg-white px-2.5 py-0.5 rounded border border-slate-200 tabular-nums">
            <strong>{hoveredRow.intent}</strong> (n={hoveredRow.support}) • {labelA} F₁{' '}
            <strong style={{ color: LLM_COLOR }}>{fmt2(hoveredRow.llm_f1)}%</strong> (P{' '}
            {fmt2(hoveredRow.llm_precision)} / R {fmt2(hoveredRow.llm_recall)}) • {labelB} F₁{' '}
            <strong style={{ color: ML_COLOR }}>{fmt2(hoveredRow.ml_f1)}%</strong> (P{' '}
            {fmt2(hoveredRow.ml_precision)} / R {fmt2(hoveredRow.ml_recall)}) • Δ{' '}
            <strong>
              {hoveredRow.delta_f1 >= 0 ? '+' : ''}
              {fmt2(hoveredRow.delta_f1)}%
            </strong>
          </div>
        )}
      </div>

      {chartMode !== 'table' ? (
        <div className="overflow-x-auto">
          <svg
            viewBox={`0 0 ${svgW} ${svgH}`}
            className="w-full min-w-[740px] select-none font-sans"
            role="img"
            aria-label="Biểu đồ đối chiếu F1-Score theo 17 nhãn ý định giữa LLM và ML"
          >
            {chartMode === 'side_by_side' ? (
              <g>
                {/* Header Row */}
                <text x={labelRightX} y={24} textAnchor="end" fontSize="11.5" fontWeight="700" fill="#334155">
                  Nhãn Ý định
                </text>
                <text x={supportRightX} y={24} textAnchor="end" fontSize="11" fontWeight="600" fill="#64748b">
                  n
                </text>

                <text x={llmStartX} y={20} fontSize="12.5" fontWeight="700" fill="#0f172a">
                  (a) {labelA} — F₁ (%)
                </text>
                <text x={llmStartX} y={36} fontSize="10.5" fill="#475569">
                  Macro-F₁ = {fmt2(summaryStats.macroLlmF1)}% • Min = {fmt2(Math.min(...rows.map((r) => r.llm_f1)))}%
                </text>

                <text x={deltaCenterX} y={24} textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#0f172a">
                  ΔF₁
                </text>

                <text x={mlStartX} y={20} fontSize="12.5" fontWeight="700" fill="#0f172a">
                  (b) {labelB} — F₁ (%)
                </text>
                <text x={mlStartX} y={36} fontSize="10.5" fill="#475569">
                  Macro-F₁ = {fmt2(summaryStats.macroMlF1)}% • Min = {fmt2(Math.min(...rows.map((r) => r.ml_f1)))}%
                </text>

                {/* Top rule */}
                <line x1={8} y1={padTop - 8} x2={svgW - 8} y2={padTop - 8} stroke="#cbd5e1" strokeWidth="1" />

                {/* Vertical Ticks & Grid for both panels */}
                {ticks.map((tick) => {
                  const xLlm = llmStartX + (tick / 100) * llmSpanW;
                  const xMl = mlStartX + (tick / 100) * mlSpanW;
                  const axisBottomY = padTop + sortedRows.length * rowH;
                  return (
                    <g key={tick}>
                      <line
                        x1={xLlm}
                        y1={padTop - 6}
                        x2={xLlm}
                        y2={axisBottomY}
                        stroke={tick === 0 || tick === 100 ? '#cbd5e1' : '#e2e8f0'}
                        strokeWidth="1"
                      />
                      <text x={xLlm} y={axisBottomY + 16} textAnchor="middle" fontSize="10.5" fill="#64748b">
                        {tick}
                      </text>

                      <line
                        x1={xMl}
                        y1={padTop - 6}
                        x2={xMl}
                        y2={axisBottomY}
                        stroke={tick === 0 || tick === 100 ? '#cbd5e1' : '#e2e8f0'}
                        strokeWidth="1"
                      />
                      <text x={xMl} y={axisBottomY + 16} textAnchor="middle" fontSize="10.5" fill="#64748b">
                        {tick}
                      </text>
                    </g>
                  );
                })}

                {/* Axis Titles */}
                <text
                  x={llmStartX + llmSpanW / 2}
                  y={svgH - 6}
                  textAnchor="middle"
                  fontSize="10.5"
                  fontWeight="600"
                  fill="#475569"
                >
                  {labelA} F₁-Score (%)
                </text>
                <text
                  x={mlStartX + mlSpanW / 2}
                  y={svgH - 6}
                  textAnchor="middle"
                  fontSize="10.5"
                  fontWeight="600"
                  fill="#475569"
                >
                  {labelB} F₁-Score (%)
                </text>

                {/* Data Rows */}
                {sortedRows.map((row, idx) => {
                  const yTop = padTop + idx * rowH;
                  const yMid = yTop + rowH / 2;
                  const barH = 14;
                  const barY = yMid - barH / 2;
                  const isHighRisk = HIGH_RISK_INTENTS.has(row.intent);
                  const isHover = hoveredIntent === row.intent;
                  const llmW = Math.max(0, Math.min(100, row.llm_f1)) / 100 * llmSpanW;
                  const mlW = Math.max(0, Math.min(100, row.ml_f1)) / 100 * mlSpanW;
                  const deltaSign = row.delta_f1 >= 0 ? '+' : '';

                  return (
                    <g
                      key={row.intent}
                      onMouseEnter={() => setHoveredIntent(row.intent)}
                      onMouseLeave={() => setHoveredIntent(null)}
                      className="cursor-default"
                    >
                      {/* Row band background */}
                      <rect
                        x={6}
                        y={yTop}
                        width={svgW - 12}
                        height={rowH}
                        rx={3}
                        fill={isHover ? '#eff6ff' : idx % 2 === 0 ? '#f8fafc' : 'transparent'}
                      />

                      {/* Y-axis label + high-risk marker + support */}
                      <text
                        x={labelRightX}
                        y={yMid + 4}
                        textAnchor="end"
                        fontSize="11.5"
                        fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                        fontWeight={isHighRisk || isHover ? '700' : '500'}
                        fill={isHover ? '#1e3a8a' : '#0f172a'}
                      >
                        {row.intent}
                        {isHighRisk ? ' *' : ''}
                      </text>
                      <text
                        x={supportRightX}
                        y={yMid + 4}
                        textAnchor="end"
                        fontSize="10.5"
                        fill="#64748b"
                      >
                        {row.support}
                      </text>

                      {/* Panel (a) LLM Bar */}
                      <rect
                        x={llmStartX}
                        y={barY}
                        width={llmW}
                        height={barH}
                        rx={2}
                        fill={LLM_COLOR}
                        fillOpacity={isHover ? 1 : 0.88}
                      />
                      <text
                        x={llmStartX + llmW + 6}
                        y={yMid + 4}
                        fontSize="10.5"
                        fontWeight="600"
                        fill="#0f172a"
                      >
                        {fmt2(row.llm_f1)}
                      </text>

                      {/* Center Delta Bridge */}
                      <text
                        x={deltaCenterX}
                        y={yMid + 4}
                        textAnchor="middle"
                        fontSize="10.5"
                        fontWeight="700"
                        fill={row.delta_f1 >= 0 ? DELTA_POS_COLOR : '#b91c1c'}
                      >
                        {deltaSign}
                        {fmt2(row.delta_f1)}
                      </text>

                      {/* Panel (b) ML Bar */}
                      <rect
                        x={mlStartX}
                        y={barY}
                        width={mlW}
                        height={barH}
                        rx={2}
                        fill={ML_COLOR}
                        fillOpacity={isHover ? 1 : 0.85}
                      />
                      <text
                        x={mlStartX + mlW + 6}
                        y={yMid + 4}
                        fontSize="10.5"
                        fontWeight="600"
                        fill="#0f172a"
                      >
                        {fmt2(row.ml_f1)}
                      </text>
                    </g>
                  );
                })}

                {/* Macro-F1 Reference Lines (drawn over bars for scientific clarity) */}
                {(() => {
                  const axisBottomY = padTop + sortedRows.length * rowH;
                  const llmMeanX = llmStartX + (Math.min(100, summaryStats.macroLlmF1) / 100) * llmSpanW;
                  const mlMeanX = mlStartX + (Math.min(100, summaryStats.macroMlF1) / 100) * mlSpanW;
                  return (
                    <g>
                      <line
                        x1={llmMeanX}
                        y1={padTop - 6}
                        x2={llmMeanX}
                        y2={axisBottomY + 2}
                        stroke="#0f172a"
                        strokeWidth="1.5"
                        strokeDasharray="4 3"
                      />
                      <line
                        x1={mlMeanX}
                        y1={padTop - 6}
                        x2={mlMeanX}
                        y2={axisBottomY + 2}
                        stroke="#7c2d12"
                        strokeWidth="1.5"
                        strokeDasharray="4 3"
                      />
                    </g>
                  );
                })()}
              </g>
            ) : (
              /* Dumbbell Paired Comparison View */
              <g>
                <text x={labelRightX} y={24} textAnchor="end" fontSize="11.5" fontWeight="700" fill="#334155">
                  Nhãn Ý định
                </text>
                <text x={supportRightX} y={24} textAnchor="end" fontSize="11" fontWeight="600" fill="#64748b">
                  n
                </text>
                <text x={dbStartX} y={20} fontSize="12.5" fontWeight="700" fill="#0f172a">
                  Khoảng cách F₁-Score trực tiếp trên cùng trục 0–100%: {labelB} (●) vs. {labelA} (◆)
                </text>
                <text x={dbStartX} y={36} fontSize="10.5" fill="#475569">
                  Đoạn nối thể hiện mức chênh lệch ΔF₁ = {labelA} − {labelB}
                </text>
                <text x={922} y={24} textAnchor="end" fontSize="11.5" fontWeight="700" fill="#0f172a">
                  ΔF₁ (%)
                </text>

                <line x1={8} y1={padTop - 8} x2={svgW - 8} y2={padTop - 8} stroke="#cbd5e1" strokeWidth="1" />

                {ticks.map((tick) => {
                  const x = dbStartX + (tick / 100) * dbSpanW;
                  const axisBottomY = padTop + sortedRows.length * rowH;
                  return (
                    <g key={tick}>
                      <line
                        x1={x}
                        y1={padTop - 6}
                        x2={x}
                        y2={axisBottomY}
                        stroke={tick === 0 || tick === 100 ? '#cbd5e1' : '#e2e8f0'}
                        strokeWidth="1"
                      />
                      <text x={x} y={axisBottomY + 16} textAnchor="middle" fontSize="10.5" fill="#64748b">
                        {tick}%
                      </text>
                    </g>
                  );
                })}

                <text
                  x={dbStartX + dbSpanW / 2}
                  y={svgH - 6}
                  textAnchor="middle"
                  fontSize="10.5"
                  fontWeight="600"
                  fill="#475569"
                >
                  Per-Class F₁-Score (%)
                </text>

                {/* Macro-F1 Reference Lines */}
                {(() => {
                  const axisBottomY = padTop + sortedRows.length * rowH;
                  const llmMeanX = dbStartX + (Math.min(100, summaryStats.macroLlmF1) / 100) * dbSpanW;
                  const mlMeanX = dbStartX + (Math.min(100, summaryStats.macroMlF1) / 100) * dbSpanW;
                  return (
                    <g>
                      <line
                        x1={mlMeanX}
                        y1={padTop - 6}
                        x2={mlMeanX}
                        y2={axisBottomY}
                        stroke={ML_COLOR}
                        strokeOpacity="0.65"
                        strokeWidth="1.5"
                        strokeDasharray="4 3"
                      />
                      <text x={mlMeanX - 4} y={padTop - 11} textAnchor="end" fontSize="9.5" fontWeight="600" fill={ML_COLOR}>
                        {labelB} {fmt2(summaryStats.macroMlF1)}%
                      </text>
                      <line
                        x1={llmMeanX}
                        y1={padTop - 6}
                        x2={llmMeanX}
                        y2={axisBottomY}
                        stroke={LLM_COLOR}
                        strokeOpacity="0.75"
                        strokeWidth="1.5"
                        strokeDasharray="4 3"
                      />
                      <text x={llmMeanX - 4} y={padTop - 11} textAnchor="end" fontSize="9.5" fontWeight="600" fill={LLM_COLOR}>
                        {labelA} {fmt2(summaryStats.macroLlmF1)}%
                      </text>
                    </g>
                  );
                })()}

                {sortedRows.map((row, idx) => {
                  const yTop = padTop + idx * rowH;
                  const yMid = yTop + rowH / 2;
                  const isHighRisk = HIGH_RISK_INTENTS.has(row.intent);
                  const isHover = hoveredIntent === row.intent;
                  const xMl = dbStartX + (Math.max(0, Math.min(100, row.ml_f1)) / 100) * dbSpanW;
                  const xLlm = dbStartX + (Math.max(0, Math.min(100, row.llm_f1)) / 100) * dbSpanW;
                  const deltaSign = row.delta_f1 >= 0 ? '+' : '';
                  const minX = Math.min(xMl, xLlm);
                  const maxX = Math.max(xMl, xLlm);

                  return (
                    <g
                      key={row.intent}
                      onMouseEnter={() => setHoveredIntent(row.intent)}
                      onMouseLeave={() => setHoveredIntent(null)}
                      className="cursor-default"
                    >
                      <rect
                        x={6}
                        y={yTop}
                        width={svgW - 12}
                        height={rowH}
                        rx={3}
                        fill={isHover ? '#eff6ff' : idx % 2 === 0 ? '#f8fafc' : 'transparent'}
                      />

                      <text
                        x={labelRightX}
                        y={yMid + 4}
                        textAnchor="end"
                        fontSize="11.5"
                        fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                        fontWeight={isHighRisk || isHover ? '700' : '500'}
                        fill={isHover ? '#1e3a8a' : '#0f172a'}
                      >
                        {row.intent}
                        {isHighRisk ? ' *' : ''}
                      </text>
                      <text x={supportRightX} y={yMid + 4} textAnchor="end" fontSize="10.5" fill="#64748b">
                        {row.support}
                      </text>

                      {/* Baseline dotted guide */}
                      <line
                        x1={dbStartX}
                        y1={yMid}
                        x2={minX}
                        y2={yMid}
                        stroke="#e2e8f0"
                        strokeWidth="1"
                      />

                      {/* Connecting Gap Line */}
                      <line
                        x1={minX}
                        y1={yMid}
                        x2={maxX}
                        y2={yMid}
                        stroke={row.delta_f1 >= 0 ? '#93c5fd' : '#fca5a5'}
                        strokeWidth={isHover ? '4' : '3'}
                        strokeLinecap="round"
                      />

                      {/* ML Dot */}
                      <circle cx={xMl} cy={yMid} r={isHover ? 5.5 : 4.5} fill={ML_COLOR} stroke="#ffffff" strokeWidth="1.5" />
                      <text x={xMl - 8} y={yMid + 3.5} textAnchor="end" fontSize="10" fontWeight="600" fill="#9a3412">
                        {row.ml_f1.toFixed(1)}
                      </text>

                      {/* LLM Diamond */}
                      <polygon
                        points={`${xLlm},${yMid - (isHover ? 6.5 : 5.5)} ${xLlm + (isHover ? 6.5 : 5.5)},${yMid} ${xLlm},${yMid + (isHover ? 6.5 : 5.5)} ${xLlm - (isHover ? 6.5 : 5.5)},${yMid}`}
                        fill={LLM_COLOR}
                        stroke="#ffffff"
                        strokeWidth="1.5"
                      />
                      <text x={xLlm + 9} y={yMid + 3.5} textAnchor="start" fontSize="10" fontWeight="700" fill="#075985">
                        {row.llm_f1.toFixed(1)}
                      </text>

                      <text
                        x={922}
                        y={yMid + 4}
                        textAnchor="end"
                        fontSize="10.5"
                        fontWeight="700"
                        fill={row.delta_f1 >= 0 ? DELTA_POS_COLOR : '#b91c1c'}
                      >
                        {deltaSign}
                        {fmt2(row.delta_f1)}
                      </text>
                    </g>
                  );
                })}
              </g>
            )}
          </svg>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs min-w-[740px]">
            <thead>
              {/* Top heavy booktabs rule + grouped column headers */}
              <tr className="border-t-2 border-slate-800 text-slate-800 bg-slate-50/70">
                <th rowSpan={2} className="py-2.5 px-3 font-bold align-bottom border-b border-slate-400">
                  Nhãn Ý định (Intent)
                </th>
                <th rowSpan={2} className="py-2.5 px-2.5 text-right font-bold align-bottom border-b border-slate-400">
                  Support (n)
                </th>
                <th
                  colSpan={3}
                  className="pt-2 pb-1 px-2 text-center font-bold border-b border-slate-300"
                  style={{ color: LLM_COLOR }}
                >
                  {labelA} ({llmModel}) (%)
                </th>
                <th
                  colSpan={3}
                  className="pt-2 pb-1 px-2 text-center font-bold border-b border-slate-300"
                  style={{ color: ML_COLOR }}
                >
                  {labelB} ({mlModels}) (%)
                </th>
                <th rowSpan={2} className="py-2.5 px-3 text-right font-bold align-bottom border-b border-slate-400">
                  ΔF₁ (%)
                </th>
              </tr>
              <tr className="border-b border-slate-400 text-[11px] font-semibold text-slate-600 bg-slate-50/70">
                <th className="py-1.5 px-2.5 text-right">P</th>
                <th className="py-1.5 px-2.5 text-right">R</th>
                <th className="py-1.5 px-2.5 text-right text-slate-900">F₁</th>
                <th className="py-1.5 px-2.5 text-right">P</th>
                <th className="py-1.5 px-2.5 text-right">R</th>
                <th className="py-1.5 px-2.5 text-right text-slate-900">F₁</th>
              </tr>
            </thead>
            <tbody className="text-slate-800">
              {sortedRows.map((row, idx) => {
                const isHighRisk = HIGH_RISK_INTENTS.has(row.intent);
                const isHover = hoveredIntent === row.intent;
                const deltaSign = row.delta_f1 >= 0 ? '+' : '';
                return (
                  <tr
                    key={row.intent}
                    onMouseEnter={() => setHoveredIntent(row.intent)}
                    onMouseLeave={() => setHoveredIntent(null)}
                    className={`transition-colors ${
                      isHover
                        ? 'bg-blue-50/70'
                        : idx % 2 === 1
                          ? 'bg-slate-50/50'
                          : 'bg-white'
                    }`}
                  >
                    <td className="py-2 px-3 font-mono text-[11.5px] font-semibold text-slate-900">
                      {row.intent}
                      {isHighRisk && (
                        <span className="ml-1 text-rose-700 font-bold" title="High-risk financial intent">
                          *
                        </span>
                      )}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">{row.support}</td>
                    <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">
                      {fmt2(row.llm_precision)}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">
                      {fmt2(row.llm_recall)}
                    </td>
                    <td
                      className="py-2 px-2.5 text-right tabular-nums font-bold"
                      style={{ color: row.llm_f1 >= 92 ? '#0f766e' : LLM_COLOR }}
                    >
                      {fmt2(row.llm_f1)}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">
                      {fmt2(row.ml_precision)}
                    </td>
                    <td className="py-2 px-2.5 text-right tabular-nums text-slate-600">
                      {fmt2(row.ml_recall)}
                    </td>
                    <td
                      className="py-2 px-2.5 text-right tabular-nums font-bold"
                      style={{ color: row.ml_f1 >= 80 ? '#0f766e' : row.ml_f1 >= 60 ? '#b45309' : '#b91c1c' }}
                    >
                      {fmt2(row.ml_f1)}
                    </td>
                    <td
                      className="py-2 px-3 text-right tabular-nums font-bold"
                      style={{ color: row.delta_f1 >= 0 ? DELTA_POS_COLOR : '#b91c1c' }}
                    >
                      {deltaSign}
                      {fmt2(row.delta_f1)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              {/* Midrule + Summary Macro-Average Row + Heavy bottom booktabs rule */}
              <tr className="border-t border-slate-400 border-b-2 border-slate-800 bg-slate-100/80 font-bold text-slate-900">
                <td className="py-2.5 px-3">Macro Average ({sortedRows.length} lớp)</td>
                <td className="py-2.5 px-2.5 text-right tabular-nums">{summaryStats.totalSupport}</td>
                <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(summaryStats.macroLlmP)}</td>
                <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(summaryStats.macroLlmR)}</td>
                <td className="py-2.5 px-2.5 text-right tabular-nums" style={{ color: LLM_COLOR }}>
                  {fmt2(summaryStats.macroLlmF1)}
                </td>
                <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(summaryStats.macroMlP)}</td>
                <td className="py-2.5 px-2.5 text-right tabular-nums">{fmt2(summaryStats.macroMlR)}</td>
                <td className="py-2.5 px-2.5 text-right tabular-nums" style={{ color: ML_COLOR }}>
                  {fmt2(summaryStats.macroMlF1)}
                </td>
                <td className="py-2.5 px-3 text-right tabular-nums" style={{ color: DELTA_POS_COLOR }}>
                  {summaryStats.macroDelta >= 0 ? '+' : ''}
                  {fmt2(summaryStats.macroDelta)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </div>
  );
};
