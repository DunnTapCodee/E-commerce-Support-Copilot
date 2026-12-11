import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Database,
  Download,
  Eye,
  GitBranch,
  History,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
  X,
} from 'lucide-react';
import { apiClient } from '../../lib/api-client';
import { paginateItems } from '../../lib/chat-helpers';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { formatSystemTimeWithSeconds } from '../../lib/time';
import { DelayNotificationRecord, IncidentClusterSummary } from '../../types';

type TelemetryTabId = 'traffic' | 'health_drift' | 'continual_csv' | 'versioning' | 'operations';
type RecordStatusFilter = 'ALL' | 'APPROVED' | 'EDITED_OTHER' | 'PENDING' | 'GUARDRAIL_BLOCKED';

const PAGE_SIZE_OPTIONS = [5, 10, 20];

export const TelemetryDashboardView: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TelemetryTabId>('traffic');

  const [stats, setStats] = useState<any>(null);
  const [liveScan, setLiveScan] = useState<any>(null);
  const [healthGate, setHealthGate] = useState<any>(null);
  const [csvLive, setCsvLive] = useState<any>(null);
  const [csvDatasetView, setCsvDatasetView] = useState<'correct' | 'incorrect'>('correct');
  const [releases, setReleases] = useState<any>(null);
  const [clusters, setClusters] = useState<IncidentClusterSummary[]>([]);
  const [delayNotifications, setDelayNotifications] = useState<DelayNotificationRecord[]>([]);

  const [isLoading, setIsLoading] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState<any | null>(null);
  const [savingFbId, setSavingFbId] = useState<string | null>(null);

  // Pagination & Filter state for Recent Audit Logs (Tab 1)
  const [recordFilter, setRecordFilter] = useState<RecordStatusFilter>('ALL');
  const [recordsPageSize, setRecordsPageSize] = useState<number>(10);
  const [recordsPage, setRecordsPage] = useState<number>(1);

  // Pagination state for Continual Learning CSV (Tab 3)
  const [csvPageSize, setCsvPageSize] = useState<number>(10);
  const [csvPage, setCsvPage] = useState<number>(1);

  // Pagination state for Operations tables (Tab 5)
  const [delayPageSize, setDelayPageSize] = useState<number>(5);
  const [delayPage, setDelayPage] = useState<number>(1);
  const [clusterPageSize, setClusterPageSize] = useState<number>(5);
  const [clusterPage, setClusterPage] = useState<number>(1);

  // Ops tab feedback
  const [opsMessage, setOpsMessage] = useState<string | null>(null);
  const [isRunningOps, setIsRunningOps] = useState(false);

  // Versioning state
  const [verIntentBackend, setVerIntentBackend] = useState<'llm' | 'ml'>('llm');
  const [verRagMethod, setVerRagMethod] = useState<'bm25' | 'tfidf'>('bm25');
  const [verThreshold, setVerThreshold] = useState<string>('0.60');
  const [verNote, setVerNote] = useState<string>('');
  const [verRollbackReason, setVerRollbackReason] = useState<string>('Khôi phục về bản ổn định');
  const [verBusy, setVerBusy] = useState<boolean>(false);
  const [verMessage, setVerMessage] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const fetchAllMonitoring = useCallback(async () => {
    setIsLoading(true);
    try {
      const [statsRes, scanRes, hgRes, csvRes, relRes, clusterRes, delayRes] = await Promise.allSettled([
        apiClient.getStats(),
        apiClient.runLiveOpsScan(),
        apiClient.getReleaseHealthGate(100),
        apiClient.getContinualLearningLive(200),
        apiClient.listReleaseSnapshots(),
        apiClient.getIncidentClusters(24, 2),
        apiClient.listDelayNotifications(),
      ]);

      if (statsRes.status === 'fulfilled') setStats(statsRes.value);
      if (scanRes.status === 'fulfilled') setLiveScan(scanRes.value);
      if (hgRes.status === 'fulfilled') setHealthGate(hgRes.value);
      if (csvRes.status === 'fulfilled') setCsvLive(csvRes.value);
      if (relRes.status === 'fulfilled') setReleases(relRes.value);
      if (clusterRes.status === 'fulfilled') setClusters(clusterRes.value?.clusters || []);
      if (delayRes.status === 'fulfilled') setDelayNotifications(delayRes.value?.notifications || []);
    } catch (err) {
      console.error('Failed to sync monitoring data:', err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAllMonitoring();
    const timer = setInterval(fetchAllMonitoring, 3000);
    return () => clearInterval(timer);
  }, [fetchAllMonitoring]);

  const handleInlineIntentFeedback = async (
    interactionId: string,
    currentFb: string | null | undefined,
    next: 'LIKE' | 'DISLIKE'
  ) => {
    const target: 'LIKE' | 'DISLIKE' | null = currentFb === next ? null : next;
    setSavingFbId(interactionId);
    try {
      await apiClient.submitIntentFeedback(interactionId, target);
      await fetchAllMonitoring();
    } catch (err) {
      console.error('Intent feedback failed:', err);
    } finally {
      setSavingFbId(null);
    }
  };

  const handleSaveVersion = async () => {
    setVerBusy(true);
    setVerMessage(null);
    const parsedThreshold = Math.max(0.3, Math.min(0.95, Number(verThreshold) || 0.6));
    try {
      const snap = await apiClient.createReleaseSnapshot({
        notes: verNote.trim() || `Chụp cấu hình (${verIntentBackend.toUpperCase()} + ${verRagMethod.toUpperCase()})`,
        created_by: 'CS Admin',
        release_gate_status: 'VERIFIED_MANUAL',
        config: {
          intent_backend: verIntentBackend,
          retrieval_method: verRagMethod,
          intent_confidence_threshold: parsedThreshold,
        },
      });
      setVerNote('');
      setVerMessage({
        type: 'ok',
        text: `Đã lưu & kích hoạt phiên bản ${snap.version_id} (Policies: ${snap.assets?.policies_total ?? '—'}, CSV: ${snap.assets?.csv_rows ?? '—'} dòng).`,
      });
      await fetchAllMonitoring();
    } catch (err) {
      setVerMessage({
        type: 'err',
        text: err instanceof Error ? err.message : 'Không lưu được phiên bản mới',
      });
    } finally {
      setVerBusy(false);
    }
  };

  const handleRollbackVersion = async (targetVersionId: string) => {
    setVerBusy(true);
    setVerMessage(null);
    try {
      const res = await apiClient.rollbackReleaseSnapshot({
        target_version_id: targetVersionId,
        reason: verRollbackReason.trim() || 'Khôi phục về bản ổn định',
        performed_by: 'CS Admin',
      });
      setVerMessage({
        type: 'ok',
        text: `Đã khôi phục toàn bộ hệ thống về ${targetVersionId} (Policies: ${
          res?.restored_assets?.policies_restored ? 'OK' : '—'
        }, RAG Sync: ${res?.rag_synced ? 'OK' : '—'}, CSV: ${
          res?.restored_assets?.csv_restored ? 'OK' : '—'
        }).`,
      });
      await fetchAllMonitoring();
    } catch (err) {
      setVerMessage({
        type: 'err',
        text: err instanceof Error ? err.message : 'Khôi phục phiên bản thất bại',
      });
    } finally {
      setVerBusy(false);
    }
  };

  const handleScanOverdueOrders = async () => {
    setIsRunningOps(true);
    setOpsMessage(null);
    try {
      const res = await apiClient.scanProactiveDelay(undefined, 3);
      setDelayNotifications(res.notifications || []);
      setOpsMessage(
        `Đã quét ngày ${res.reference_date}: phát hiện ${res.total_overdue_matching} đơn trễ > 3 ngày (tạo mới ${res.newly_created_count} voucher 30k).`
      );
    } catch (err: any) {
      setOpsMessage(`Lỗi quét đơn trễ: ${err?.message || 'Thất bại'}`);
    } finally {
      setIsRunningOps(false);
    }
  };

  const handleDispatchPendingDelay = async () => {
    setIsRunningOps(true);
    setOpsMessage(null);
    try {
      const res = await apiClient.dispatchDelayNotifications(undefined, 'CS Staff');
      const listRes = await apiClient.listDelayNotifications();
      setDelayNotifications(listRes.notifications || []);
      setOpsMessage(`Đã duyệt gửi hàng loạt ${res.dispatched_count} thông báo xin lỗi + voucher 30k.`);
    } catch (err: any) {
      setOpsMessage(`Lỗi gửi hàng loạt: ${err?.message || 'Thất bại'}`);
    } finally {
      setIsRunningOps(false);
    }
  };

  const handleBroadcastCluster = async (cluster: IncidentClusterSummary) => {
    setIsRunningOps(true);
    setOpsMessage(null);
    try {
      await apiClient.broadcastIncident({
        cluster_id: cluster.cluster_id,
        issue_topic: cluster.issue_topic,
        message_text: cluster.suggested_broadcast,
        performed_by: 'CS Staff',
      });
      setOpsMessage(`Đã phát thông báo hàng loạt cho cụm '${cluster.issue_topic}' (${cluster.count} lượt).`);
    } catch (err: any) {
      setOpsMessage(`Lỗi phát thông báo cụm: ${err?.message || 'Thất bại'}`);
    } finally {
      setIsRunningOps(false);
    }
  };

  const telemetryCache = useMemo(() => {
    const svc = (liveScan?.services || []).find((s: any) => s.service === 'telemetry_service');
    return svc?.details?.cache || stats?.cache_stats || {};
  }, [liveScan, stats]);

  const filteredRecords = useMemo(() => {
    const raw: any[] = Array.isArray(stats?.recent_records) ? stats.recent_records : [];
    return raw.filter((r) => {
      if (recordFilter === 'ALL') return true;
      if (recordFilter === 'APPROVED') return r.human_action === 'APPROVE';
      if (recordFilter === 'PENDING') return !r.human_action;
      if (recordFilter === 'GUARDRAIL_BLOCKED') {
        return r.guardrail_action && r.guardrail_action !== 'PROCEED_TO_LLM';
      }
      if (recordFilter === 'EDITED_OTHER') {
        return Boolean(r.human_action && r.human_action !== 'APPROVE');
      }
      return true;
    });
  }, [stats?.recent_records, recordFilter]);

  const paginatedRecords = useMemo(
    () => paginateItems(filteredRecords, recordsPage, recordsPageSize),
    [filteredRecords, recordsPage, recordsPageSize]
  );

  const correctCsvData = csvLive?.correct || {
    total_rows: csvLive?.total_rows ?? 0,
    verified_rows: csvLive?.verified_rows ?? 0,
    rows: csvLive?.rows || [],
  };
  const incorrectCsvData = csvLive?.incorrect || {
    total_rows: 0,
    verified_rows: 0,
    rows: [],
  };
  const activeCsvRows: any[] =
    csvDatasetView === 'incorrect' ? incorrectCsvData.rows || [] : correctCsvData.rows || [];

  const paginatedCsvRows = useMemo(
    () => paginateItems(activeCsvRows, csvPage, csvPageSize),
    [activeCsvRows, csvPage, csvPageSize]
  );

  const paginatedDelays = useMemo(
    () => paginateItems(delayNotifications, delayPage, delayPageSize),
    [delayNotifications, delayPage, delayPageSize]
  );

  const paginatedClusters = useMemo(
    () => paginateItems(clusters, clusterPage, clusterPageSize),
    [clusters, clusterPage, clusterPageSize]
  );

  const renderPaginationFooter = (
    slice: { startIndex: number; endIndex: number; totalItems: number; page: number; totalPages: number },
    onPageChange: (nextPage: number) => void,
    unitLabel: string
  ) => (
    <div className="mt-3 pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
      <span>
        {slice.totalItems > 0
          ? `Hiển thị ${slice.startIndex}–${slice.endIndex} / ${slice.totalItems} ${unitLabel}`
          : `0 ${unitLabel}`}
      </span>
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          disabled={slice.page <= 1}
          onClick={() => onPageChange(Math.max(1, slice.page - 1))}
          className="px-2 py-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-semibold flex items-center gap-0.5 cursor-pointer disabled:cursor-not-allowed"
        >
          <ChevronLeft className="w-3 h-3" />
          <span>Trước</span>
        </button>
        <span className="font-semibold text-slate-700 px-1.5">
          Trang {slice.page} / {slice.totalPages}
        </span>
        <button
          type="button"
          disabled={slice.page >= slice.totalPages}
          onClick={() => onPageChange(Math.min(slice.totalPages, slice.page + 1))}
          className="px-2 py-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-semibold flex items-center gap-0.5 cursor-pointer disabled:cursor-not-allowed"
        >
          <span>Sau</span>
          <ChevronRight className="w-3 h-3" />
        </button>
      </div>
    </div>
  );

  const filterButtons: Array<{ id: RecordStatusFilter; label: string }> = [
    { id: 'ALL', label: 'Tất cả' },
    { id: 'APPROVED', label: 'Đã duyệt' },
    { id: 'EDITED_OTHER', label: 'Đã sửa / Khác' },
    { id: 'PENDING', label: 'Chờ duyệt' },
    { id: 'GUARDRAIL_BLOCKED', label: 'Chặn Guardrail' },
  ];

  const driftReport = healthGate?.drift_report || {};
  const rollbackAdv = healthGate?.rollback_advisory || {};
  const snapshotsList: any[] = releases?.snapshots || [];
  const activeSnap = snapshotsList.find((s) => s.version_id === releases?.active_version_id) || null;
  const pendingDelayCount = delayNotifications.filter((n) => n.status === 'PENDING_SEND').length;

  const totalCsvCount = (correctCsvData.total_rows ?? 0) + (incorrectCsvData.total_rows ?? 0);
  const tabs: Array<{ id: TelemetryTabId; label: string }> = [
    { id: 'traffic', label: 'Lưu lượng & Nhật ký' },
    { id: 'health_drift', label: 'Sức khỏe & Chất lượng AI' },
    { id: 'continual_csv', label: `Dữ liệu Học liên tục (${totalCsvCount})` },
    { id: 'versioning', label: 'Phiên bản & Khôi phục' },
    { id: 'operations', label: `Đơn trễ & Sự vụ${pendingDelayCount > 0 ? ` (${pendingDelayCount})` : ''}` },
  ];

  return (
    <div className="space-y-5">
      {/* Header Bar (Spotlight Tour target: telemetry-header-section) */}
      <div
        data-tour="telemetry-header-section"
        className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white/80 p-3 border border-slate-200/80"
      >
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-bold text-slate-800">Giám sát &amp; Vận hành Hệ thống (Monitoring)</h2>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              Auto-sync 3s
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Theo dõi truy vấn, chất lượng AI, dữ liệu học liên tục (CSV), phiên bản khôi phục và sự vụ vận hành.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchAllMonitoring}
          disabled={isLoading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 rounded-xl text-xs font-semibold cursor-pointer shadow-2xs"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          <span>Làm mới</span>
        </button>
      </div>

      {/* 5 Concise Top KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3.5">
        <Card className="!p-4">
          <span className="text-xs text-slate-500">Tổng số truy vấn</span>
          <p className="text-2xl font-bold text-slate-900 mt-1 tabular-nums">
            {stats?.total_interactions ?? stats?.total_queries ?? 0}
          </p>
        </Card>
        <Card className="!p-4">
          <span className="text-xs text-slate-500">Tỷ lệ duyệt nháp</span>
          <p className="text-2xl font-bold text-emerald-600 mt-1 tabular-nums">
            {Math.round((stats?.auto_approved_rate || 0) * 100)}%
          </p>
        </Card>
        <Card className="!p-4">
          <span className="text-xs text-slate-500">Can thiệp Guardrail</span>
          <p className="text-2xl font-bold text-amber-600 mt-1 tabular-nums">
            {Math.round(stats?.safety_block_rate ?? (stats?.escalation_rate || 0) * 100)}%
          </p>
        </Card>
        <Card className="!p-4">
          <span className="text-xs text-slate-500">Độ trễ trung bình</span>
          <p className="text-2xl font-bold text-blue-600 mt-1 tabular-nums">
            {Math.round(stats?.average_latency_ms || stats?.avg_latency_ms || 0)} ms
          </p>
        </Card>
        <Card className="!p-4">
          <span className="text-xs text-slate-500">Dữ liệu học (👍 / 👎 CSV)</span>
          <p className="text-2xl font-bold text-indigo-600 mt-1 tabular-nums">
            {correctCsvData.total_rows ?? 0}
            <span className="text-sm font-semibold text-rose-600 ml-1.5">/ {incorrectCsvData.total_rows ?? 0}</span>
          </p>
          <span className="text-[11px] text-slate-400">
            {stats?.intent_liked_count ?? 0} 👍 đúng • {stats?.intent_disliked_count ?? 0} 👎 sai
          </span>
        </Card>
      </div>

      {/* Horizontal 5-Tab Bar */}
      <div className="border-b border-slate-200">
        <div className="flex flex-wrap gap-1.5 -mb-px">
          {tabs.map((t) => {
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`px-3.5 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer ${
                  active
                    ? 'border-blue-600 text-blue-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* TAB 1: Traffic & Query History (with Status Filter Pills + 5/10/20 Pagination + Inline 👍/👎 CSV) */}
      {activeTab === 'traffic' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
            <Card title="Phân bổ Ý định">
              <div className="space-y-2 text-xs max-h-60 overflow-y-auto">
                {Object.entries(stats?.intent_distribution || {}).map(([intent, count]) => (
                  <div key={intent} className="flex justify-between items-center p-2 rounded-lg bg-slate-50">
                    <span className="font-mono font-semibold text-slate-700">{intent}</span>
                    <span className="font-mono text-slate-500 tabular-nums">{String(count)} lượt</span>
                  </div>
                ))}
                {(!stats?.intent_distribution || Object.keys(stats.intent_distribution).length === 0) && (
                  <p className="text-slate-400 text-xs italic">Chưa có dữ liệu ý định</p>
                )}
              </div>
            </Card>

            <Card title="Chốt chặn Guardrails">
              <div className="space-y-2 text-xs max-h-60 overflow-y-auto">
                {Object.entries(stats?.guardrail_breakdown || stats?.guardrail_actions || {}).map(([action, count]) => (
                  <div key={action} className="flex justify-between items-center p-2 rounded-lg bg-slate-50">
                    <span className="font-mono font-semibold text-slate-700">{action}</span>
                    <span className="font-mono text-slate-500 tabular-nums">{String(count)} lần</span>
                  </div>
                ))}
                {(!stats?.guardrail_breakdown || Object.keys(stats.guardrail_breakdown).length === 0) && (
                  <p className="text-slate-400 text-xs italic">Chưa có dữ liệu guardrail</p>
                )}
              </div>
            </Card>
          </div>

          <Card title="Lịch sử Truy vấn Thời gian thực">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3 pb-2.5 border-b border-slate-100">
              <div className="flex flex-wrap items-center gap-1.5">
                {filterButtons.map((btn) => (
                  <button
                    key={btn.id}
                    type="button"
                    onClick={() => {
                      setRecordFilter(btn.id);
                      setRecordsPage(1);
                    }}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer ${
                      recordFilter === btn.id
                        ? 'bg-blue-600 text-white shadow-2xs'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {btn.label}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-2">
                <span className="text-[11px] text-slate-500">Hiển thị:</span>
                <select
                  aria-label="Số bản ghi telemetry mỗi trang"
                  value={recordsPageSize}
                  onChange={(e) => {
                    setRecordsPageSize(Number(e.target.value));
                    setRecordsPage(1);
                  }}
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 cursor-pointer"
                >
                  {PAGE_SIZE_OPTIONS.map((size) => (
                    <option key={size} value={size}>
                      {size} bản ghi / trang
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-100 text-slate-400 font-medium">
                    <th className="py-2.5 px-3">Thời gian</th>
                    <th className="py-2.5 px-3">Câu hỏi khách hàng</th>
                    <th className="py-2.5 px-3">Ý định &amp; Lưu CSV</th>
                    <th className="py-2.5 px-3">Guardrail</th>
                    <th className="py-2.5 px-3">Duyệt nháp</th>
                    <th className="py-2.5 px-3">Độ trễ</th>
                    <th className="py-2.5 px-3 text-right">Xem</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-600">
                  {paginatedRecords.items.map((r: any, idx: number) => {
                    const isProceed = r.guardrail_action === 'PROCEED_TO_LLM';
                    const isFinancial = r.guardrail_action === 'DIRECT_REFUND_FORM';
                    const fb = r.intent_feedback;
                    const busy = savingFbId === r.interaction_id;
                    return (
                      <tr key={r.interaction_id || idx} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-2.5 px-3 font-mono text-[11px] text-slate-400 whitespace-nowrap">
                          {r.timestamp ? formatSystemTimeWithSeconds(r.timestamp, { assumeUtcForNaive: true }) : 'N/A'}
                        </td>
                        <td className="py-2.5 px-3 max-w-[230px] truncate font-medium text-slate-800" title={r.customer_query}>
                          {r.customer_query}
                        </td>
                        <td className="py-2.5 px-3">
                          <div className="flex items-center gap-1.5">
                            <span className="bg-slate-100 text-slate-700 px-2 py-0.5 rounded text-[11px] font-mono">
                              {r.predicted_intent || 'N/A'}
                            </span>
                            {r.interaction_id && (
                              <div className="inline-flex items-center gap-0.5">
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => handleInlineIntentFeedback(r.interaction_id, fb, 'LIKE')}
                                  title="Like để lưu vào continual_learning_correct.csv"
                                  className={`p-1 rounded border cursor-pointer ${
                                    fb === 'LIKE'
                                      ? 'bg-emerald-600 text-white border-emerald-600'
                                      : 'bg-white text-slate-400 border-slate-200 hover:text-emerald-700'
                                  }`}
                                >
                                  <ThumbsUp className="w-3 h-3" />
                                </button>
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => handleInlineIntentFeedback(r.interaction_id, fb, 'DISLIKE')}
                                  title="Dislike để lưu vào continual_learning_incorrect.csv"
                                  className={`p-1 rounded border cursor-pointer ${
                                    fb === 'DISLIKE'
                                      ? 'bg-rose-600 text-white border-rose-600'
                                      : 'bg-white text-slate-400 border-slate-200 hover:text-rose-700'
                                  }`}
                                >
                                  <ThumbsDown className="w-3 h-3" />
                                </button>
                              </div>
                            )}
                          </div>
                        </td>
                        <td className="py-2.5 px-3">
                          <Badge variant={isProceed ? 'success' : isFinancial ? 'warning' : 'danger'}>
                            {r.guardrail_action}
                          </Badge>
                        </td>
                        <td className="py-2.5 px-3">
                          {r.human_action ? (
                            <Badge variant={r.human_action === 'APPROVE' ? 'success' : 'info'}>
                              {r.human_action}
                            </Badge>
                          ) : (
                            <span className="text-slate-400 text-[11px] italic">Chờ duyệt</span>
                          )}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">
                          {r.latency_ms ? `${r.latency_ms}ms` : '-'}
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          <button
                            type="button"
                            onClick={() => setSelectedRecord(r)}
                            className="p-1 hover:bg-slate-100 rounded text-slate-500 hover:text-blue-600 cursor-pointer"
                            title="Xem chi tiết bản nháp"
                          >
                            <Eye className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                  {paginatedRecords.items.length === 0 && (
                    <tr>
                      <td colSpan={7} className="py-6 text-center text-slate-400">
                        Chưa có bản ghi tương tác phù hợp bộ lọc hiện tại.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {renderPaginationFooter(paginatedRecords, setRecordsPage, 'bản ghi')}
          </Card>
        </div>
      )}

      {/* TAB 2: Infrastructure Health & AI Quality Drift */}
      {activeTab === 'health_drift' && (
        <div className="space-y-5">
          {rollbackAdv?.should_rollback && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 flex flex-wrap items-center justify-between gap-3 text-xs text-amber-950">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                <span>
                  Phát hiện lệch dữ liệu / chất lượng giảm — gợi ý khôi phục về{' '}
                  <strong className="font-mono">{rollbackAdv.recommended_target_version_id}</strong>.
                </span>
              </div>
              <button
                type="button"
                onClick={() => setActiveTab('versioning')}
                className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-semibold cursor-pointer"
              >
                Mở Phiên bản &amp; Khôi phục
              </button>
            </div>
          )}

          <Card title="Sức khỏe 6 Services & Cache">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mb-4">
              {(liveScan?.services || []).map((svc: any) => {
                const ok = svc.status === 'healthy';
                return (
                  <div
                    key={svc.service}
                    className={`rounded-xl border p-3.5 flex items-center justify-between gap-2 text-xs ${
                      ok ? 'border-emerald-200 bg-emerald-50/40' : 'border-amber-300 bg-amber-50/60'
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${ok ? 'bg-emerald-500' : 'bg-amber-500 animate-pulse'}`} />
                      <div className="min-w-0">
                        <div className="font-mono font-bold text-slate-900 truncate">{svc.service}</div>
                        <div className="text-[11px] text-slate-500 truncate">{svc.error || (ok ? 'Hoạt động bình thường' : svc.status)}</div>
                      </div>
                    </div>
                    <span className="font-mono text-[11px] text-slate-600 shrink-0">{svc.latency_ms} ms</span>
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pt-3 border-t border-slate-100">
              <div className="rounded-lg bg-slate-50 px-3 py-2 flex items-center justify-between">
                <span className="text-slate-600 font-medium">Circuit Breaker (Gateway → Hội thoại)</span>
                <span className="font-mono font-bold text-slate-900">
                  {liveScan?.circuit_breakers?.conversation_service?.state || 'CLOSED'} (
                  {liveScan?.circuit_breakers?.conversation_service?.failure_count ?? 0}/3)
                </span>
              </div>
              <div className="rounded-lg bg-slate-50 px-3 py-2 flex items-center justify-between">
                <span className="text-slate-600 font-medium">Order LRU Cache Hit Rate</span>
                <span className="font-mono font-bold text-slate-900">
                  {telemetryCache?.hit_ratio !== undefined
                    ? `${Math.round(Number(telemetryCache.hit_ratio) * 100)}% (${telemetryCache.hits ?? 0} hits)`
                    : '—'}
                </span>
              </div>
            </div>
          </Card>

          <Card title="4 Dấu hiệu Chất lượng AI (Drift)">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 text-xs">
              <div className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1">
                <span className="text-slate-500">Độ tự tin thấp (&lt; 0.60)</span>
                <p className="text-xl font-bold text-slate-900 tabular-nums">
                  {Math.round(Number(driftReport.low_confidence_rate || 0) * 100)}%
                </p>
                <span className="text-[11px] text-slate-400">Ngưỡng cảnh báo: 30%</span>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1">
                <span className="text-slate-500">Câu ngoài phạm vi (OOS)</span>
                <p className="text-xl font-bold text-slate-900 tabular-nums">
                  {Math.round(Number(driftReport.oos_rate || 0) * 100)}%
                </p>
                <span className="text-[11px] text-slate-400">Ngưỡng cảnh báo: 25%</span>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1">
                <span className="text-slate-500">Mức nhân viên sửa nháp TB</span>
                <p className="text-xl font-bold text-slate-900 tabular-nums">
                  {Math.round(Number(driftReport.avg_edit_distance || 0) * 100)}%
                </p>
                <span className="text-[11px] text-slate-400">Càng thấp nháp càng chuẩn</span>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1">
                <span className="text-slate-500">Duyệt vội (&lt; 1.5s)</span>
                <p className="text-xl font-bold text-slate-900 tabular-nums">
                  {Math.round(Number(driftReport.rubber_stamping_rate || 0) * 100)}%
                </p>
                <span className="text-[11px] text-slate-400">Kiểm tra Automation Bias</span>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* TAB 3: Live Continual Learning CSV Feeds (Correct & Incorrect + Download for Data Scientists) */}
      {activeTab === 'continual_csv' && (
        <Card title="Dữ liệu Học liên tục — Correct (👍) & Incorrect (👎)">
          <div className="flex flex-wrap items-center justify-between gap-2.5 mb-3 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setCsvDatasetView('correct');
                  setCsvPage(1);
                }}
                className={`px-3 py-1.5 rounded-lg font-semibold border transition-colors cursor-pointer ${
                  csvDatasetView === 'correct'
                    ? 'bg-emerald-600 text-white border-emerald-600 shadow-2xs'
                    : 'bg-white text-slate-700 border-slate-200 hover:bg-emerald-50'
                }`}
              >
                👍 Mẫu Đúng — correct.csv ({correctCsvData.total_rows ?? 0})
              </button>
              <button
                type="button"
                onClick={() => {
                  setCsvDatasetView('incorrect');
                  setCsvPage(1);
                }}
                className={`px-3 py-1.5 rounded-lg font-semibold border transition-colors cursor-pointer ${
                  csvDatasetView === 'incorrect'
                    ? 'bg-rose-600 text-white border-rose-600 shadow-2xs'
                    : 'bg-white text-slate-700 border-slate-200 hover:bg-rose-50'
                }`}
              >
                👎 Mẫu Sai — incorrect.csv ({incorrectCsvData.total_rows ?? 0})
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <a
                href={apiClient.getContinualLearningDownloadUrl('correct')}
                download="continual_learning_correct.csv"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 text-[11px] font-semibold"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Tải Correct CSV</span>
              </a>
              <a
                href={apiClient.getContinualLearningDownloadUrl('incorrect')}
                download="continual_learning_incorrect.csv"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-200 text-[11px] font-semibold"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Tải Incorrect CSV</span>
              </a>
              <select
                aria-label="Số dòng CSV mỗi trang"
                value={csvPageSize}
                onChange={(e) => {
                  setCsvPageSize(Number(e.target.value));
                  setCsvPage(1);
                }}
                className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 cursor-pointer"
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>
                    {size} dòng / trang
                  </option>
                ))}
              </select>
            </div>
          </div>

          <p className="text-[11px] text-slate-500 mb-3">
            Mỗi dòng tự động che SĐT/Email và lưu đủ <strong>Ngữ cảnh trước đó</strong> + <strong>Câu gốc</strong> + <strong>Câu viết lại</strong> để Data Scientist tải về kiểm định và gán nhãn lại.
          </p>

          <div className="max-h-[500px] overflow-auto rounded-xl border border-slate-200">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="p-2.5">Thời gian</th>
                  <th className="p-2.5">Ngữ cảnh trước đó (Context)</th>
                  <th className="p-2.5">Câu gốc (đã che PII)</th>
                  <th className="p-2.5">Câu viết lại (Rewrite)</th>
                  <th className="p-2.5">Loại / Intent</th>
                  <th className="p-2.5 text-right">Clarity / Prob</th>
                  <th className="p-2.5">Duyệt nháp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {paginatedCsvRows.items.map((row: any, idx: number) => (
                  <tr key={row.id || idx} className="hover:bg-slate-50">
                    <td className="p-2.5 font-mono text-[11px] text-slate-400 whitespace-nowrap">
                      {row.created_at || '—'}
                    </td>
                    <td className="p-2.5 text-slate-500 max-w-[220px] truncate text-[11px]" title={row.dialogue_context || 'Không có ngữ cảnh trước đó'}>
                      {row.dialogue_context || '—'}
                    </td>
                    <td className="p-2.5 text-slate-800 max-w-[210px] truncate" title={row.raw_user_query}>
                      {row.raw_user_query}
                    </td>
                    <td className="p-2.5 text-slate-600 max-w-[210px] truncate" title={row.rewritten_query || row.training_input}>
                      {row.rewritten_query || row.training_input}
                    </td>
                    <td className="p-2.5">
                      <div className="flex flex-col gap-0.5">
                        <span className={`font-mono font-semibold ${csvDatasetView === 'incorrect' ? 'text-rose-700' : 'text-blue-700'}`}>
                          {row.intent_label}
                        </span>
                        {row.input_type && (
                          <span className="text-[10px] text-slate-400 font-mono">{row.input_type}</span>
                        )}
                      </div>
                    </td>
                    <td className="p-2.5 text-right font-mono tabular-nums text-slate-600">
                      {row.confidence === '1.0' || Number(row.confidence) === 1
                        ? 'Rõ ý'
                        : row.confidence === '0.45' || Number(row.confidence) === 0.45
                          ? 'Mơ hồ'
                          : row.confidence}
                    </td>
                    <td className="p-2.5">
                      <Badge
                        variant={
                          row.human_action === 'APPROVE'
                            ? 'success'
                            : row.human_action === 'EDIT'
                              ? 'info'
                              : row.human_action === 'REJECT'
                                ? 'danger'
                                : 'warning'
                        }
                      >
                        {row.human_action || 'PENDING_DRAFT'}
                      </Badge>
                    </td>
                  </tr>
                ))}
                {paginatedCsvRows.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-slate-400">
                      {csvDatasetView === 'incorrect'
                        ? 'Chưa có mẫu sai nào trong continual_learning_incorrect.csv.'
                        : 'Chưa có mẫu đúng nào trong continual_learning_correct.csv.'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {activeCsvRows.length > 0 && renderPaginationFooter(paginatedCsvRows, setCsvPage, 'dòng CSV')}
        </Card>
      )}

      {/* TAB 4: Full-Asset System Versioning & 1-Click Live Rollback */}
      {activeTab === 'versioning' && (
        <div className="space-y-5">
          {verMessage && (
            <div
              className={`rounded-xl border px-4 py-3 text-xs font-medium flex items-center gap-2 ${
                verMessage.type === 'ok'
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                  : 'border-rose-200 bg-rose-50 text-rose-900'
              }`}
            >
              {verMessage.type === 'ok' ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              ) : (
                <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
              )}
              <span>{verMessage.text}</span>
            </div>
          )}

          {/* Active Snapshot Summary + Save New Version Bar */}
          <Card title="Phiên bản Hệ thống đang chạy & Điểm Khôi phục">
            <div className="space-y-4 text-xs">
              <div className="rounded-xl border border-blue-200 bg-blue-50/40 p-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <GitBranch className="w-4 h-4 text-blue-600 shrink-0" />
                  <div>
                    <div className="font-bold text-slate-900">
                      Đang chạy: <span className="font-mono text-blue-700">{releases?.active_version_id || 'v1.0-baseline'}</span>
                    </div>
                    {activeSnap && (
                      <div className="text-[11px] text-slate-600">
                        Policies: {activeSnap.assets?.policies_active ?? '—'}/{activeSnap.assets?.policies_total ?? '—'} •
                        CSV: {activeSnap.assets?.csv_rows ?? '—'} dòng •
                        Intent: {String(activeSnap.config?.intent_backend || 'llm').toUpperCase()} •
                        RAG: {String(activeSnap.config?.retrieval_method || 'bm25').toUpperCase()} •
                        Ngưỡng: {activeSnap.config?.intent_confidence_threshold ?? 0.6}
                      </div>
                    )}
                  </div>
                </div>
                <Badge variant="success">ACTIVE</Badge>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5 items-end pt-2 border-t border-slate-100">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Bộ phân loại Intent</label>
                  <select
                    value={verIntentBackend}
                    onChange={(e) => setVerIntentBackend(e.target.value as 'llm' | 'ml')}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white text-xs"
                  >
                    <option value="llm">LLM Primary (mặc định)</option>
                    <option value="ml">ML Nội bộ (offline)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Truy xuất RAG</label>
                  <select
                    value={verRagMethod}
                    onChange={(e) => setVerRagMethod(e.target.value as 'bm25' | 'tfidf')}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white text-xs"
                  >
                    <option value="bm25">BM25 (khuyên dùng)</option>
                    <option value="tfidf">TF-IDF</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Ngưỡng tự tin</label>
                  <input
                    value={verThreshold}
                    onChange={(e) => setVerThreshold(e.target.value)}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs font-mono"
                    placeholder="0.60"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Ghi chú phiên bản</label>
                  <input
                    value={verNote}
                    onChange={(e) => setVerNote(e.target.value)}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs"
                    placeholder="VD: Sau khi cập nhật policy mới"
                  />
                </div>
                <button
                  type="button"
                  disabled={verBusy}
                  onClick={handleSaveVersion}
                  className="inline-flex items-center justify-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold cursor-pointer h-[32px]"
                >
                  <Save className="w-3.5 h-3.5" />
                  <span>Lưu Phiên bản</span>
                </button>
              </div>
            </div>
          </Card>

          <Card title="Danh sách Phiên bản đã lưu (Chụp trọn Policies + CSV + Cấu hình)">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-xs">
              <span className="text-slate-500">
                Khi dữ liệu hoặc cấu hình mới gây lỗi, bấm <strong>Khôi phục</strong> để đưa toàn hệ thống về đúng trạng thái bản gốc.
              </span>
              <input
                value={verRollbackReason}
                onChange={(e) => setVerRollbackReason(e.target.value)}
                placeholder="Lý do khôi phục..."
                className="px-2.5 py-1 border border-slate-300 rounded-lg text-xs w-60"
              />
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                    <th className="p-2.5">Phiên bản</th>
                    <th className="p-2.5">Thời gian</th>
                    <th className="p-2.5">Ghi chú</th>
                    <th className="p-2.5">Tài sản đóng gói</th>
                    <th className="p-2.5 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {[...snapshotsList].reverse().map((snap: any) => {
                    const isActive = snap.version_id === releases?.active_version_id;
                    return (
                      <tr key={snap.version_id} className={isActive ? 'bg-blue-50/30' : 'hover:bg-slate-50'}>
                        <td className="p-2.5 font-mono font-bold text-slate-900 whitespace-nowrap">
                          {snap.version_id}
                        </td>
                        <td className="p-2.5 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                          {String(snap.created_at || '').slice(0, 16).replace('T', ' ')}
                        </td>
                        <td className="p-2.5 text-slate-700">{snap.notes || '—'}</td>
                        <td className="p-2.5 text-[11px] text-slate-600">
                          <span className="inline-flex items-center gap-1 mr-2">
                            <Database className="w-3 h-3 text-slate-400" />
                            Policies: {snap.assets?.policies_active ?? '—'}/{snap.assets?.policies_total ?? '—'}
                          </span>
                          <span className="mr-2">
                            CSV: {snap.assets?.csv_rows ?? '—'} 👍 / {snap.assets?.incorrect_csv_rows ?? 0} 👎
                          </span>
                          <span className="font-mono">
                            {String(snap.config?.intent_backend || 'llm').toUpperCase()} /{' '}
                            {String(snap.config?.retrieval_method || 'bm25').toUpperCase()} / τ=
                            {snap.config?.intent_confidence_threshold ?? 0.6}
                          </span>
                        </td>
                        <td className="p-2.5 text-right whitespace-nowrap">
                          {isActive ? (
                            <Badge variant="success">Đang chạy</Badge>
                          ) : (
                            <button
                              type="button"
                              disabled={verBusy}
                              onClick={() => handleRollbackVersion(snap.version_id)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-[11px] font-semibold cursor-pointer"
                            >
                              <RotateCcw className="w-3 h-3" />
                              <span>Khôi phục bản này</span>
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {(releases?.rollback_audit_log || []).length > 0 && (
              <div className="mt-4 pt-3 border-t border-slate-100 space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700">
                  <History className="w-3.5 h-3.5" />
                  <span>Lịch sử Khôi phục</span>
                </div>
                <div className="space-y-1 text-[11px] text-slate-600">
                  {[...(releases.rollback_audit_log || [])].reverse().slice(0, 8).map((rb: any) => (
                    <div key={rb.rollback_id} className="px-2.5 py-1.5 rounded bg-slate-50 flex flex-wrap justify-between gap-2">
                      <span>
                        <strong className="font-mono">{rb.from_version_id}</strong> →{' '}
                        <strong className="font-mono text-emerald-700">{rb.to_version_id}</strong> ({rb.reason})
                      </span>
                      <span className="font-mono text-slate-400">
                        {String(rb.timestamp || '').slice(0, 16).replace('T', ' ')}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 5: Proactive Overdue Orders & Incident Clustering (with 5/10/20 Pagination) */}
      {activeTab === 'operations' && (
        <div className="space-y-5">
          {opsMessage && (
            <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-xs font-medium text-blue-900">
              {opsMessage}
            </div>
          )}

          <Card title="Tác tử Quét Đơn Giao Trễ > 3 Ngày (Tặng Voucher Tri Ân 30.000đ)">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <p className="text-xs text-slate-600">
                Quét tự động các đơn <code className="bg-slate-100 px-1 rounded">Shipping</code> quá hạn cam kết giao &gt; 3 ngày (chống cấp trùng voucher).
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Số đơn trễ mỗi trang"
                  value={delayPageSize}
                  onChange={(e) => {
                    setDelayPageSize(Number(e.target.value));
                    setDelayPage(1);
                  }}
                  className="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-700 cursor-pointer"
                >
                  {PAGE_SIZE_OPTIONS.map((size) => (
                    <option key={size} value={size}>
                      {size} / trang
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={isRunningOps}
                  onClick={handleScanOverdueOrders}
                  className="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  Quét đơn trễ ngay
                </button>
                <button
                  type="button"
                  disabled={isRunningOps || pendingDelayCount === 0}
                  onClick={handleDispatchPendingDelay}
                  className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50 flex items-center gap-1"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>Duyệt gửi hàng loạt</span>
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-100 text-slate-400">
                    <th className="py-2 px-2">Mã đơn</th>
                    <th className="py-2 px-2">Khách hàng</th>
                    <th className="py-2 px-2">Ngày hẹn giao</th>
                    <th className="py-2 px-2">Trễ</th>
                    <th className="py-2 px-2">Mã Voucher 30k</th>
                    <th className="py-2 px-2">Trạng thái</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {paginatedDelays.items.map((n) => (
                    <tr key={n.order_id} className="hover:bg-slate-50">
                      <td className="py-2 px-2 font-mono font-bold text-slate-800">{n.order_id}</td>
                      <td className="py-2 px-2">{n.customer_name || n.customer_id}</td>
                      <td className="py-2 px-2 font-mono">{n.promised_delivery_date}</td>
                      <td className="py-2 px-2 font-semibold text-rose-600">{n.days_overdue} ngày</td>
                      <td className="py-2 px-2 font-mono text-indigo-700">{n.voucher_code}</td>
                      <td className="py-2 px-2">
                        <Badge variant={n.status === 'SENT' ? 'success' : 'warning'}>{n.status}</Badge>
                      </td>
                    </tr>
                  ))}
                  {paginatedDelays.items.length === 0 && (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-slate-400">
                        Chưa có bản ghi đơn trễ nào. Bấm "Quét đơn trễ ngay" để kích hoạt tác tử kiểm tra DB đơn hàng.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {delayNotifications.length > 0 && renderPaginationFooter(paginatedDelays, setDelayPage, 'đơn trễ')}
          </Card>

          <Card title="Gom Cụm Sự Vụ Diện Rộng (24h gần nhất)">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs text-slate-500">Tổng {clusters.length} cụm sự vụ được ghi nhận.</span>
              <select
                aria-label="Số cụm sự vụ mỗi trang"
                value={clusterPageSize}
                onChange={(e) => {
                  setClusterPageSize(Number(e.target.value));
                  setClusterPage(1);
                }}
                className="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-700 cursor-pointer"
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>
                    {size} / trang
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              {paginatedClusters.items.map((c) => (
                <div
                  key={c.cluster_id}
                  className={`p-3 rounded-xl border space-y-2 ${
                    c.is_widespread ? 'bg-rose-50/70 border-rose-200' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{c.issue_topic}</span>
                    <Badge variant={c.is_widespread ? 'danger' : 'info'}>
                      {c.count} lượt {c.is_widespread ? '• Diện rộng' : ''}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-slate-500 font-mono">
                    Intent: {c.predicted_intent} • ID: {c.cluster_id}
                  </p>
                  <ul className="space-y-1 text-[11px] text-slate-700 list-disc pl-4">
                    {c.sample_queries.map((q, idx) => (
                      <li key={idx} className="truncate">
                        {q}
                      </li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    disabled={isRunningOps}
                    onClick={() => handleBroadcastCluster(c)}
                    className="w-full py-1.5 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold text-[11px] cursor-pointer"
                  >
                    Phát thông báo xử lý hàng loạt
                  </button>
                </div>
              ))}
              {paginatedClusters.items.length === 0 && (
                <p className="text-slate-400 italic col-span-2 py-4 text-center">
                  Chưa ghi nhận cụm sự vụ bất thường nào trong cửa sổ 24 giờ gần nhất.
                </p>
              )}
            </div>

            {clusters.length > 0 && renderPaginationFooter(paginatedClusters, setClusterPage, 'cụm sự vụ')}
          </Card>
        </div>
      )}

      {/* Record Details Modal */}
      {selectedRecord && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-xs p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-xl space-y-4 border border-slate-200">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="text-sm font-bold text-slate-800 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-blue-600" />
                <span>Chi tiết Tương tác Telemetry</span>
              </h3>
              <button
                type="button"
                onClick={() => setSelectedRecord(null)}
                className="w-7 h-7 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-500 hover:text-slate-700 flex items-center justify-center cursor-pointer"
                title="Đóng"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <span className="text-slate-400 block mb-0.5">ID Tương tác:</span>
                <span className="font-mono text-slate-600 text-[11px]">{selectedRecord.interaction_id}</span>
              </div>
              <div>
                <span className="text-slate-400 block mb-0.5">Câu hỏi khách hàng:</span>
                <p className="p-2.5 bg-slate-50 rounded-lg text-slate-800 font-medium">{selectedRecord.customer_query}</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <span className="text-slate-400 block mb-0.5">Ý định phân loại:</span>
                  <span className="font-mono text-blue-700 font-semibold">{selectedRecord.predicted_intent}</span>
                </div>
                <div>
                  <span className="text-slate-400 block mb-0.5">Tác vụ Guardrail:</span>
                  <Badge variant={selectedRecord.guardrail_action === 'PROCEED_TO_LLM' ? 'success' : 'danger'}>
                    {selectedRecord.guardrail_action}
                  </Badge>
                </div>
              </div>
              {selectedRecord.retrieved_doc_ids && (
                <div>
                  <span className="text-slate-400 block mb-0.5">Căn cứ trích dẫn:</span>
                  <span className="font-mono text-slate-700">{selectedRecord.retrieved_doc_ids}</span>
                </div>
              )}
              <div>
                <span className="text-slate-400 block mb-0.5">Bản nháp sinh ra (Raw Draft):</span>
                <div className="p-2.5 bg-slate-50 rounded-lg text-slate-700 max-h-40 overflow-y-auto whitespace-pre-wrap leading-relaxed text-[11px]">
                  {selectedRecord.raw_draft_text}
                </div>
              </div>
              {selectedRecord.final_sent_text && (
                <div>
                  <span className="text-slate-400 block mb-0.5">Nội dung nhân viên gửi thực tế:</span>
                  <div className="p-2.5 bg-emerald-50 text-emerald-800 rounded-lg max-h-40 overflow-y-auto whitespace-pre-wrap leading-relaxed text-[11px]">
                    {selectedRecord.final_sent_text}
                  </div>
                </div>
              )}
            </div>
            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => setSelectedRecord(null)}
                className="px-4 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-semibold cursor-pointer"
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
