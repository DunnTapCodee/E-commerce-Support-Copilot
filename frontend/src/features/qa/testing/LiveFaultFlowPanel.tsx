import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  GitBranch,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  Zap,
} from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
import { GatewayResponse } from '../../../types';

interface LiveFaultFlowPanelProps {
  onFaultCountChange?: (count: number) => void;
}

type NodeHealthMode = 'normal' | 'fallback' | 'fail_closed';

type FlowNodeId =
  | 'step1_gateway'
  | 'step2_conv'
  | 'step3_intent'
  | 'step4a_order'
  | 'step4b_rag'
  | 'step5_draft'
  | 'step6_reply'
  | 'aux_doc';

const FAULT_BUTTONS: Array<{ id: string; label: string; port?: string }> = [
  { id: 'conversation_service_down', label: 'Hội thoại', port: ':8006' },
  { id: 'intent_service_down', label: 'Intent', port: ':8005' },
  { id: 'external_llm_down', label: 'External LLM' },
  { id: 'intent_ml_unavailable', label: 'ML Intent' },
  { id: 'telemetry_service_down', label: 'Order DB', port: ':8003' },
  { id: 'rag_service_down', label: 'RAG', port: ':8002' },
  { id: 'document_service_down', label: 'Document', port: ':8004' },
];

const COMPOUND_PRESETS: Array<{ id: string; label: string; faults: Record<string, boolean> }> = [
  {
    id: 'preset-double-nlu',
    label: 'Sập kép: LLM + ML Intent',
    faults: {
      conversation_service_down: false,
      intent_service_down: false,
      external_llm_down: true,
      intent_ml_unavailable: true,
      telemetry_service_down: false,
      rag_service_down: false,
      document_service_down: false,
    },
  },
  {
    id: 'preset-conv-order',
    label: 'Sập kép: Hội thoại + Order DB',
    faults: {
      conversation_service_down: true,
      intent_service_down: false,
      external_llm_down: false,
      intent_ml_unavailable: false,
      telemetry_service_down: true,
      rag_service_down: false,
      document_service_down: false,
    },
  },
  {
    id: 'preset-llm-rag',
    label: 'Mất cả LLM + RAG',
    faults: {
      conversation_service_down: false,
      intent_service_down: false,
      external_llm_down: true,
      intent_ml_unavailable: false,
      telemetry_service_down: false,
      rag_service_down: true,
      document_service_down: false,
    },
  },
  {
    id: 'preset-4-services',
    label: 'Sập 4 Service phụ trợ',
    faults: {
      conversation_service_down: true,
      intent_service_down: false,
      external_llm_down: false,
      intent_ml_unavailable: false,
      telemetry_service_down: true,
      rag_service_down: true,
      document_service_down: true,
    },
  },
];

const SAMPLE_QUERIES: Array<{ label: string; query: string }> = [
  { label: 'Tra đơn ORD-1002', query: 'Kiểm tra giúp tôi đơn hàng ORD-1002 đang ở đâu?' },
  { label: 'Hỏi chính sách đổi trả', query: 'Chính sách đổi trả sản phẩm bị lỗi như thế nào?' },
  { label: 'Yêu cầu hoàn tiền', query: 'Tôi muốn yêu cầu hoàn tiền cho đơn ORD-1002' },
];

function nodeCardClass(mode: NodeHealthMode, selected: boolean): string {
  const ring = selected ? 'ring-2 ring-blue-600 ring-offset-1 shadow-sm' : '';
  if (mode === 'fail_closed') {
    return `border-rose-400 bg-rose-50 text-rose-950 hover:bg-rose-100/80 ${ring}`;
  }
  if (mode === 'fallback') {
    return `border-amber-400 bg-amber-50 text-amber-950 hover:bg-amber-100/80 ${ring}`;
  }
  return `border-emerald-200 bg-emerald-50/50 text-emerald-950 hover:bg-emerald-50 ${ring}`;
}

function nodeStatusIcon(mode: NodeHealthMode) {
  if (mode === 'fail_closed') return <ShieldAlert className="w-3.5 h-3.5 text-rose-600 shrink-0" />;
  if (mode === 'fallback') return <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />;
  return <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />;
}

export const LiveFaultFlowPanel: React.FC<LiveFaultFlowPanelProps> = ({ onFaultCountChange }) => {
  const [activeFaults, setActiveFaults] = useState<string[]>([]);
  const [scanData, setScanData] = useState<any>(null);
  const [cbState, setCbState] = useState<{ state: string; failure_count: number; total_trips: number }>({
    state: 'CLOSED',
    failure_count: 0,
    total_trips: 0,
  });

  const [selectedNodeId, setSelectedNodeId] = useState<FlowNodeId>('step1_gateway');
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [opError, setOpError] = useState<string | null>(null);

  const [probeQuery, setProbeQuery] = useState<string>(SAMPLE_QUERIES[0].query);
  const [probeResp, setProbeResp] = useState<GatewayResponse | null>(null);
  const [probeLatencyMs, setProbeLatencyMs] = useState<number | null>(null);
  const [probeRunNote, setProbeRunNote] = useState<string | null>(null);
  const sessionIdRef = useRef<string>(`fault-sim-${Date.now()}`);

  const syncLiveStatus = useCallback(async () => {
    try {
      const [faultsRes, scanRes] = await Promise.all([
        apiClient.getRuntimeFaults(),
        apiClient.runLiveOpsScan(),
      ]);
      const nextFaults: string[] = faultsRes?.active_faults || scanRes?.active_faults || [];
      setActiveFaults(nextFaults);
      onFaultCountChange?.(nextFaults.length);
      setScanData(scanRes);
      const cb = faultsRes?.circuit_breakers?.conversation_service ||
        scanRes?.circuit_breakers?.conversation_service || {
          state: 'CLOSED',
          failure_count: 0,
          total_trips: 0,
        };
      setCbState(cb);
      return nextFaults;
    } catch (err) {
      setOpError(err instanceof Error ? err.message : 'Không kết nối được Gateway /ops/faults');
      return null;
    }
  }, [onFaultCountChange]);

  useEffect(() => {
    syncLiveStatus();
  }, [syncLiveStatus]);

  const activeSet = useMemo(() => new Set(activeFaults), [activeFaults]);

  const serviceMap = useMemo(() => {
    const map: Record<string, any> = {};
    for (const s of scanData?.services || []) {
      map[s.service] = s;
    }
    return map;
  }, [scanData]);

  // Pick a degraded node automatically whenever fault pattern changes
  const pickFocusNode = useCallback((faults: string[], currentCbState: string): FlowNodeId => {
    const s = new Set(faults);
    if (s.has('conversation_service_down') || currentCbState !== 'CLOSED') return 'step2_conv';
    if (s.has('intent_service_down') || s.has('external_llm_down') || s.has('intent_ml_unavailable')) {
      return 'step3_intent';
    }
    if (s.has('telemetry_service_down')) return 'step4a_order';
    if (s.has('rag_service_down')) return 'step4b_rag';
    if (s.has('document_service_down')) return 'aux_doc';
    return 'step1_gateway';
  }, []);

  const handleToggleFault = async (faultId: string) => {
    setBusyAction(faultId);
    setOpError(null);
    const nextEnabled = !activeSet.has(faultId);
    try {
      const res = await apiClient.updateRuntimeFaults({
        faults: { [faultId]: nextEnabled },
        ttl_seconds: 600,
        reason: 'UI Fault Toggle',
      });
      const updatedFaults: string[] = res?.active_faults || [];
      const updatedCb = res?.circuit_breakers?.conversation_service || cbState;
      setActiveFaults(updatedFaults);
      setCbState(updatedCb);
      onFaultCountChange?.(updatedFaults.length);
      setSelectedNodeId(pickFocusNode(updatedFaults, updatedCb.state));
      const scanRes = await apiClient.runLiveOpsScan();
      setScanData(scanRes);
    } catch (err) {
      setOpError(err instanceof Error ? err.message : 'Không bật/tắt được sự cố');
    } finally {
      setBusyAction(null);
    }
  };

  const handleApplyPreset = async (presetId: string, faultsMap: Record<string, boolean>) => {
    setBusyAction(presetId);
    setOpError(null);
    try {
      const res = await apiClient.updateRuntimeFaults({
        faults: faultsMap,
        ttl_seconds: 600,
        reason: `Preset ${presetId}`,
      });
      const updatedFaults: string[] = res?.active_faults || [];
      const updatedCb = res?.circuit_breakers?.conversation_service || cbState;
      setActiveFaults(updatedFaults);
      setCbState(updatedCb);
      onFaultCountChange?.(updatedFaults.length);
      setSelectedNodeId(pickFocusNode(updatedFaults, updatedCb.state));
      const scanRes = await apiClient.runLiveOpsScan();
      setScanData(scanRes);
    } catch (err) {
      setOpError(err instanceof Error ? err.message : 'Không áp dụng được kịch bản sự cố');
    } finally {
      setBusyAction(null);
    }
  };

  const handleResetAll = async () => {
    setBusyAction('reset_all');
    setOpError(null);
    setProbeRunNote(null);
    try {
      const res = await apiClient.resetAllRuntimeFaults();
      setActiveFaults([]);
      onFaultCountChange?.(0);
      setCbState(
        res?.circuit_breakers?.conversation_service || {
          state: 'CLOSED',
          failure_count: 0,
          total_trips: 0,
        }
      );
      setSelectedNodeId('step1_gateway');
      const scanRes = await apiClient.runLiveOpsScan();
      setScanData(scanRes);
    } catch (err) {
      setOpError(err instanceof Error ? err.message : 'Không reset được trạng thái lỗi');
    } finally {
      setBusyAction(null);
    }
  };

  const handleSendProbe = async (repeatCount: number) => {
    if (!probeQuery.trim()) return;
    setBusyAction(repeatCount > 1 ? 'probe_3x' : 'probe_1x');
    setOpError(null);
    setProbeRunNote(null);
    const t0 = performance.now();
    try {
      let lastResp: GatewayResponse | null = null;
      for (let i = 0; i < repeatCount; i += 1) {
        lastResp = await apiClient.sendQuery(
          probeQuery.trim(),
          `${sessionIdRef.current}-${i}`,
          'cust-1002'
        );
      }
      const elapsed = Math.round(performance.now() - t0);
      setProbeResp(lastResp);
      setProbeLatencyMs(elapsed);
      if (repeatCount > 1) {
        setProbeRunNote(`Đã gửi liên tiếp ${repeatCount} lượt để kiểm tra ngưỡng Circuit Breaker (3/3).`);
      }
      await syncLiveStatus();
    } catch (err) {
      setOpError(err instanceof Error ? err.message : 'Lỗi khi gửi câu hỏi thử tới Gateway');
    } finally {
      setBusyAction(null);
    }
  };

  const convDown = activeSet.has('conversation_service_down');
  const intentDown = activeSet.has('intent_service_down');
  const llmDown = activeSet.has('external_llm_down');
  const mlDown = activeSet.has('intent_ml_unavailable');
  const orderDown = activeSet.has('telemetry_service_down');
  const ragDown = activeSet.has('rag_service_down');
  const docDown = activeSet.has('document_service_down');
  const cbTrippedOrOpen = cbState.state !== 'CLOSED' || Boolean(probeResp?.circuit_breaker_tripped);
  const doubleIntentDown = intentDown || (llmDown && mlDown);

  const nodeModes: Record<FlowNodeId, NodeHealthMode> = {
    step1_gateway: convDown || cbTrippedOrOpen ? 'fallback' : 'normal',
    step2_conv: convDown ? 'fallback' : 'normal',
    step3_intent: doubleIntentDown ? 'fail_closed' : llmDown || mlDown ? 'fallback' : 'normal',
    step4a_order: orderDown && convDown ? 'fail_closed' : orderDown ? 'fallback' : 'normal',
    step4b_rag: ragDown ? 'fallback' : 'normal',
    step5_draft: doubleIntentDown || ragDown ? 'fail_closed' : llmDown || convDown ? 'fallback' : 'normal',
    step6_reply: doubleIntentDown || ragDown ? 'fail_closed' : activeFaults.length > 0 ? 'fallback' : 'normal',
    aux_doc: docDown ? 'fallback' : 'normal',
  };

  const overallMode: NodeHealthMode = Object.values(nodeModes).includes('fail_closed')
    ? 'fail_closed'
    : activeFaults.length > 0 || cbTrippedOrOpen
      ? 'fallback'
      : 'normal';

  const inspectorData = useMemo(() => {
    const cu = probeResp?.components_used || {};
    const liveAction = probeResp?.guardrail?.action_type;
    const svc = (name: string) => serviceMap[name];

    switch (selectedNodeId) {
      case 'step1_gateway': {
        const gSvc = svc('gateway');
        return {
          title: '1. Gateway (:8000)',
          mode: nodeModes.step1_gateway,
          healthLine: gSvc ? `${gSvc.status} • ${gSvc.latency_ms} ms` : 'Đang hoạt động',
          faultText:
            convDown || cbTrippedOrOpen
              ? `Nhận lỗi 503 từ :8006. Circuit Breaker: ${cbState.state} (${cbState.failure_count}/3, trips=${cbState.total_trips}).`
              : 'Không có sự cố. Đang định tuyến bình thường sang Conversation Service (:8006).',
          fallbackText:
            convDown || cbTrippedOrOpen
              ? 'Kích hoạt Gateway Fallback Pipeline xử lý đơn lượt tại chỗ (trả HTTP 200, giữ nguyên guardrails).'
              : 'Đường chính hoạt động ổn định.',
        };
      }
      case 'step2_conv': {
        const cSvc = svc('conversation_service');
        return {
          title: '2. Hội thoại (:8006)',
          mode: nodeModes.step2_conv,
          healthLine: cSvc ? `${cSvc.status} • ${cSvc.latency_ms} ms` : '—',
          faultText: convDown
            ? 'conversation_service trả HTTP 503 và /health báo degraded.'
            : 'Không có sự cố. Đang điều phối trạng thái đa lượt & gọi song song AI/RAG/Order.',
          fallbackText: convDown
            ? `Circuit Breaker (${cbState.state}) cắt nhánh qua :8006; Gateway tự gọi thẳng Intent, Order DB & RAG.`
            : cu.query_rewriter
              ? `Đang chạy: ${cu.query_rewriter}`
              : 'Chạy bình thường qua SQLite ConversationState + QueryRewriter.',
        };
      }
      case 'step3_intent': {
        const iSvc = svc('intent_service');
        let faultText = 'Không có sự cố. LLM Primary đang phân loại 17 ý định bình thường.';
        let fallbackText = cu.intent_classifier
          ? `Đang chạy: ${cu.intent_classifier}`
          : 'Dùng External LLM API làm bộ phân loại chính.';

        if (intentDown) {
          faultText = 'intent_service (:8005) sập hoàn toàn (HTTP 503).';
          fallbackText = 'Khóa an toàn (ESCALATE_HUMAN): không đoán mò ý định, chuyển thẳng cho nhân viên CSKH.';
        } else if (llmDown && mlDown) {
          faultText = 'Sập kép: mất cả External LLM API lẫn ML Intent Model nội bộ.';
          fallbackText = 'Khóa an toàn (ESCALATE_HUMAN): trả unknown_query (0.0) và chuyển nhân viên xử lý.';
        } else if (llmDown) {
          faultText = 'Mất kết nối External LLM API (chặn toàn bộ API key).';
          fallbackText = cu.intent_classifier
            ? `Hạ cấp xuống: ${cu.intent_classifier}`
            : 'Tự động hạ cấp sang Local ML Model (TF-IDF + LogisticRegression) trong RAM.';
        } else if (mlDown) {
          faultText = 'Hỏng / thiếu artifact ML Intent Model nội bộ (ml_artifacts_loaded=False).';
          fallbackText = 'Giữ phân loại bình thường nhờ External LLM API vẫn đang hoạt động.';
        }

        return {
          title: '3. Phân loại Ý định (:8005)',
          mode: nodeModes.step3_intent,
          healthLine: iSvc ? `${iSvc.status} • ${iSvc.latency_ms} ms` : '—',
          faultText,
          fallbackText,
        };
      }
      case 'step4a_order': {
        const tSvc = svc('telemetry_service');
        let faultText = 'Không có sự cố. Order DB SQLite (:8003) đang hoạt động.';
        let fallbackText = 'Truy vấn đơn hàng và ghi log tương tác qua Telemetry SQLite.';
        if (orderDown && convDown) {
          faultText = 'Mất cả Telemetry Order DB (:8003) lẫn Conversation Service (:8006).';
          fallbackText = 'Không có kho dự phòng từ :8006 → chặn tra cứu đơn & chuyển nhân viên xác minh thủ công.';
        } else if (orderDown) {
          faultText = 'telemetry_service (:8003) trả HTTP 503 (Order DB & Audit Log gián đoạn).';
          fallbackText = 'Conversation Service tự đọc kho dự phòng cục bộ OrderTools (vẫn khóa quyền theo customer_id); bỏ qua log nền không chặn chat.';
        }
        return {
          title: '4a. Tra Đơn & Log (:8003)',
          mode: nodeModes.step4a_order,
          healthLine: tSvc ? `${tSvc.status} • ${tSvc.latency_ms} ms` : '—',
          faultText,
          fallbackText,
        };
      }
      case 'step4b_rag': {
        const rSvc = svc('rag_service');
        return {
          title: '4b. Chính sách RAG (:8002)',
          mode: nodeModes.step4b_rag,
          healthLine: rSvc ? `${rSvc.status} • ${rSvc.latency_ms} ms` : '—',
          faultText: ragDown
            ? 'rag_service (:8002) sập (/retrieve & /generate trả HTTP 503).'
            : 'Không có sự cố. BM25 Index đang truy xuất chính sách còn hiệu lực (+07:00).',
          fallbackText: ragDown
            ? 'Không bịa trích dẫn [POL-...]; đánh dấu thiếu ngữ cảnh chính sách & chuyển nhân viên duyệt (ESCALATE_HUMAN).'
            : cu.retrieval_engine
              ? `Đang chạy: ${cu.retrieval_engine}`
              : 'Truy xuất Top-3 tài liệu chính sách active bình thường.',
        };
      }
      case 'step5_draft': {
        let faultText = 'Không có sự cố ở bước soạn nháp và hậu kiểm.';
        let fallbackText = cu.draft_engine
          ? `Đang chạy: ${cu.draft_engine}${cu.safety_envelope ? ` • ${cu.safety_envelope}` : ''}`
          : 'Sinh nháp LLM + kiểm tra hậu kiểm (Hard Gates, Order DB, chống hứa tiền).';

        if (doubleIntentDown) {
          faultText = 'Thiếu kết quả phân loại ý định đáng tin cậy từ bước 3.';
          fallbackText = `Khóa an toàn (ESCALATE_HUMAN): dùng mẫu xin lỗi & đẩy phiếu lên nhân viên${liveAction ? ` [Thực tế: ${liveAction}]` : ''}.`;
        } else if (ragDown) {
          faultText = 'Không truy xuất được chính sách từ RAG (:8002).';
          fallbackText = `Không để LLM tự bịa quy định; chuyển phiếu kiểm tra thủ công${liveAction ? ` [Thực tế: ${liveAction}]` : ''}.`;
        } else if (llmDown) {
          faultText = 'External LLM API ngừng phản hồi ở khâu soạn câu trả lời.';
          fallbackText = 'Chuyển sang Template CSKH & trích xuất câu gốc trực tiếp từ chính sách + dữ liệu đơn thật.';
        } else if (convDown) {
          faultText = 'Conversation Service (:8006) sập.';
          fallbackText = 'Gateway Fallback dựng bản nháp đơn lượt trực tiếp từ Intent, Order & RAG.';
        }

        return {
          title: '5. Soạn nháp & Guardrail',
          mode: nodeModes.step5_draft,
          healthLine: liveAction ? `Action: ${liveAction}` : 'Runtime Safety Envelope',
          faultText,
          fallbackText,
        };
      }
      case 'step6_reply': {
        return {
          title: '6. Phản hồi về UI',
          mode: nodeModes.step6_reply,
          healthLine: probeResp ? 'HTTP 200 OK' : 'Luôn giữ tuyến phản hồi',
          faultText:
            activeFaults.length > 0
              ? `Hệ thống đang chịu ${activeFaults.length} sự cố: ${activeFaults.join(', ')}.`
              : 'Không có sự cố nào đang kích hoạt.',
          fallbackText:
            activeFaults.length > 0
              ? 'Vẫn trả HTTP 200 về giao diện (kèm cảnh báo cho nhân viên), không sập trắng trang.'
              : 'Trả bản nháp chuẩn và gợi ý thao tác bình thường.',
        };
      }
      case 'aux_doc': {
        const dSvc = svc('document_service');
        return {
          title: 'Document Service (:8004)',
          mode: nodeModes.aux_doc,
          healthLine: dSvc ? `${dSvc.status} • ${dSvc.latency_ms} ms` : '—',
          faultText: docDown
            ? 'document_service (:8004) sập (HTTP 503 ở các API quản lý & cập nhật chính sách).'
            : 'Không có sự cố. Đang phục vụ chỉnh sửa & đồng bộ chính sách.',
          fallbackText: docDown
            ? 'Cô lập sự cố: chỉ tạm ngừng sửa/thêm policy mới; luồng chat khách hàng ở trên vẫn chạy bình thường nhờ chỉ mục BM25 trong RAM của :8002.'
            : 'Đồng bộ thay đổi chính sách sang RAG Service bình thường.',
        };
      }
    }
  }, [
    activeFaults,
    cbState.failure_count,
    cbState.state,
    cbState.total_trips,
    cbTrippedOrOpen,
    convDown,
    docDown,
    doubleIntentDown,
    intentDown,
    llmDown,
    mlDown,
    nodeModes,
    orderDown,
    probeResp,
    ragDown,
    selectedNodeId,
    serviceMap,
  ]);

  const isBusy = busyAction !== null;

  return (
    <div className="p-5 sm:p-6 space-y-5">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <Zap className="w-5 h-5 text-amber-500" />
            <h2 className="text-lg font-bold text-slate-950">Mô phỏng Sự cố Thật</h2>
            {overallMode === 'normal' ? (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                <CheckCircle2 className="w-3.5 h-3.5" /> Bình thường
              </span>
            ) : overallMode === 'fallback' ? (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-300">
                <AlertTriangle className="w-3.5 h-3.5" /> Đang chạy Dự phòng ({activeFaults.length} lỗi)
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-800 border border-rose-300">
                <ShieldAlert className="w-3.5 h-3.5" /> Khóa An toàn ({activeFaults.length} lỗi)
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>
              Circuit Breaker:{' '}
              <strong className={cbState.state === 'CLOSED' ? 'text-emerald-700' : 'text-amber-700 font-bold'}>
                {cbState.state}
              </strong>{' '}
              ({cbState.failure_count}/3 • trips={cbState.total_trips})
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => syncLiveStatus()}
            disabled={isBusy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busyAction === 'scan' ? 'animate-spin' : ''}`} />
            Quét Health
          </button>
          <button
            type="button"
            onClick={handleResetAll}
            disabled={isBusy || (activeFaults.length === 0 && cbState.state === 'CLOSED')}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-45 text-white text-xs font-semibold cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Khôi phục tất cả
          </button>
        </div>
      </div>

      {opError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {opError}
        </div>
      )}

      {/* Fault Toggles & Multi-Fault Presets */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-bold text-slate-800">1. Bật / Tắt từng sự cố (có thể bật chồng nhiều lỗi):</span>
          <span className="text-[11px] text-slate-500">Tác động trực tiếp lên các container đang chạy</span>
        </div>

        <div className="flex flex-wrap gap-2">
          {FAULT_BUTTONS.map((fb) => {
            const on = activeSet.has(fb.id);
            const loadingThis = busyAction === fb.id;
            return (
              <button
                key={fb.id}
                type="button"
                disabled={isBusy}
                onClick={() => handleToggleFault(fb.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition-all cursor-pointer ${
                  on
                    ? 'border-amber-500 bg-amber-100 text-amber-950 shadow-xs'
                    : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                }`}
              >
                <span className={`w-2 h-2 rounded-full ${on ? 'bg-amber-600 animate-pulse' : 'bg-slate-300'}`} />
                <span>{fb.label}</span>
                {fb.port && <span className="font-mono text-[11px] opacity-75">{fb.port}</span>}
                {loadingThis && <RefreshCw className="w-3 h-3 animate-spin" />}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-200/70">
          <span className="text-[11px] font-semibold text-slate-500">Tổ hợp hay gặp:</span>
          {COMPOUND_PRESETS.map((pr) => (
            <button
              key={pr.id}
              type="button"
              disabled={isBusy}
              onClick={() => handleApplyPreset(pr.id, pr.faults)}
              className="px-2.5 py-1 rounded-md border border-slate-200 bg-white hover:bg-blue-50 hover:border-blue-300 text-[11px] font-medium text-slate-700 cursor-pointer"
            >
              {pr.label}
            </button>
          ))}
        </div>
      </div>

      {/* Fixed Pipeline Flow Diagram */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-blue-600" />
            <span className="text-xs font-bold text-slate-900">
              2. Sơ đồ Luồng Xử lý Cố định (Bấm vào từng ô để xem Lỗi & Thay thế)
            </span>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-slate-600">
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Chính
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Dự phòng
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-rose-500" /> Khóa an toàn
            </span>
          </div>
        </div>

        {/* Bypass Track when Conversation Service (:8006) fails / Circuit Breaker trips */}
        {(convDown || cbTrippedOrOpen) && (
          <div className="rounded-xl border-2 border-dashed border-amber-400 bg-amber-50/70 px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-950">
            <span className="font-semibold">
              ⚡ Đường vòng Gateway Fallback: Bước 1 nhảy thẳng sang Bước 3, bỏ qua Ô 2 (:8006)
            </span>
            <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-amber-200/70 font-bold">
              Circuit Breaker: {cbState.state} ({cbState.failure_count}/3)
            </span>
          </div>
        )}

        {/* Horizontal 6-Step Main Pipeline */}
        <div className="overflow-x-auto pb-1">
          <div className="min-w-[760px] flex items-center gap-2">
            {/* Step 1: Gateway */}
            <button
              type="button"
              onClick={() => setSelectedNodeId('step1_gateway')}
              className={`flex-1 rounded-xl border p-2.5 text-left cursor-pointer transition-all ${nodeCardClass(
                nodeModes.step1_gateway,
                selectedNodeId === 'step1_gateway'
              )}`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold">1. Gateway</span>
                {nodeStatusIcon(nodeModes.step1_gateway)}
              </div>
              <div className="font-mono text-[10.5px] opacity-75">:8000</div>
            </button>

            <ArrowRight className="w-4 h-4 text-slate-400 shrink-0" />

            {/* Step 2: Conversation */}
            <button
              type="button"
              onClick={() => setSelectedNodeId('step2_conv')}
              className={`flex-1 rounded-xl border p-2.5 text-left cursor-pointer transition-all ${
                convDown ? 'border-dashed ' : ''
              }${nodeCardClass(nodeModes.step2_conv, selectedNodeId === 'step2_conv')}`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold">2. Hội thoại</span>
                {nodeStatusIcon(nodeModes.step2_conv)}
              </div>
              <div className="font-mono text-[10.5px] opacity-75">
                {convDown ? 'Đang đi vòng' : ':8006'}
              </div>
            </button>

            <ArrowRight className="w-4 h-4 text-slate-400 shrink-0" />

            {/* Step 3: Intent */}
            <button
              type="button"
              onClick={() => setSelectedNodeId('step3_intent')}
              className={`flex-1 rounded-xl border p-2.5 text-left cursor-pointer transition-all ${nodeCardClass(
                nodeModes.step3_intent,
                selectedNodeId === 'step3_intent'
              )}`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold">3. Ý định</span>
                {nodeStatusIcon(nodeModes.step3_intent)}
              </div>
              <div className="font-mono text-[10.5px] opacity-75">
                {intentDown || (llmDown && mlDown) ? 'Khóa' : llmDown ? 'ML nội bộ' : ':8005 • LLM'}
              </div>
            </button>

            <ArrowRight className="w-4 h-4 text-slate-400 shrink-0" />

            {/* Step 4: Parallel 4a Order DB + 4b RAG */}
            <div className="flex-[1.2] flex flex-col gap-2">
              <button
                type="button"
                onClick={() => setSelectedNodeId('step4a_order')}
                className={`rounded-xl border px-2.5 py-1.5 text-left cursor-pointer transition-all ${nodeCardClass(
                  nodeModes.step4a_order,
                  selectedNodeId === 'step4a_order'
                )}`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-bold">4a. Order DB</span>
                  {nodeStatusIcon(nodeModes.step4a_order)}
                </div>
                <div className="font-mono text-[10px] opacity-75">
                  {orderDown ? (convDown ? 'Mất kết nối' : 'Kho nội bộ') : ':8003'}
                </div>
              </button>

              <button
                type="button"
                onClick={() => setSelectedNodeId('step4b_rag')}
                className={`rounded-xl border px-2.5 py-1.5 text-left cursor-pointer transition-all ${nodeCardClass(
                  nodeModes.step4b_rag,
                  selectedNodeId === 'step4b_rag'
                )}`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-bold">4b. RAG Policy</span>
                  {nodeStatusIcon(nodeModes.step4b_rag)}
                </div>
                <div className="font-mono text-[10px] opacity-75">{ragDown ? 'Trống nguồn' : ':8002'}</div>
              </button>
            </div>

            <ArrowRight className="w-4 h-4 text-slate-400 shrink-0" />

            {/* Step 5: Draft & Guardrail */}
            <button
              type="button"
              onClick={() => setSelectedNodeId('step5_draft')}
              className={`flex-1 rounded-xl border p-2.5 text-left cursor-pointer transition-all ${nodeCardClass(
                nodeModes.step5_draft,
                selectedNodeId === 'step5_draft'
              )}`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold">5. Soạn nháp</span>
                {nodeStatusIcon(nodeModes.step5_draft)}
              </div>
              <div className="font-mono text-[10.5px] opacity-75">
                {doubleIntentDown || ragDown ? 'ESCALATE' : llmDown ? 'Template' : 'LLM + Guard'}
              </div>
            </button>

            <ArrowRight className="w-4 h-4 text-slate-400 shrink-0" />

            {/* Step 6: Response */}
            <button
              type="button"
              onClick={() => setSelectedNodeId('step6_reply')}
              className={`flex-1 rounded-xl border p-2.5 text-left cursor-pointer transition-all ${nodeCardClass(
                nodeModes.step6_reply,
                selectedNodeId === 'step6_reply'
              )}`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-bold">6. Phản hồi</span>
                {nodeStatusIcon(nodeModes.step6_reply)}
              </div>
              <div className="font-mono text-[10.5px] opacity-75">HTTP 200</div>
            </button>
          </div>
        </div>

        {/* Side Isolated Branch: Document Service */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs">
          <div className="flex items-center gap-2">
            <span className="text-[11px] text-slate-500">Nhánh quản trị tách biệt:</span>
            <button
              type="button"
              onClick={() => setSelectedNodeId('aux_doc')}
              className={`inline-flex items-center gap-2 px-3 py-1 rounded-lg border text-xs font-semibold cursor-pointer transition-all ${nodeCardClass(
                nodeModes.aux_doc,
                selectedNodeId === 'aux_doc'
              )}`}
            >
              {nodeStatusIcon(nodeModes.aux_doc)}
              <span>Document (:8004)</span>
              <span className="font-normal opacity-75">→ RAG :8002 (sync)</span>
            </button>
          </div>
          <span className="text-[11px] text-slate-400">Hỏng nhánh này không làm gián đoạn chat ở luồng trên</span>
        </div>

        {/* Selected Node Inspector: Strictly 2 Boxes (Fault + Fallback) */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {nodeStatusIcon(inspectorData.mode)}
              <span className="text-sm font-bold text-slate-950">{inspectorData.title}</span>
            </div>
            <span className="font-mono text-[11px] text-slate-500">{inspectorData.healthLine}</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Sự cố đang xảy ra</div>
              <p className="text-xs text-slate-900 leading-relaxed">{inspectorData.faultText}</p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-wide text-blue-700">
                Phương án thay thế đang chạy
              </div>
              <p className="text-xs text-slate-900 leading-relaxed">{inspectorData.fallbackText}</p>
            </div>
          </div>
        </div>
      </div>

      {/* Live Query Tester During Fault */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-bold text-slate-900">3. Gửi câu hỏi thử ngay trong lúc đang sập</span>
          <div className="flex flex-wrap gap-1.5">
            {SAMPLE_QUERIES.map((sq) => (
              <button
                key={sq.label}
                type="button"
                onClick={() => setProbeQuery(sq.query)}
                className="px-2.5 py-1 rounded-md border border-slate-200 bg-slate-50 hover:bg-blue-50 text-[11px] font-medium text-slate-700 cursor-pointer"
              >
                {sq.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-2">
          <input
            value={probeQuery}
            onChange={(e) => setProbeQuery(e.target.value)}
            placeholder="Nhập câu hỏi khách hàng..."
            className="flex-1 px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <button
            type="button"
            disabled={isBusy || !probeQuery.trim()}
            onClick={() => handleSendProbe(1)}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold cursor-pointer shrink-0"
          >
            {busyAction === 'probe_1x' ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            Gửi thử 1 câu
          </button>
          <button
            type="button"
            disabled={isBusy || !probeQuery.trim()}
            onClick={() => handleSendProbe(3)}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-60 text-white text-xs font-semibold cursor-pointer shrink-0"
          >
            {busyAction === 'probe_3x' ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            Gửi 3 lần (Mở Circuit Breaker)
          </button>
        </div>

        {probeRunNote && <p className="text-[11px] text-amber-800 font-medium">{probeRunNote}</p>}

        {probeResp && (
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold text-[11px]">
                HTTP 200
              </span>
              {probeLatencyMs !== null && (
                <span className="font-mono text-[11px] text-slate-600">{probeLatencyMs} ms</span>
              )}
              <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-mono text-[11px]">
                Intent: <strong>{probeResp.intent?.intent}</strong> ({probeResp.intent?.model_name})
              </span>
              <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-mono text-[11px]">
                Guardrail: <strong>{probeResp.guardrail?.action_type}</strong>
              </span>
              {probeResp.circuit_breaker_tripped && (
                <span className="px-2 py-0.5 rounded bg-amber-100 border border-amber-300 text-amber-900 font-mono text-[11px] font-bold">
                  Circuit Breaker Tripped
                </span>
              )}
            </div>

            {probeResp.components_used && Object.keys(probeResp.components_used).length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(probeResp.components_used).map(([k, v]) => (
                  <span
                    key={k}
                    className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[11px] text-slate-700"
                  >
                    <span className="font-mono text-slate-400">{k}:</span> {v}
                  </span>
                ))}
              </div>
            )}

            <div className="rounded-lg border border-slate-200 bg-white p-3 text-slate-800 whitespace-pre-wrap leading-relaxed">
              {probeResp.draft_text || '(Trống)'}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
