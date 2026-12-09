import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  GitBranch,
  Play,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import {
  TestingCheckStatus,
  TestingItemStatus,
  TreeNodeCheckResult,
} from '../../../types';
import { SYSTEM_FLOW_LINKS } from './service-trees-meta';

interface SystemFlowPanelProps {
  nodeResults: Record<string, TreeNodeCheckResult>;
  runningTargetId: string | null;
  runError: string | null;
  onRunNode: (nodeId: string) => void;
}

function statusDot(status?: TestingItemStatus | TestingCheckStatus, isRunning?: boolean) {
  if (isRunning) {
    return <RefreshCw className="w-3.5 h-3.5 text-blue-600 animate-spin shrink-0" />;
  }
  switch (status) {
    case 'PASS':
      return <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />;
    case 'WARN':
    case 'PENDING':
      return <AlertTriangle className="w-3.5 h-3.5 text-amber-500 shrink-0" />;
    case 'FAIL':
    case 'ERROR':
      return <XCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />;
    default:
      return <span className="w-2.5 h-2.5 rounded-full bg-slate-300 shrink-0" />;
  }
}

function statusPill(status?: TestingItemStatus) {
  switch (status) {
    case 'PASS':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
          <CheckCircle2 className="w-3.5 h-3.5" /> PASS
        </span>
      );
    case 'WARN':
    case 'PENDING':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
          <AlertTriangle className="w-3.5 h-3.5" /> WARN
        </span>
      );
    case 'FAIL':
    case 'ERROR':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
          <XCircle className="w-3.5 h-3.5" /> {status}
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600 border border-slate-200">
          <Clock className="w-3.5 h-3.5" /> Chưa test
        </span>
      );
  }
}

export const SystemFlowPanel: React.FC<SystemFlowPanelProps> = ({
  nodeResults,
  runningTargetId,
  runError,
  onRunNode,
}) => {
  const [selectedLinkId, setSelectedLinkId] = useState<string>(SYSTEM_FLOW_LINKS[0].id);

  const selectedLink = useMemo(
    () => SYSTEM_FLOW_LINKS.find((l) => l.id === selectedLinkId) || SYSTEM_FLOW_LINKS[0],
    [selectedLinkId]
  );

  const selectedResult = nodeResults[selectedLink.id];
  const allResult = nodeResults['sys:all'];
  const isBusy = Boolean(runningTargetId);

  return (
    <div className="p-5 sm:p-6 space-y-6">
      {/* Compact Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold text-slate-950">Luồng Liên kết Toàn Hệ thống</h2>
            {statusPill(allResult?.status)}
          </div>
          <p className="text-[13.5px] text-slate-600 mt-0.5">
            Kiểm tra giao tiếp nối giữa các service với nhau.
          </p>
        </div>

        <button
          type="button"
          onClick={() => onRunNode('sys:all')}
          disabled={isBusy}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-[13.5px] font-semibold shadow-sm cursor-pointer"
        >
          {runningTargetId === 'sys:all' ? (
            <RefreshCw className="w-4 h-4 animate-spin" />
          ) : (
            <Play className="w-4 h-4" />
          )}
          Test Toàn bộ Luồng Hệ thống
        </button>
      </div>

      {runError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">
          {runError}
        </div>
      )}

      {/* Visual Architecture Flow Strip */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-center gap-2 text-[12.5px] font-mono font-semibold text-slate-800">
          <span className="px-3 py-1.5 rounded-lg bg-white border border-slate-200">Frontend (:5173)</span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-lg bg-white border border-slate-200">Gateway (:8000)</span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-lg bg-white border border-slate-200">Conversation (:8006)</span>
          <ArrowRight className="w-4 h-4 text-slate-400" />
          <span className="px-3 py-1.5 rounded-lg bg-white border border-slate-200">
            Intent (:8005) • RAG (:8002) • Telemetry (:8003)
          </span>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2 text-[12px] font-mono text-slate-600">
          <span className="px-2.5 py-1 rounded-lg bg-white border border-slate-200">Document (:8004)</span>
          <ArrowRight className="w-3.5 h-3.5 text-slate-400" />
          <span className="px-2.5 py-1 rounded-lg bg-white border border-slate-200">RAG (:8002) /sync-kb</span>
          <span className="mx-2 text-slate-300">|</span>
          <span className="px-2.5 py-1 rounded-lg bg-white border border-slate-200">Backend → External LLM (HTTPS)</span>
        </div>
      </div>

      {/* 6 Clickable Cross-Service Link Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
        {SYSTEM_FLOW_LINKS.map((link) => {
          const res = nodeResults[link.id];
          const active = selectedLink.id === link.id;
          const isRunning = runningTargetId === link.id || runningTargetId === 'sys:all';
          return (
            <button
              key={link.id}
              type="button"
              onClick={() => setSelectedLinkId(link.id)}
              className={`text-left rounded-xl border p-3.5 transition-all cursor-pointer space-y-1.5 ${
                active
                  ? 'border-blue-600 bg-blue-50/70 ring-2 ring-blue-200'
                  : res?.status === 'PASS'
                    ? 'border-emerald-200 bg-emerald-50/30 hover:border-emerald-300'
                    : res?.status === 'FAIL' || res?.status === 'ERROR'
                      ? 'border-rose-300 bg-rose-50/40'
                      : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-[13px] font-bold text-slate-900 min-w-0 truncate">
                  {statusDot(res?.status, isRunning)}
                  <span className="truncate">
                    {link.fromLabel} → {link.toLabel}
                  </span>
                </div>
                {res && (
                  <span className="font-mono text-[11px] text-slate-500 shrink-0">
                    {res.duration_ms.toFixed(0)} ms
                  </span>
                )}
              </div>
              <div className="text-[12px] font-mono text-blue-700 truncate">{link.shortLabel}</div>
            </button>
          );
        })}
      </div>

      {/* Selected Link Details + Run */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <GitBranch className="w-4 h-4 text-blue-600" />
              <h3 className="text-[15px] font-bold text-slate-950">
                {selectedLink.fromLabel} → {selectedLink.toLabel}
              </h3>
              {statusPill(selectedResult?.status)}
            </div>
            <p className="text-[13.5px] text-slate-600 mt-1">{selectedLink.summary}</p>
          </div>

          <button
            type="button"
            onClick={() => onRunNode(selectedLink.id)}
            disabled={isBusy}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-[13px] font-semibold cursor-pointer"
          >
            {runningTargetId === selectedLink.id ? (
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5" />
            )}
            Chạy Test Tuyến này
          </button>
        </div>

        {selectedResult && selectedResult.flow_steps.length > 0 && (
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full text-left border-collapse text-[12.5px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="py-2 px-3 w-[28%]">Kiểm tra</th>
                  <th className="py-2 px-3 w-[24%]">Phạm vi</th>
                  <th className="py-2 px-3 w-[40%]">Kết quả</th>
                  <th className="py-2 px-3 w-[8%] text-right">KQ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {selectedResult.flow_steps.map((st) => (
                  <tr key={st.step_id}>
                    <td className="py-2 px-3 font-semibold text-slate-900">{st.title}</td>
                    <td className="py-2 px-3 font-mono text-[11.5px] text-slate-500">{st.input_summary}</td>
                    <td className="py-2 px-3 text-slate-700">{st.output_summary}</td>
                    <td className="py-2 px-3 text-right">{statusDot(st.status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {selectedResult && selectedResult.specimens.length > 0 && (
          <div className="max-h-[340px] overflow-auto rounded-lg border border-slate-200">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead className="sticky top-0 bg-slate-100 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="py-2 px-3">Đầu vào</th>
                  <th className="py-2 px-3">Kỳ vọng</th>
                  <th className="py-2 px-3">Thực tế</th>
                  <th className="py-2 px-3 text-right">KQ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {selectedResult.specimens.map((sp) => (
                  <tr
                    key={sp.id}
                    className={
                      sp.status === 'FAIL' ? 'bg-rose-50/50' : sp.status === 'WARN' ? 'bg-amber-50/40' : ''
                    }
                  >
                    <td className="py-2 px-3 align-top text-slate-800 break-words">
                      <div className="font-semibold text-slate-900">{sp.label || sp.id}</div>
                      <div className="text-[11px] text-slate-500">{sp.input_data}</div>
                    </td>
                    <td className="py-2 px-3 align-top text-slate-600 break-words">{sp.expected}</td>
                    <td className="py-2 px-3 align-top font-mono text-[11.5px] text-slate-800 break-words">
                      {sp.observed}
                    </td>
                    <td className="py-2 px-3 align-top text-right whitespace-nowrap">
                      {statusDot(sp.status)}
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
