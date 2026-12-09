import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FolderTree,
  GitMerge,
  Play,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import {
  TestingCheckStatus,
  TestingItemStatus,
  TreeNodeCheckResult,
} from '../../../types';
import {
  ServiceTreeSpec,
  TreeBranchSpec,
  TreeLeafSpec,
} from './service-trees-meta';

interface ServiceTreeAndFlowPanelProps {
  service: ServiceTreeSpec;
  nodeResults: Record<string, TreeNodeCheckResult>;
  runningTargetId: string | null;
  runError: string | null;
  onRunNode: (nodeId: string) => void;
}

type SpecimenFilter = 'ALL' | 'PASS' | 'ATTENTION';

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

function statusPill(status?: TestingItemStatus | TestingCheckStatus) {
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

function boxBorderTone(status?: TestingItemStatus, selected?: boolean, running?: boolean) {
  if (selected) {
    return 'border-blue-600 bg-blue-50/70 ring-2 ring-blue-200';
  }
  if (running) {
    return 'border-blue-300 bg-blue-50/40';
  }
  if (status === 'PASS') return 'border-emerald-200 bg-emerald-50/30 hover:border-emerald-300';
  if (status === 'WARN') return 'border-amber-200 bg-amber-50/30 hover:border-amber-300';
  if (status === 'FAIL' || status === 'ERROR') return 'border-rose-300 bg-rose-50/40 hover:border-rose-400';
  return 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/70';
}

export const ServiceTreeAndFlowPanel: React.FC<ServiceTreeAndFlowPanelProps> = ({
  service,
  nodeResults,
  runningTargetId,
  runError,
  onRunNode,
}) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string>(service.id);
  const [specimenFilter, setSpecimenFilter] = useState<SpecimenFilter>('ALL');

  // Reset selection to the first leaf or service root whenever switching service
  useEffect(() => {
    const firstLeaf = service.branches[0]?.children[0]?.id || service.id;
    setSelectedNodeId(firstLeaf);
    setSpecimenFilter('ALL');
  }, [service]);

  const selectedMeta = useMemo(() => {
    if (selectedNodeId === service.id) {
      return {
        kind: 'service' as const,
        id: service.id,
        name: `${service.name} (${service.port})`,
        summary: service.summary,
        filePath: '',
        buttonLabel: 'Test cả Service',
      };
    }
    for (const br of service.branches) {
      if (br.id === selectedNodeId) {
        return {
          kind: 'branch' as const,
          id: br.id,
          name: br.name,
          summary: br.summary,
          filePath: '',
          buttonLabel: 'Test nhánh này',
        };
      }
      for (const leaf of br.children) {
        if (leaf.id === selectedNodeId) {
          return {
            kind: 'leaf' as const,
            id: leaf.id,
            name: leaf.name,
            summary: leaf.summary,
            filePath: leaf.filePath,
            buttonLabel: 'Chạy Test ô này',
          };
        }
      }
    }
    return {
      kind: 'service' as const,
      id: service.id,
      name: `${service.name} (${service.port})`,
      summary: service.summary,
      filePath: '',
      buttonLabel: 'Test cả Service',
    };
  }, [service, selectedNodeId]);

  const selectedResult = nodeResults[selectedMeta.id];
  const flowResult = nodeResults[service.flowId];
  const isBusy = Boolean(runningTargetId);

  const visibleSpecimens = useMemo(() => {
    const list = selectedResult?.specimens || [];
    if (specimenFilter === 'PASS') return list.filter((s) => s.status === 'PASS');
    if (specimenFilter === 'ATTENTION') return list.filter((s) => s.status !== 'PASS');
    return list;
  }, [selectedResult, specimenFilter]);

  const isNodeRunning = (id: string) => {
    if (!runningTargetId) return false;
    if (runningTargetId === id || runningTargetId === service.id) return true;
    const br = service.branches.find((b) => b.id === runningTargetId);
    return Boolean(br && br.children.some((c) => c.id === id));
  };

  return (
    <div className="p-5 sm:p-6 space-y-6">
      {/* Compact Top Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold font-mono text-slate-950">
              {service.name} <span className="text-slate-500 font-normal">{service.port}</span>
            </h2>
            {statusPill(nodeResults[service.id]?.status)}
          </div>
          <p className="text-[13.5px] text-slate-600 mt-0.5">{service.shortLabel}</p>
        </div>

        <button
          type="button"
          onClick={() => onRunNode(service.id)}
          disabled={isBusy}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-[13.5px] font-semibold shadow-sm cursor-pointer"
        >
          {runningTargetId === service.id ? (
            <RefreshCw className="w-4 h-4 animate-spin" />
          ) : (
            <Play className="w-4 h-4" />
          )}
          Test toàn bộ Service
        </button>
      </div>

      {runError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">
          {runError}
        </div>
      )}

      {/* ================================================================= */}
      {/* SECTION 1: VISUAL COMPONENT TREE + RIGHT INSPECTOR                */}
      {/* ================================================================= */}
      <section className="space-y-3">
        <div className="flex items-center gap-2 text-[14.5px] font-bold text-slate-900">
          <FolderTree className="w-4 h-4 text-blue-600" />
          <span>1. Sơ đồ Cây Thành phần (Bấm vào từng ô để xem và chạy test)</span>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          {/* LEFT: Visual Tree Diagram */}
          <div className="xl:col-span-7 rounded-2xl border border-slate-200 bg-slate-50/60 p-4 sm:p-5 overflow-x-auto">
            {/* Root Node */}
            <button
              type="button"
              onClick={() => setSelectedNodeId(service.id)}
              className={`inline-flex items-center gap-2.5 px-3.5 py-2 rounded-xl border text-left transition-all cursor-pointer ${boxBorderTone(
                nodeResults[service.id]?.status,
                selectedNodeId === service.id,
                runningTargetId === service.id
              )}`}
            >
              {statusDot(nodeResults[service.id]?.status, runningTargetId === service.id)}
              <span className="font-mono text-[13.5px] font-bold text-slate-900">{service.name}</span>
              <span className="font-mono text-[12px] text-slate-500">{service.port}</span>
            </button>

            {/* Tree Spine -> Branches -> Leaves */}
            <div className="ml-4 pl-5 border-l-2 border-slate-300 mt-3 space-y-4">
              {service.branches.map((branch: TreeBranchSpec) => {
                const brStatus = nodeResults[branch.id]?.status;
                const brRunning = isNodeRunning(branch.id);
                return (
                  <div key={branch.id} className="relative">
                    {/* Horizontal Tree Connector */}
                    <span
                      aria-hidden="true"
                      className="absolute -left-5 top-4 w-5 border-t-2 border-slate-300"
                    />

                    {/* Module Branch Box */}
                    <button
                      type="button"
                      onClick={() => setSelectedNodeId(branch.id)}
                      className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border text-left transition-all cursor-pointer ${boxBorderTone(
                        brStatus,
                        selectedNodeId === branch.id,
                        brRunning
                      )}`}
                    >
                      {statusDot(brStatus, brRunning)}
                      <span className="font-mono text-[13px] font-bold text-slate-900">{branch.name}</span>
                      <span className="text-[12px] text-slate-500">• {branch.shortLabel}</span>
                    </button>

                    {/* Leaves */}
                    <div className="ml-4 pl-4 border-l-2 border-slate-200 mt-2.5 space-y-2">
                      {branch.children.map((leaf: TreeLeafSpec) => {
                        const lfStatus = nodeResults[leaf.id]?.status;
                        const lfRunning = isNodeRunning(leaf.id);
                        return (
                          <div key={leaf.id} className="relative">
                            <span
                              aria-hidden="true"
                              className="absolute -left-4 top-4 w-4 border-t-2 border-slate-200"
                            />
                            <button
                              type="button"
                              onClick={() => setSelectedNodeId(leaf.id)}
                              className={`w-full sm:w-auto min-w-[260px] flex items-center justify-between gap-3 px-3 py-2 rounded-lg border text-left transition-all cursor-pointer ${boxBorderTone(
                                lfStatus,
                                selectedNodeId === leaf.id,
                                lfRunning
                              )}`}
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                {statusDot(lfStatus, lfRunning)}
                                <span className="font-mono text-[12.5px] font-semibold text-slate-900 truncate">
                                  {leaf.name}
                                </span>
                              </div>
                              <span className="text-[12px] text-slate-500 truncate">{leaf.shortLabel}</span>
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* RIGHT: Compact Node Inspector & Live Test Runner */}
          <div className="xl:col-span-5 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 space-y-4 xl:sticky xl:top-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <h3 className="font-mono text-[15px] font-bold text-slate-950 truncate">
                  {selectedMeta.name}
                </h3>
                {selectedMeta.filePath && (
                  <p className="font-mono text-[11.5px] text-slate-400 truncate mt-0.5">
                    {selectedMeta.filePath}
                  </p>
                )}
              </div>
              {statusPill(selectedResult?.status)}
            </div>

            <p className="text-[13.5px] text-slate-700 leading-relaxed">{selectedMeta.summary}</p>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <button
                type="button"
                onClick={() => onRunNode(selectedMeta.id)}
                disabled={isBusy}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-[13px] font-semibold cursor-pointer"
              >
                {runningTargetId === selectedMeta.id ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Play className="w-3.5 h-3.5" />
                )}
                {selectedMeta.buttonLabel}
              </button>

              {selectedResult && (
                <span className="text-[12px] font-mono text-slate-500">
                  {selectedResult.summary} • {selectedResult.duration_ms.toFixed(0)} ms
                </span>
              )}
            </div>

            {selectedResult && selectedResult.specimens.length > 0 && (
              <div className="space-y-2.5 pt-2 border-t border-slate-100">
                {selectedResult.specimens.length > 3 && (
                  <div className="inline-flex items-center gap-1 rounded-lg bg-slate-100 p-0.5 text-[11.5px]">
                    {(
                      [
                        { id: 'ALL' as SpecimenFilter, label: `Tất cả (${selectedResult.specimens.length})` },
                        {
                          id: 'PASS' as SpecimenFilter,
                          label: `Đạt (${selectedResult.specimens.filter((s) => s.status === 'PASS').length})`,
                        },
                        {
                          id: 'ATTENTION' as SpecimenFilter,
                          label: `Lỗi/Cảnh báo (${selectedResult.specimens.filter((s) => s.status !== 'PASS').length})`,
                        },
                      ]
                    ).map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        onClick={() => setSpecimenFilter(t.id)}
                        className={`px-2 py-0.5 rounded font-medium cursor-pointer ${
                          specimenFilter === t.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'
                        }`}
                      >
                        {t.label}
                      </button>
                    ))}
                  </div>
                )}

                <div className="max-h-[340px] overflow-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead className="sticky top-0 bg-slate-100 border-b border-slate-200 text-slate-600 font-semibold">
                      <tr>
                        <th className="py-2 px-2.5">Đầu vào</th>
                        <th className="py-2 px-2.5">Kỳ vọng</th>
                        <th className="py-2 px-2.5">Thực tế</th>
                        <th className="py-2 px-2.5 text-right">KQ</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {visibleSpecimens.map((sp) => (
                        <tr
                          key={sp.id}
                          className={
                            sp.status === 'FAIL'
                              ? 'bg-rose-50/50'
                              : sp.status === 'WARN'
                                ? 'bg-amber-50/40'
                                : ''
                          }
                        >
                          <td className="py-2 px-2.5 align-top text-slate-800 break-words">
                            <div className="font-semibold text-slate-900">{sp.label || sp.id}</div>
                            <div className="text-[11px] text-slate-500">{sp.input_data}</div>
                          </td>
                          <td className="py-2 px-2.5 align-top text-slate-600 break-words">{sp.expected}</td>
                          <td className="py-2 px-2.5 align-top font-mono text-[11.5px] text-slate-800 break-words">
                            {sp.observed}
                          </td>
                          <td className="py-2 px-2.5 align-top text-right whitespace-nowrap">
                            {statusDot(sp.status)}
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
      </section>

      {/* ================================================================= */}
      {/* SECTION 2: INTERNAL SERVICE PIPELINE FLOW                         */}
      {/* ================================================================= */}
      <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <GitMerge className="w-4 h-4 text-indigo-600" />
            <h3 className="text-[14.5px] font-bold text-slate-900">2. {service.flowTitle}</h3>
            {flowResult && statusPill(flowResult.status)}
          </div>

          <button
            type="button"
            onClick={() => onRunNode(service.flowId)}
            disabled={isBusy}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-[13px] font-semibold cursor-pointer"
          >
            {runningTargetId === service.flowId || runningTargetId === service.id ? (
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5" />
            )}
            Test Luồng Nội bộ
          </button>
        </div>

        {/* Visual Horizontal Step Chain */}
        <div className="flex flex-wrap items-center gap-2 bg-slate-50/70 rounded-xl border border-slate-200 p-3.5">
          {service.flowSteps.map((step, idx) => {
            const stepRes = flowResult?.flow_steps?.[idx];
            const stepTone = !stepRes
              ? 'border-slate-200 bg-white'
              : stepRes.status === 'PASS'
                ? 'border-emerald-200 bg-emerald-50/50'
                : 'border-rose-300 bg-rose-50/50';
            return (
              <React.Fragment key={step.id}>
                <div className={`rounded-xl border px-3 py-2 min-w-[165px] flex-1 ${stepTone}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[12.5px] font-bold text-slate-900">{step.name}</span>
                    {statusDot(stepRes?.status, runningTargetId === service.flowId || runningTargetId === service.id)}
                  </div>
                  <div className="text-[12px] text-slate-500 mt-0.5">{step.shortLabel}</div>
                </div>
                {idx < service.flowSteps.length - 1 && (
                  <ArrowRight className="w-4 h-4 text-slate-400 shrink-0 hidden sm:block" />
                )}
              </React.Fragment>
            );
          })}
        </div>

        {/* Step-by-Step Trace Table after running */}
        {flowResult && flowResult.flow_steps.length > 0 && (
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full text-left border-collapse text-[12.5px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="py-2 px-3 w-[22%]">Bước</th>
                  <th className="py-2 px-3 w-[34%]">Dữ liệu vào</th>
                  <th className="py-2 px-3 w-[36%]">Dữ liệu ra thực tế</th>
                  <th className="py-2 px-3 w-[8%] text-right">KQ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {flowResult.flow_steps.map((st) => (
                  <tr key={st.step_id}>
                    <td className="py-2 px-3 font-mono font-semibold text-slate-900">{st.title}</td>
                    <td className="py-2 px-3 text-slate-600 break-words">{st.input_summary}</td>
                    <td className="py-2 px-3 font-mono text-[12px] text-slate-800 break-words">
                      {st.output_summary}
                    </td>
                    <td className="py-2 px-3 text-right">{statusDot(st.status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
