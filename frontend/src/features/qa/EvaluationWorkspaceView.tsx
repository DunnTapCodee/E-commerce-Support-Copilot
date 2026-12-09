import React, { useCallback, useEffect, useState } from 'react';
import {
  Award,
  Database,
  Home,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
} from 'lucide-react';
import { apiClient } from '../../lib/api-client';
import { E2eEvaluationPanel } from './evaluation/E2eEvaluationPanel';
import { EvaluationOverviewPanel } from './evaluation/EvaluationOverviewPanel';
import { NluEvaluationPanel } from './evaluation/NluEvaluationPanel';
import { RagEvaluationPanel } from './evaluation/RagEvaluationPanel';

type EvalSectionId = 'overview' | 'eval:nlu' | 'eval:rag' | 'eval:e2e';

const NAV_ITEMS: Array<{
  id: EvalSectionId;
  title: string;
  subtitle: string;
}> = [
  { id: 'overview', title: 'Tổng quan', subtitle: '3 mảng & Ngưỡng đạt' },
  { id: 'eval:nlu', title: 'Phân loại Ý định', subtitle: 'intent_service • 100/790 mẫu' },
  { id: 'eval:rag', title: 'Truy xuất Chính sách', subtitle: 'rag_service • 70 câu' },
  { id: 'eval:e2e', title: 'Toàn Hệ thống', subtitle: '7 services • 100 kịch bản' },
];

function renderNavIcon(id: EvalSectionId) {
  switch (id) {
    case 'overview':
      return <Home className="w-4 h-4" />;
    case 'eval:nlu':
      return <Sparkles className="w-4 h-4" />;
    case 'eval:rag':
      return <Database className="w-4 h-4" />;
    case 'eval:e2e':
      return <Award className="w-4 h-4" />;
  }
}

export const EvaluationWorkspaceView: React.FC = () => {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [selectedId, setSelectedId] = useState<EvalSectionId>('overview');

  const [nluDataset, setNluDataset] = useState<'human_100' | 'synthetic_790'>('human_100');
  const [tier1Data, setTier1Data] = useState<any>(null);
  const [tier1Loading, setTier1Loading] = useState(true);
  const [tier1Running, setTier1Running] = useState(false);
  const [tier1Error, setTier1Error] = useState<string | null>(null);

  const [e2eData, setE2eData] = useState<any>(null);
  const [e2eLoading, setE2eLoading] = useState(true);
  const [e2eRunning, setE2eRunning] = useState(false);
  const [e2eError, setE2eError] = useState<string | null>(null);

  const loadTier1 = useCallback(async () => {
    setTier1Loading(true);
    setTier1Error(null);
    try {
      const payload = await apiClient.getTier1Evaluation(nluDataset);
      setTier1Data(payload);
    } catch (err) {
      setTier1Error(err instanceof Error ? err.message : 'Không tải được dữ liệu /evaluation/tier1');
    } finally {
      setTier1Loading(false);
    }
  }, [nluDataset]);

  const handleRunTier1 = async () => {
    setTier1Running(true);
    setTier1Error(null);
    try {
      const payload = await apiClient.runTier1Evaluation(nluDataset);
      setTier1Data(payload);
    } catch (err) {
      setTier1Error(err instanceof Error ? err.message : 'Không chạy được /evaluation/tier1/run');
    } finally {
      setTier1Running(false);
    }
  };

  const loadE2e = useCallback(async () => {
    setE2eLoading(true);
    setE2eError(null);
    try {
      const payload = await apiClient.getE2eEvaluation();
      setE2eData(payload);
    } catch (err) {
      setE2eError(err instanceof Error ? err.message : 'Chưa tải được dữ liệu E2E benchmark');
    } finally {
      setE2eLoading(false);
    }
  }, []);

  const handleRunE2e = async () => {
    setE2eRunning(true);
    setE2eError(null);
    try {
      const payload = await apiClient.runE2eEvaluation();
      setE2eData(payload);
    } catch (err) {
      setE2eError(err instanceof Error ? err.message : 'Lỗi khi chạy lại 100 kịch bản E2E');
    } finally {
      setE2eRunning(false);
    }
  };

  useEffect(() => {
    loadTier1();
  }, [loadTier1]);

  useEffect(() => {
    loadE2e();
  }, [loadE2e]);

  const getDotClass = (id: EvalSectionId): string => {
    if (id === 'eval:e2e') {
      if (e2eRunning || e2eLoading) return 'bg-blue-300 animate-pulse';
      if (!e2eData) return 'bg-slate-300';
      return Number(e2eData?.metrics?.strict_usable_pass_pct ?? 0) >= 70 ? 'bg-emerald-500' : 'bg-amber-400';
    }
    if (tier1Running || tier1Loading) return 'bg-blue-300 animate-pulse';
    if (!tier1Data) return 'bg-slate-300';
    if (id === 'overview') {
      const warns = Number(tier1Data?.overview?.gates_warn ?? 0);
      const fails = Number(tier1Data?.overview?.gates_failed ?? 0);
      return fails > 0 || warns > 0 ? 'bg-amber-400' : 'bg-emerald-500';
    }
    if (id === 'eval:nlu') {
      const mlF1 = Number(tier1Data?.e01?.ml?.macro_f1 ?? 0);
      const llmP95 = Number(tier1Data?.e07?.llm?.latency_p95_ms ?? 0);
      return mlF1 < 82 || llmP95 > 1500 ? 'bg-amber-400' : 'bg-emerald-500';
    }
    const leak = Number(tier1Data?.e05?.production_bm25?.expired_superseded_leak_rate_pct ?? 0);
    const p95 = Number(tier1Data?.e05?.production_bm25?.latency_p95_ms ?? 0);
    return leak === 0 && p95 < 15 ? 'bg-emerald-500' : 'bg-rose-500';
  };

  return (
    <div className="flex flex-col lg:flex-row min-h-[calc(100vh-5.5rem)] rounded-2xl overflow-hidden border border-slate-200/80 bg-[#f0f2f5]">
      {/* LEFT SIDEBAR: 4 Flat Items */}
      <aside
        className={`bg-white border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col shrink-0 transition-all duration-200 ${
          sidebarCollapsed ? 'lg:w-[74px]' : 'w-full lg:w-[270px]'
        }`}
      >
        <div className="px-4 py-3.5 border-b border-slate-100 flex items-center justify-between gap-2">
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <h2 className="text-[16px] font-bold text-slate-900 truncate">Đánh giá Hệ thống</h2>
              <p className="text-[12px] text-slate-500 truncate">NLU • RAG • End-to-End</p>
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
          {NAV_ITEMS.map((item, idx) => {
            const active = selectedId === item.id;
            return (
              <React.Fragment key={item.id}>
                {idx === 1 && <div className="my-2 border-t border-slate-100" />}
                <button
                  type="button"
                  onClick={() => setSelectedId(item.id)}
                  title={`${item.title} — ${item.subtitle}`}
                  className={`w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
                    active
                      ? 'bg-blue-600 text-white font-semibold shadow-sm'
                      : 'text-slate-700 hover:bg-slate-100 font-medium'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className={`shrink-0 ${active ? 'text-white' : 'text-slate-500'}`}>
                      {renderNavIcon(item.id)}
                    </span>
                    {!sidebarCollapsed && (
                      <div className="min-w-0">
                        <div className="text-[13px] truncate">{item.title}</div>
                        <div className={`text-[11px] truncate ${active ? 'text-blue-100' : 'text-slate-400'}`}>
                          {item.subtitle}
                        </div>
                      </div>
                    )}
                  </div>
                  {!sidebarCollapsed && (
                    <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${getDotClass(item.id)}`} />
                  )}
                </button>
              </React.Fragment>
            );
          })}
        </nav>
      </aside>

      {/* RIGHT CONTENT */}
      <main className="flex-1 min-w-0 bg-[#f0f2f5] p-4 sm:p-5 flex flex-col">
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-[0_1px_3px_rgba(0,0,0,0.08)] flex-1">
          {selectedId === 'overview' && (
            <EvaluationOverviewPanel
              nluDataset={nluDataset}
              onChangeNluDataset={setNluDataset}
              tier1Data={tier1Data}
              tier1Loading={tier1Loading}
              tier1Running={tier1Running}
              tier1Error={tier1Error}
              onRunTier1={handleRunTier1}
              onReloadTier1={loadTier1}
              e2eData={e2eData}
              e2eLoading={e2eLoading}
              e2eError={e2eError}
              onSelectSection={(id) => setSelectedId(id)}
            />
          )}

          {selectedId === 'eval:nlu' && (
            <NluEvaluationPanel
              nluDataset={nluDataset}
              onChangeNluDataset={setNluDataset}
              data={tier1Data}
              loading={tier1Loading}
              running={tier1Running}
              error={tier1Error}
              onRunLive={handleRunTier1}
              onRetry={loadTier1}
            />
          )}

          {selectedId === 'eval:rag' && (
            <RagEvaluationPanel
              data={tier1Data}
              loading={tier1Loading}
              running={tier1Running}
              error={tier1Error}
              onRunLive={handleRunTier1}
              onRetry={loadTier1}
            />
          )}

          {selectedId === 'eval:e2e' && (
            <E2eEvaluationPanel
              data={e2eData}
              loading={e2eLoading}
              running={e2eRunning}
              error={e2eError}
              onRunLive={handleRunE2e}
              onRetry={loadE2e}
            />
          )}
        </div>
      </main>
    </div>
  );
};
