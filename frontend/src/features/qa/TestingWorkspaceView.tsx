import React, { useEffect, useMemo, useState } from 'react';
import {
  Cpu,
  Database,
  FileText,
  GitBranch,
  Layers,
  PanelLeftClose,
  PanelLeftOpen,
  Server,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import { apiClient } from '../../lib/api-client';
import { TestingItemStatus, TreeNodeCheckResult, TreeRunResponse } from '../../types';
import { SERVICE_TREES } from './testing/service-trees-meta';
import { LiveFaultFlowPanel } from './testing/LiveFaultFlowPanel';
import { ServiceTreeAndFlowPanel } from './testing/ServiceTreeAndFlowPanel';
import { SystemFlowPanel } from './testing/SystemFlowPanel';

function renderItemIcon(id: string) {
  switch (id) {
    case 'svc:gateway':
      return <ShieldCheck className="w-4 h-4" />;
    case 'svc:conversation':
      return <Layers className="w-4 h-4" />;
    case 'svc:intent':
      return <Cpu className="w-4 h-4" />;
    case 'svc:rag':
      return <Database className="w-4 h-4" />;
    case 'svc:document':
      return <FileText className="w-4 h-4" />;
    case 'svc:telemetry':
      return <Server className="w-4 h-4" />;
    default:
      return <GitBranch className="w-4 h-4" />;
  }
}

function statusDotClass(status?: TestingItemStatus): string {
  if (!status) return 'bg-slate-300';
  if (status === 'PASS') return 'bg-emerald-500';
  if (status === 'WARN' || status === 'PENDING') return 'bg-amber-400';
  return 'bg-rose-500';
}

export const TestingWorkspaceView: React.FC = () => {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [selectedId, setSelectedId] = useState<string>('svc:conversation');
  const [nodeResults, setNodeResults] = useState<Record<string, TreeNodeCheckResult>>({});
  const [runningTargetId, setRunningTargetId] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [activeFaultCount, setActiveFaultCount] = useState<number>(0);

  useEffect(() => {
    apiClient
      .getRuntimeFaults()
      .then((res) => setActiveFaultCount((res?.active_faults || []).length))
      .catch(() => {});
  }, []);

  const selectedService = useMemo(
    () => SERVICE_TREES.find((s) => s.id === selectedId) || null,
    [selectedId]
  );

  const handleRunNode = async (targetId: string) => {
    setRunningTargetId(targetId);
    setRunError(null);
    try {
      const res: TreeRunResponse = await apiClient.runTestingNode(targetId);
      if (res.error) {
        setRunError(res.error);
        return;
      }
      setNodeResults((prev) => ({ ...prev, ...(res.node_results || {}) }));
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Không kết nối được Gateway /api/v1/copilot/testing/run';
      setRunError(
        msg.includes('(404)')
          ? `${msg} — Hãy khởi động lại Gateway (:8000) để nạp API kiểm thử mới.`
          : msg
      );
    } finally {
      setRunningTargetId(null);
    }
  };

  return (
    <div className="flex flex-col lg:flex-row min-h-[calc(100vh-5.5rem)] rounded-2xl overflow-hidden border border-slate-200/80 bg-[#f0f2f5]">
      {/* LEFT SIDEBAR: 6 Services + System Flow */}
      <aside
        className={`bg-white border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col shrink-0 transition-all duration-200 ${
          sidebarCollapsed ? 'lg:w-[74px]' : 'w-full lg:w-[270px]'
        }`}
      >
        <div className="px-4 py-3.5 border-b border-slate-100 flex items-center justify-between gap-2">
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <h2 className="text-[16px] font-bold text-slate-900 truncate">Kiểm thử Service</h2>
              <p className="text-[12px] text-slate-500 truncate">Cây thành phần & Luồng</p>
            </div>
          )}
          <button
            type="button"
            onClick={() => setSidebarCollapsed((v) => !v)}
            aria-label={sidebarCollapsed ? 'Mở rộng thanh danh mục' : 'Thu gọn thanh danh mục'}
            title={sidebarCollapsed ? 'Mở rộng thanh danh mục' : 'Thu gọn thanh danh mục'}
            className="w-8 h-8 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-600 flex items-center justify-center shrink-0 cursor-pointer"
          >
            {sidebarCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>
        </div>

        <nav className="p-2.5 space-y-1">
          {SERVICE_TREES.map((svc) => {
            const active = selectedId === svc.id;
            const st = nodeResults[svc.id]?.status;
            return (
              <button
                key={svc.id}
                type="button"
                onClick={() => {
                  setSelectedId(svc.id);
                  setRunError(null);
                }}
                title={`${svc.name} (${svc.port})`}
                className={`w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
                  active
                    ? 'bg-blue-600 text-white font-semibold shadow-sm'
                    : 'text-slate-700 hover:bg-slate-100 font-medium'
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <span className={`shrink-0 ${active ? 'text-white' : 'text-slate-500'}`}>
                    {renderItemIcon(svc.id)}
                  </span>
                  {!sidebarCollapsed && (
                    <div className="min-w-0">
                      <div className="font-mono text-[13px] truncate">{svc.name}</div>
                      <div className={`text-[11px] font-mono ${active ? 'text-blue-100' : 'text-slate-400'}`}>
                        {svc.port}
                      </div>
                    </div>
                  )}
                </div>
                {!sidebarCollapsed && (
                  <span
                    className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                      runningTargetId === svc.id ? 'bg-blue-300 animate-pulse' : statusDotClass(st)
                    }`}
                  />
                )}
              </button>
            );
          })}

          <div className="my-2 border-t border-slate-100" />

          <button
            type="button"
            onClick={() => {
              setSelectedId('sys:all');
              setRunError(null);
            }}
            title="Luồng Liên kết Toàn Hệ thống"
            className={`w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
              selectedId === 'sys:all'
                ? 'bg-blue-600 text-white font-semibold shadow-sm'
                : 'text-slate-800 hover:bg-slate-100 font-semibold'
            }`}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className={`shrink-0 ${selectedId === 'sys:all' ? 'text-white' : 'text-blue-600'}`}>
                {renderItemIcon('sys:all')}
              </span>
              {!sidebarCollapsed && <span className="text-[13px] truncate">Luồng Toàn Hệ thống</span>}
            </div>
            {!sidebarCollapsed && (
              <span
                className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                  runningTargetId === 'sys:all'
                    ? 'bg-blue-300 animate-pulse'
                    : statusDotClass(nodeResults['sys:all']?.status)
                }`}
              />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setSelectedId('ops:faults');
              setRunError(null);
            }}
            title="Mô phỏng Sự cố Thật & Sơ đồ Fallback"
            className={`w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
              selectedId === 'ops:faults'
                ? 'bg-blue-600 text-white font-semibold shadow-sm'
                : 'text-slate-800 hover:bg-slate-100 font-semibold'
            }`}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className={`shrink-0 ${selectedId === 'ops:faults' ? 'text-white' : 'text-amber-600'}`}>
                <Zap className="w-4 h-4" />
              </span>
              {!sidebarCollapsed && <span className="text-[13px] truncate">Mô phỏng Sự cố Thật</span>}
            </div>
            {!sidebarCollapsed && (
              <span
                className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                  activeFaultCount > 0 ? 'bg-amber-500 animate-pulse' : 'bg-emerald-500'
                }`}
              />
            )}
          </button>
        </nav>
      </aside>

      {/* RIGHT CONTENT */}
      <main className="flex-1 min-w-0 bg-[#f0f2f5] p-4 sm:p-5 flex flex-col">
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-[0_1px_3px_rgba(0,0,0,0.08)] flex-1">
          {selectedId === 'ops:faults' ? (
            <LiveFaultFlowPanel onFaultCountChange={setActiveFaultCount} />
          ) : selectedService ? (
            <ServiceTreeAndFlowPanel
              service={selectedService}
              nodeResults={nodeResults}
              runningTargetId={runningTargetId}
              runError={runError}
              onRunNode={handleRunNode}
            />
          ) : (
            <SystemFlowPanel
              nodeResults={nodeResults}
              runningTargetId={runningTargetId}
              runError={runError}
              onRunNode={handleRunNode}
            />
          )}
        </div>
      </main>
    </div>
  );
};
