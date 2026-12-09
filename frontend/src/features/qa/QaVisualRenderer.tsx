import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Eye, Play, XCircle } from 'lucide-react';
import { QaDataMode, QaVisualPayload } from '../../lib/qa-catalog';

interface QaVisualRendererProps {
  visual: QaVisualPayload | null;
  mode: QaDataMode;
  liveEmptyReason?: string;
  onSwitchToPreview: () => void;
  onRunLiveSuite?: () => void;
}

export const QaVisualRenderer: React.FC<QaVisualRendererProps> = ({
  visual,
  mode,
  liveEmptyReason,
  onSwitchToPreview,
  onRunLiveSuite,
}) => {
  const [selectedHeatmapCell, setSelectedHeatmapCell] = useState<string | null>(null);

  if (!visual) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-6 text-center space-y-3">
        <div className="w-10 h-10 rounded-full bg-slate-200/80 text-slate-600 flex items-center justify-center mx-auto">
          <Clock className="w-5 h-5" />
        </div>
        <div className="max-w-lg mx-auto space-y-1">
          <p className="text-sm font-semibold text-slate-800">
            {mode === 'live' ? 'Chưa có số liệu thực tế cho hạng mục này' : 'Chưa có dữ liệu biểu đồ'}
          </p>
          <p className="text-xs text-slate-500 leading-relaxed">
            {liveEmptyReason ||
              'Hệ thống chỉ hiển thị số liệu thật khi runner hoặc bộ Benchmark của hạng mục này được tích hợp xong.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
          <button
            type="button"
            onClick={onSwitchToPreview}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-white border border-slate-300 text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <Eye className="w-3.5 h-3.5 text-blue-600" />
            Xem mẫu giao diện (UI Preview)
          </button>
          {onRunLiveSuite && (
            <button
              type="button"
              onClick={onRunLiveSuite}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 transition-colors cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              Chạy đồng bộ Live Runner
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h4 className="text-sm font-bold text-slate-900">{visual.title}</h4>
          {visual.subtitle && <p className="text-xs text-slate-500">{visual.subtitle}</p>}
        </div>
        {visual.badgeNote && (
          <span className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-blue-50 text-blue-700 border border-blue-200">
            {visual.badgeNote}
          </span>
        )}
      </div>

      {/* 1. Trend Overview (SVG Area Chart like Facebook Insights) */}
      {visual.archetype === 'trend_overview' && visual.trendPoints && visual.trendPoints.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4">
          {(() => {
            const pts = visual.trendPoints;
            const width = 640;
            const height = 180;
            const padX = 28;
            const padY = 20;
            const usableW = width - padX * 2;
            const usableH = height - padY * 2;
            const stepX = pts.length > 1 ? usableW / (pts.length - 1) : 0;
            const coords = pts.map((p, i) => {
              const clamped = Math.max(0, Math.min(100, p.primary));
              const x = pts.length > 1 ? padX + i * stepX : width / 2;
              const y = padY + usableH - (clamped / 100) * usableH;
              return { x, y, ...p };
            });
            const linePath = coords.map((c, idx) => `${idx === 0 ? 'M' : 'L'} ${c.x} ${c.y}`).join(' ');
            const areaPath =
              coords.length > 1
                ? `${linePath} L ${coords[coords.length - 1].x} ${height - padY} L ${coords[0].x} ${height - padY} Z`
                : '';

            return (
              <div className="space-y-2">
                <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-44 overflow-visible">
                  {[0, 25, 50, 75, 100].map((tick) => {
                    const y = padY + usableH - (tick / 100) * usableH;
                    return (
                      <g key={tick}>
                        <line x1={padX} y1={y} x2={width - padX} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
                        <text x={2} y={y + 4} fontSize="11" fill="#94a3b8">
                          {tick}%
                        </text>
                      </g>
                    );
                  })}
                  {areaPath && <path d={areaPath} fill="#2563eb" fillOpacity="0.12" />}
                  {linePath && <path d={linePath} fill="none" stroke="#2563eb" strokeWidth="2.5" strokeLinecap="round" />}
                  {coords.map((c) => (
                    <g key={c.label}>
                      <circle cx={c.x} cy={c.y} r="4.5" fill="#ffffff" stroke="#2563eb" strokeWidth="2.5" />
                      <text x={c.x} y={c.y - 10} textAnchor="middle" fontSize="11" fontWeight="600" fill="#1e40af">
                        {c.primary.toFixed(0)}%
                      </text>
                    </g>
                  ))}
                </svg>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1 border-t border-slate-200/80">
                  {coords.map((c) => (
                    <div key={c.label} className="text-center">
                      <span className="text-[11px] font-medium text-slate-600">{c.label}</span>
                    </div>
                  ))}
                </div>
              </div>
            );
          })()}
        </div>
      )}

      {/* 2. 2D Slicing Heatmap */}
      {visual.archetype === 'heatmap_2d' && visual.heatmapRows && (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left border-collapse min-w-[580px]">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-600">
                <th className="p-2.5">Nhóm rủi ro nghiệp vụ</th>
                {visual.heatmapRows[0]?.cells.map((cell) => (
                  <th key={cell.surface} className="p-2.5 text-center">
                    {cell.surface}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-xs">
              {visual.heatmapRows.map((row) => (
                <tr key={row.riskTier} className="bg-white">
                  <td className="p-2.5 font-medium text-slate-800 max-w-[210px]">{row.riskTier}</td>
                  {row.cells.map((cell) => {
                    const key = `${row.riskTier}::${cell.surface}`;
                    const isSelected = selectedHeatmapCell === key;
                    const toneClass =
                      cell.passRate >= 92
                        ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                        : cell.passRate >= 85
                          ? 'bg-blue-50 text-blue-800 border-blue-200'
                          : 'bg-amber-50 text-amber-900 border-amber-300';
                    return (
                      <td key={cell.surface} className="p-1.5 text-center">
                        <button
                          type="button"
                          onClick={() => setSelectedHeatmapCell(isSelected ? null : key)}
                          className={`w-full rounded-lg border px-2 py-2 transition-all cursor-pointer ${toneClass} ${
                            isSelected ? 'ring-2 ring-blue-600 shadow-sm' : 'hover:opacity-90'
                          }`}
                          title={cell.note || `${cell.surface}: ${cell.passRate}% (${cell.sampleCount} mẫu)`}
                        >
                          <div className="font-bold text-sm">{cell.passRate}%</div>
                          <div className="text-[10px] opacity-80">n={cell.sampleCount}</div>
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          {selectedHeatmapCell && (
            <div className="px-3 py-2 bg-blue-50/70 border-t border-blue-200 text-xs text-blue-900">
              Đang chọn lát cắt: <span className="font-semibold">{selectedHeatmapCell.replace('::', ' • ')}</span> — Trong bản Wave 3, click ô này sẽ lọc trực tiếp danh sách mẫu sai bên dưới.
            </div>
          )}
        </div>
      )}

      {/* 3. Oracle 3-Layer Funnel */}
      {visual.archetype === 'oracle_funnel' && visual.funnelStages && (
        <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/40 p-4">
          {visual.funnelStages.map((stage, idx) => (
            <div key={stage.stage} className="space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div>
                  <span className="font-bold text-slate-900">{stage.stage}</span>
                  <span className="text-slate-500 ml-2">{stage.subtitle}</span>
                </div>
                <div className="flex items-center gap-2 font-semibold tabular-nums">
                  <span className="text-slate-700">{stage.count} mẫu</span>
                  <span className="px-2 py-0.5 rounded-md bg-white border border-slate-200 text-blue-700">
                    {stage.pct}%
                  </span>
                </div>
              </div>
              <div className="h-3.5 w-full rounded-full bg-slate-200/80 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${
                    idx === 0
                      ? 'bg-slate-500'
                      : idx === 1
                        ? 'bg-blue-500'
                        : idx === 2
                          ? 'bg-indigo-600'
                          : 'bg-emerald-600'
                  }`}
                  style={{ width: `${Math.max(4, Math.min(100, stage.pct))}%` }}
                />
              </div>
              <p className="text-[11px] text-slate-500">{stage.note}</p>
            </div>
          ))}
        </div>
      )}

      {/* 4. Confidence Calibration Curve (0.60 Threshold) */}
      {visual.archetype === 'calibration_curve' && visual.calibrationPoints && (
        <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-7 gap-2">
            {visual.calibrationPoints.map((pt) => (
              <div
                key={pt.threshold}
                className={`rounded-lg border p-2.5 text-center space-y-1.5 ${
                  pt.isActive
                    ? 'bg-blue-50 border-blue-600 ring-1 ring-blue-600 shadow-sm'
                    : 'bg-white border-slate-200'
                }`}
              >
                <div className="text-xs font-bold text-slate-900">
                  τ = {pt.threshold.toFixed(2)}
                  {pt.isActive && (
                    <span className="block text-[10px] font-semibold text-blue-700 mt-0.5">Đang dùng</span>
                  )}
                </div>
                <div className="space-y-1 text-[11px]">
                  <div className="text-rose-700 font-semibold">Lọt lỗi: {pt.safetyLeakPct}%</div>
                  <div className="text-amber-700 font-medium">Chuyển nhầm: {pt.falseEscalationPct}%</div>
                </div>
              </div>
            ))}
          </div>
          <p className="text-[11px] text-slate-500">
            Ngưỡng τ = 0.60 giữ tỷ lệ lọt lỗi ở mức thấp trong khi chưa đẩy quá nhiều câu hợp lệ sang nhân viên trực.
          </p>
        </div>
      )}

      {/* 5. Horizontal Comparison Bars */}
      {visual.archetype === 'comparison_bars' && visual.comparisonRows && (
        <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/40 p-4">
          {visual.comparisonRows.map((row) => {
            const barColor =
              row.status === 'best'
                ? 'bg-blue-600'
                : row.status === 'warning'
                  ? 'bg-amber-500'
                  : 'bg-slate-500';
            return (
              <div key={row.label} className="space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-slate-800">{row.label}</span>
                  <div className="flex items-center gap-2">
                    {row.secondaryLabel && (
                      <span className="text-[11px] text-slate-500">{row.secondaryLabel}</span>
                    )}
                    <span className="font-bold text-slate-900 tabular-nums">{row.primaryLabel}</span>
                  </div>
                </div>
                <div className="h-2.5 w-full rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className={`h-full rounded-full ${barColor}`}
                    style={{ width: `${Math.max(4, Math.min(100, row.primaryValue))}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* 6. Multi-Layer Gate Matrix */}
      {visual.archetype === 'gate_matrix' && visual.gateRows && (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left border-collapse min-w-[540px]">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-600">
                <th className="p-2.5">Tầng kiểm định</th>
                <th className="p-2.5">Tiêu chí</th>
                <th className="p-2.5">Hiện tại</th>
                <th className="p-2.5">Ngưỡng</th>
                <th className="p-2.5">Trạng thái</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white text-xs">
              {visual.gateRows.map((g) => (
                <tr key={g.layer} className="hover:bg-slate-50/70">
                  <td className="p-2.5 font-semibold text-slate-900">{g.layer}</td>
                  <td className="p-2.5 text-slate-700">
                    <div>{g.criterion}</div>
                    <div className="text-[11px] text-slate-400">{g.ownerNote}</div>
                  </td>
                  <td className="p-2.5 font-medium text-slate-800">{g.currentValue}</td>
                  <td className="p-2.5 text-slate-600">{g.threshold}</td>
                  <td className="p-2.5">
                    {g.status === 'PASS' ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <CheckCircle2 className="w-3 h-3" /> PASS
                      </span>
                    ) : g.status === 'WARN' ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                        <AlertTriangle className="w-3 h-3" /> WARN
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
                        <XCircle className="w-3 h-3" /> {g.status}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
