import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  CornerUpLeft,
  Edit2,
  Eye,
  FileText,
  RotateCcw,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
import { formatIntentConfidenceLabel, resolveSessionAttentionStatus, resolveSessionBadges } from '../../../lib/chat-helpers';
import { Card } from '../../../components/ui/Card';
import { Badge } from '../../../components/ui/Badge';
import { OrderDetailsCard } from '../../../components/orders/OrderDetailsCard';
import {
  ChatMessage,
  ConversationSession,
  CustomerOrderRecord,
  CustomerProfile,
  GatewayResponse,
  PendingDraftItem,
  RetrievedDocument,
} from '../../../types';
import { DEFAULT_WAITING_ACK } from '../constants';
import { OrderQuickApprovalCard } from './OrderQuickApprovalCard';
import { renderTextWithPolicyLinks } from './PolicyTextRenderer';

interface CopilotWorkbenchPanelProps {
  width: number;
  activeSession: ConversationSession | null;
  currentCustomer: CustomerProfile;
  messages: ChatMessage[];
  copilotResponse: GatewayResponse | null | undefined;
  editedDraft: string;
  hasPendingCopilot: boolean;
  hasUnrespondedCustomerMsg: boolean;
  isLoading: boolean;
  isSessionGenerating: boolean;
  draftMode: 'preview' | 'edit';
  showAnalysisDetails: boolean;
  customerOrders: CustomerOrderRecord[];
  actionDecisionReason: string;
  isDecidingOrderAction: boolean;
  orderActionFeedback: string | null;
  onChangeDraftMode: (mode: 'preview' | 'edit') => void;
  onToggleAnalysisDetails: () => void;
  onUpdateDraft: (val: string) => void;
  onApproveDraft: () => void;
  onDismissDraft: () => void;
  onSelectQueuedDraft: (item: PendingDraftItem) => void;
  onManualRequestResponse: () => void;
  onOpenPolicyDoc: (docId: string, citations?: RetrievedDocument[]) => void;
  onViewPolicy: (policy: RetrievedDocument) => void;
  onChangeActionDecisionReason: (val: string) => void;
  onDecideOrderAction: (decision: 'APPROVE' | 'REJECT') => void;
}

type RightSectionKey = 'analysis' | 'pendingAction' | 'toolOrder' | 'citations' | 'customerOrders';

const FAULT_SHORT_NAMES: Record<string, string> = {
  conversation_service_down: 'Hội thoại (:8006)',
  intent_service_down: 'Intent (:8005)',
  external_llm_down: 'External LLM API',
  intent_ml_unavailable: 'ML Intent',
  rag_service_down: 'RAG (:8002)',
  document_service_down: 'Document (:8004)',
  telemetry_service_down: 'Order DB (:8003)',
};

const isFallbackComponentLabel = (val?: string) =>
  Boolean(
    val &&
      /fallback|unavailable|không khả dụng|template|can thiệp|cảnh báo|direct policy|gateway fallback/i.test(val)
  );

export const CopilotWorkbenchPanel: React.FC<CopilotWorkbenchPanelProps> = ({
  width,
  activeSession,
  currentCustomer,
  messages,
  copilotResponse,
  editedDraft,
  hasPendingCopilot,
  hasUnrespondedCustomerMsg,
  isLoading,
  isSessionGenerating,
  draftMode,
  showAnalysisDetails,
  customerOrders,
  actionDecisionReason,
  isDecidingOrderAction,
  orderActionFeedback,
  onChangeDraftMode,
  onToggleAnalysisDetails,
  onUpdateDraft,
  onApproveDraft,
  onDismissDraft,
  onSelectQueuedDraft,
  onManualRequestResponse,
  onOpenPolicyDoc,
  onViewPolicy,
  onChangeActionDecisionReason,
  onDecideOrderAction,
}) => {
  const [expandedCitationIds, setExpandedCitationIds] = useState<Record<string, boolean>>({});
  // Master collapse toggle covering EVERYTHING in the right panel below "Bản nháp Đề xuất cho Nhân viên"
  const [isSupplementaryCollapsed, setIsSupplementaryCollapsed] = useState<boolean>(false);
  // Individual collapse states for each card below the draft box
  const [collapsedSections, setCollapsedSections] = useState<Record<RightSectionKey, boolean>>({
    analysis: false,
    pendingAction: false,
    toolOrder: false,
    citations: false,
    customerOrders: false,
  });

  // Live fault banner + Intent 👍/👎 Continual Learning CSV state
  const [activeFaults, setActiveFaults] = useState<string[]>([]);
  const [cbTrippedFromOps, setCbTrippedFromOps] = useState(false);
  const [resettingFaults, setResettingFaults] = useState(false);
  const [intentFeedbackById, setIntentFeedbackById] = useState<Record<string, 'LIKE' | 'DISLIKE' | null>>({});
  const [savingIntentFbId, setSavingIntentFbId] = useState<string | null>(null);
  const [intentFbError, setIntentFbError] = useState<string | null>(null);
  const [togglingHandover, setTogglingHandover] = useState(false);
  const [handoverNote, setHandoverNote] = useState<string | null>(null);

  const componentsUsed = copilotResponse?.components_used || {};
  const hasAnyFallbackComponent =
    Boolean(copilotResponse?.circuit_breaker_tripped) ||
    cbTrippedFromOps ||
    isFallbackComponentLabel(componentsUsed.intent_classifier) ||
    isFallbackComponentLabel(componentsUsed.retrieval_engine) ||
    isFallbackComponentLabel(componentsUsed.draft_engine) ||
    isFallbackComponentLabel(componentsUsed.safety_envelope);

  useEffect(() => {
    let mounted = true;
    const checkFaults = async () => {
      try {
        const res = await apiClient.getRuntimeFaults();
        if (!mounted) return;
        setActiveFaults(res?.active_faults || []);
        const cb = res?.circuit_breakers?.conversation_service;
        setCbTrippedFromOps(Boolean(cb && cb.state !== 'CLOSED'));
      } catch {
        // Silent background check
      }
    };
    checkFaults();
    const timer = setInterval(checkFaults, 5000);
    return () => {
      mounted = false;
      clearInterval(timer);
    };
  }, [copilotResponse?.interaction_id]);

  const handleResetFaultsFromChat = async () => {
    setResettingFaults(true);
    try {
      await apiClient.resetAllRuntimeFaults();
      setActiveFaults([]);
      setCbTrippedFromOps(false);
    } catch {
      // Ignore transient errors
    } finally {
      setResettingFaults(false);
    }
  };

  const handleIntentFeedback = async (interactionId: string, nextChoice: 'LIKE' | 'DISLIKE') => {
    const current = intentFeedbackById[interactionId] || null;
    const target: 'LIKE' | 'DISLIKE' | null = current === nextChoice ? null : nextChoice;
    setSavingIntentFbId(interactionId);
    setIntentFbError(null);
    try {
      await apiClient.submitIntentFeedback(interactionId, target);
      setIntentFeedbackById((prev) => ({ ...prev, [interactionId]: target }));
    } catch (err) {
      setIntentFbError(err instanceof Error ? err.message : 'Chưa lưu được đánh giá intent');
    } finally {
      setSavingIntentFbId(null);
    }
  };

  const activeQueuedItem = activeSession?.pendingDrafts?.find(
    (d) =>
      d.interactionId ===
      (activeSession.activeDraftInteractionId || copilotResponse?.interaction_id)
  );
  const latestCustMsg = [...messages].reverse().find((m) => m.role === 'customer');
  const quotedQuestion =
    activeQueuedItem?.customerQuestion ||
    copilotResponse?.customer_question ||
    latestCustMsg?.content;

  const toggleCitationExpand = (docId: string) => {
    setExpandedCitationIds((prev) => ({ ...prev, [docId]: !prev[docId] }));
  };

  const toggleSection = (key: RightSectionKey) => {
    setCollapsedSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleToggleAllSupplementary = () => {
    setIsSupplementaryCollapsed((prev) => {
      const next = !prev;
      setCollapsedSections({
        analysis: next,
        pendingAction: next,
        toolOrder: next,
        citations: next,
        customerOrders: next,
      });
      return next;
    });
  };

  const citationsCount = copilotResponse?.citations?.length || 0;
  const hasPendingAction = Boolean(copilotResponse?.pending_action);
  const badgeInputs = {
    hasPendingDraft: hasPendingCopilot,
    isLiveChat: activeSession?.isLiveChat ?? copilotResponse?.is_live_chat,
    needsReconciliation: activeSession?.needsReconciliation,
    needsAttention: activeSession?.needsAttention,
    guardrailAction: copilotResponse?.guardrail?.action_type,
    predictedIntent: copilotResponse?.intent?.intent,
    generationMode: copilotResponse?.generation_mode,
    hasPendingOrderAction: hasPendingAction,
  };
  const activeBadges = resolveSessionBadges(badgeInputs);
  const attentionStatus = resolveSessionAttentionStatus(badgeInputs);

  const handleTurnOffLiveChat = async () => {
    if (!activeSession?.sessionId) return;
    setTogglingHandover(true);
    setHandoverNote(null);
    try {
      const ok = await apiClient.toggleHandover(activeSession.sessionId, false);
      setHandoverNote(
        ok
          ? 'Đã bật lại gợi ý AI Copilot cho các lượt nhắn tiếp theo.'
          : 'Không cập nhật được trạng thái Chat trực tiếp.'
      );
    } finally {
      setTogglingHandover(false);
    }
  };

  return (
    <div
      data-tour="copilot-workbench"
      style={{ width: `${width}px` }}
      className="flex-shrink-0 flex flex-col space-y-3 overflow-y-auto overscroll-contain pr-0.5"
    >
      {/* LIVE REAL-FAULT BANNER */}
      {(activeFaults.length > 0 || copilotResponse?.circuit_breaker_tripped) && (
        <div className="rounded-xl border border-amber-400 bg-amber-50 px-3 py-2.5 text-xs text-amber-950 flex items-start justify-between gap-2 shadow-2xs">
          <div className="flex items-start gap-2 min-w-0">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div className="min-w-0 space-y-0.5">
              <div className="font-bold">
                Đang có sự cố thật — Hệ thống chạy Fallback dự phòng
              </div>
              <div className="text-[11px] text-amber-800 truncate">
                {activeFaults.length > 0
                  ? activeFaults.map((fid) => FAULT_SHORT_NAMES[fid] || fid).join(' • ')
                  : 'Circuit Breaker Gateway đang mở mạch (OPEN)'}
              </div>
            </div>
          </div>
          {activeFaults.length > 0 && (
            <button
              type="button"
              disabled={resettingFaults}
              onClick={handleResetFaultsFromChat}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-[11px] font-semibold shrink-0 cursor-pointer disabled:opacity-60"
            >
              <RotateCcw className="w-3 h-3" />
              <span>Khôi phục</span>
            </button>
          )}
        </div>
      )}

      {/* TOP CARD: Always visible & never collapsed — Bản nháp Đề xuất cho Nhân viên */}
      {hasPendingCopilot ? (
        <Card title="Bản nháp Đề xuất cho Nhân viên" dataTour="copilot-draft-card">
          {activeSession?.pendingDrafts && activeSession.pendingDrafts.length > 1 && (
            <div className="mb-2.5 p-2 rounded-xl bg-blue-50 border border-blue-200 text-[11px] text-blue-900 space-y-1.5">
              <div className="flex items-center justify-between font-semibold">
                <span>Hàng đợi bản nháp: {activeSession.pendingDrafts.length} câu chưa duyệt</span>
                <span className="text-[10px] bg-blue-600 text-white px-1.5 py-0.5 rounded-full">
                  FIFO khóa bản nháp đang xem
                </span>
              </div>
              <div className="flex flex-wrap gap-1">
                {activeSession.pendingDrafts.map((qItem, qIdx) => {
                  const isCurrent =
                    qItem.interactionId ===
                    (activeSession.activeDraftInteractionId || copilotResponse?.interaction_id);
                  return (
                    <button
                      key={qItem.interactionId}
                      type="button"
                      onClick={() => onSelectQueuedDraft(qItem)}
                      className={`px-2 py-0.5 rounded-lg border text-[10px] font-semibold cursor-pointer transition-colors ${
                        isCurrent
                          ? 'bg-blue-600 text-white border-blue-600'
                          : 'bg-white text-blue-700 border-blue-200 hover:bg-blue-100'
                      }`}
                      title={qItem.customerQuestion || `Câu hỏi #${qIdx + 1}`}
                    >
                      Câu #{qIdx + 1}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {quotedQuestion && (
            <div className="mb-2.5 px-3 py-2 rounded-xl bg-slate-100/90 border border-slate-200/90 text-[11px] text-slate-600 flex items-start gap-1.5 opacity-90">
              <CornerUpLeft className="w-3.5 h-3.5 text-blue-600 shrink-0 mt-0.5" />
              <div className="min-w-0 flex-1">
                <span className="font-semibold text-slate-700 block">
                  Đang trả lời câu hỏi của {currentCustomer.name}:
                </span>
                <p className="italic text-slate-600 line-clamp-2 mt-0.5">"{quotedQuestion}"</p>
              </div>
            </div>
          )}

          {(copilotResponse?.guardrail?.violations?.length ||
            copilotResponse?.guardrail?.hallucination_detected ||
            (copilotResponse?.agent_guidance &&
              copilotResponse.guardrail?.action_type !== 'PROCEED_TO_LLM' &&
              copilotResponse.guardrail?.action_type !== 'CHITCHAT_RESPONSE')) &&
            (() => {
              const isLiveChatBanner = activeBadges.some((b) => b.kind === 'live_chat');
              const hasReconInLiveChat = isLiveChatBanner && activeBadges.some((b) => b.kind === 'needs_reconciliation');
              const isSoftGroundingWarning = Boolean(
                copilotResponse?.guardrail?.allow_llm &&
                  (copilotResponse?.guardrail?.hallucination_detected ||
                    (copilotResponse?.guardrail?.violations?.length ?? 0) > 0)
              );
              const violations = copilotResponse?.guardrail?.violations || [];
              const groundTruthHints = copilotResponse?.guardrail?.ground_truth_hints || [];
              return (
                <div
                  className={`mb-2.5 p-2.5 rounded-xl border text-[11px] space-y-1.5 ${
                    isLiveChatBanner
                      ? 'bg-blue-50 border-blue-300 text-blue-950'
                      : isSoftGroundingWarning
                        ? 'bg-amber-50 border-amber-300 text-amber-950'
                        : 'bg-rose-50 border-rose-200 text-rose-900'
                  }`}
                >
                  {copilotResponse?.agent_guidance && (
                    <p className="font-semibold leading-snug">{copilotResponse.agent_guidance}</p>
                  )}
                  {hasReconInLiveChat && (
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 text-[10px] font-bold">
                      ⚠️ Kèm yêu cầu cần đối soát đơn / hoàn tiền
                    </span>
                  )}
                  {isLiveChatBanner && activeSession?.sessionId && (
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      <button
                        type="button"
                        disabled={togglingHandover}
                        onClick={handleTurnOffLiveChat}
                        className="px-2 py-1 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-[10px] font-semibold cursor-pointer"
                      >
                        {togglingHandover ? 'Đang cập nhật...' : 'Bật lại gợi ý AI cho phiên này'}
                      </button>
                      {handoverNote && <span className="text-[10px] text-blue-800">{handoverNote}</span>}
                    </div>
                  )}
                  {violations.length > 0 && (
                    <div className="space-y-0.5">
                      <p
                        className={`font-semibold text-[10px] ${
                          isSoftGroundingWarning ? 'text-amber-800' : 'text-rose-800'
                        }`}
                      >
                        Điểm cần kiểm tra trong bản nháp:
                      </p>
                      {violations.map((v, idx) => (
                        <p
                          key={idx}
                          className={`text-[10px] ${
                            isSoftGroundingWarning ? 'text-amber-800' : 'text-rose-700'
                          }`}
                        >
                          • {v}
                        </p>
                      ))}
                    </div>
                  )}
                  {groundTruthHints.length > 0 && (
                    <div className="p-2 rounded-lg bg-white/90 border border-emerald-200 text-emerald-950 space-y-0.5">
                      <p className="font-semibold text-[10px] text-emerald-800">
                        Dữ liệu chuẩn 100% để đối chiếu:
                      </p>
                      {groundTruthHints.map((hint, idx) => (
                        <p key={idx} className="text-[10px] leading-snug text-emerald-900">
                          • {hint}
                        </p>
                      ))}
                    </div>
                  )}
                </div>
              );
            })()}

          {copilotResponse && (
            <div className="mb-2.5 p-2 bg-amber-50 rounded-lg border border-amber-100 text-[11px] text-amber-800">
              <span className="font-semibold block mb-0.5">Câu chờ chuẩn đã áp dụng:</span>
              <i>"{copilotResponse.customer_acknowledgement || DEFAULT_WAITING_ACK}"</i>
            </div>
          )}

          <div className="mb-2 flex flex-wrap items-center justify-between gap-1.5 border-b border-slate-100 pb-2">
            <div className="flex items-center gap-1 bg-slate-100 p-0.5 rounded-lg text-xs shrink-0">
              <button
                type="button"
                onClick={() => onChangeDraftMode('preview')}
                className={`px-2 py-1 rounded-md font-semibold transition-all cursor-pointer flex items-center gap-1 whitespace-nowrap ${
                  draftMode === 'preview'
                    ? 'bg-white text-blue-700 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Eye className="w-3 h-3" />
                <span>Xem bản thảo</span>
              </button>
              <button
                type="button"
                onClick={() => onChangeDraftMode('edit')}
                className={`px-2 py-1 rounded-md font-semibold transition-all cursor-pointer flex items-center gap-1 whitespace-nowrap ${
                  draftMode === 'edit'
                    ? 'bg-white text-blue-700 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Edit2 className="w-3 h-3" />
                <span>Chỉnh sửa</span>
              </button>
            </div>
            <span className="text-[10px] text-slate-400 font-medium whitespace-nowrap">
              {draftMode === 'preview' ? 'Nhấp POL để tra cứu' : 'Sửa trực tiếp'}
            </span>
          </div>

          {draftMode === 'preview' ? (
            <div className="mb-2.5 p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs leading-relaxed max-h-56 overflow-y-auto whitespace-pre-wrap text-slate-800 font-sans shadow-inner">
              {renderTextWithPolicyLinks(editedDraft, copilotResponse?.citations, onOpenPolicyDoc)}
            </div>
          ) : (
            <textarea
              value={editedDraft}
              onChange={(e) => onUpdateDraft(e.target.value)}
              rows={6}
              className="w-full mb-2.5 p-3 rounded-xl border border-blue-400 ring-2 ring-blue-500/10 text-xs leading-relaxed focus:outline-none font-sans"
              placeholder="Nội dung bản nháp..."
              autoFocus
            />
          )}

          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={onApproveDraft}
              className="flex-1 py-2 px-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors shadow-sm cursor-pointer"
            >
              <CheckCircle className="w-4 h-4" />
              <span>Duyệt &amp; Gửi Khách Hàng</span>
            </button>
            <button
              type="button"
              onClick={onDismissDraft}
              className="py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-semibold transition-colors cursor-pointer"
            >
              Bỏ qua
            </button>
          </div>
        </Card>
      ) : isLoading ? (
        <div
          data-tour="copilot-draft-card"
          className="flex flex-col items-center justify-center text-center p-7 bg-white rounded-2xl border border-blue-200/80 shadow-xs"
        >
          <div className="w-9 h-9 mb-3 rounded-full border-2 border-blue-600 border-t-transparent animate-spin" />
          <p className="text-sm font-bold text-slate-800">Copilot đang soạn thảo bản nháp...</p>
          <p className="text-xs mt-1 text-slate-500 max-w-xs">
            Đang phân tích ý định, tra cứu RAG và kiểm định an toàn tài chính. Câu chờ chuẩn đã được hiển thị cho khách hàng.
          </p>
          <div className="mt-3 flex items-center gap-2 text-[11px] text-blue-600 font-semibold bg-blue-50 px-3 py-1.5 rounded-full border border-blue-100">
            <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping"></span>
            <span>Đang kết nối LLM ({currentCustomer.name})</span>
          </div>
        </div>
      ) : (
        <div
          data-tour="copilot-draft-card"
          className="flex flex-col items-center justify-center text-center p-6 bg-white rounded-2xl border border-slate-200 text-slate-500"
        >
          <p className="text-sm font-bold text-slate-800">Khung làm việc AI Copilot</p>
          <p className="text-xs mt-1 text-slate-500 max-w-xs leading-relaxed">
            Khi khách hàng gửi câu hỏi (từ trang <b>/customer</b> hoặc tại đây), AI Copilot sẽ tự động phân tích ý định, kiểm tra chốt chặn an toàn và soạn sẵn bản nháp tại đây để nhân viên duyệt gửi.
          </p>
          {hasUnrespondedCustomerMsg && !hasPendingCopilot && !isSessionGenerating && (
            <button
              type="button"
              onClick={onManualRequestResponse}
              disabled={isSessionGenerating}
              className="mt-3 flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed text-white rounded-xl text-xs font-semibold transition-all shadow-sm cursor-pointer"
            >
              <span>Kích hoạt Copilot cho tin nhắn gần nhất</span>
            </button>
          )}
        </div>
      )}

      {/* MASTER COLLAPSE CONTROL + SUPPLEMENTARY SECTION */}
      <div data-tour="copilot-supplementary-section" className="space-y-3">
        <div
          data-tour="copilot-supplementary-bar"
          className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-100/90 border border-slate-200 text-xs"
        >
          <div className="min-w-0 flex items-center gap-1.5 flex-wrap">
            <span className="font-bold text-slate-700 text-[11px]">
              Phân tích &amp; Thông tin bổ trợ
            </span>
            <span className="text-[10px] text-slate-500">
              ({customerOrders.length} đơn{citationsCount > 0 ? ` • ${citationsCount} CS` : ''})
            </span>
            {hasPendingAction && (
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-300">
                Cần duyệt đơn
              </span>
            )}
            {hasPendingCopilot && hasAnyFallbackComponent && (
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-amber-200 text-amber-950 border border-amber-300">
                ⚡ Fallback
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={handleToggleAllSupplementary}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-blue-50 border border-slate-200 hover:border-blue-300 text-slate-700 hover:text-blue-700 text-[11px] font-semibold transition-colors cursor-pointer shrink-0"
            title="Thu gọn hoặc mở rộng toàn bộ phần phân tích, đơn hàng và chính sách bên dưới bản nháp"
          >
            <span>{isSupplementaryCollapsed ? 'Mở rộng tất cả' : 'Thu gọn tất cả'}</span>
            {isSupplementaryCollapsed ? (
              <ChevronDown className="w-3.5 h-3.5" />
            ) : (
              <ChevronUp className="w-3.5 h-3.5" />
            )}
          </button>
        </div>

        {/* ALL SUPPLEMENTARY RIGHT-PANEL CARDS (Collapsed together by Master Toggle OR individually) */}
        {!isSupplementaryCollapsed && (
          <div className="space-y-3">
            {hasPendingCopilot && copilotResponse && (
              <Card
                title="Phân tích Thông minh từ Copilot"
                isCollapsed={collapsedSections.analysis}
                onToggleCollapse={() => toggleSection('analysis')}
              >
                <div className="space-y-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-slate-100">
                    <span className="text-slate-500">Ý định phân loại:</span>
                    <div className="flex items-center gap-1.5 flex-wrap justify-end">
                      <Badge variant="info">{copilotResponse.intent?.intent || 'out_of_scope'}</Badge>
                      {copilotResponse.interaction_id &&
                        (() => {
                          const iid = copilotResponse.interaction_id;
                          const currentFb = intentFeedbackById[iid] || null;
                          const busyFb = savingIntentFbId === iid;
                          return (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                disabled={busyFb}
                                onClick={() => handleIntentFeedback(iid, 'LIKE')}
                                title="Like: Lưu vào continual_learning_correct.csv"
                                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md border text-[11px] font-semibold cursor-pointer transition-colors ${
                                  currentFb === 'LIKE'
                                    ? 'bg-emerald-600 text-white border-emerald-600'
                                    : 'bg-white text-slate-600 border-slate-200 hover:bg-emerald-50 hover:text-emerald-700'
                                }`}
                              >
                                <ThumbsUp className="w-3 h-3" />
                                {currentFb === 'LIKE' && <span>Đã lưu Correct</span>}
                              </button>
                              <button
                                type="button"
                                disabled={busyFb}
                                onClick={() => handleIntentFeedback(iid, 'DISLIKE')}
                                title="Dislike: Lưu ca sai vào continual_learning_incorrect.csv"
                                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md border text-[11px] font-semibold cursor-pointer transition-colors ${
                                  currentFb === 'DISLIKE'
                                    ? 'bg-rose-600 text-white border-rose-600'
                                    : 'bg-white text-slate-600 border-slate-200 hover:bg-rose-50 hover:text-rose-700'
                                }`}
                              >
                                <ThumbsDown className="w-3 h-3" />
                                {currentFb === 'DISLIKE' && <span>Đã lưu Incorrect</span>}
                              </button>
                            </div>
                          );
                        })()}
                    </div>
                  </div>
                  {intentFbError && <p className="text-[11px] text-rose-600">{intentFbError}</p>}

                  <div className="flex items-center justify-between pb-1.5 border-b border-slate-100">
                    <span className="text-slate-500">Độ rõ ý / Tin cậy NLU:</span>
                    <span className="font-semibold text-slate-700">
                      {formatIntentConfidenceLabel(copilotResponse.intent)}
                    </span>
                  </div>

                  <div className="flex items-center justify-between pb-1.5 border-b border-slate-100">
                    <span className="text-slate-500">Loại đầu vào:</span>
                    <span className="font-semibold text-slate-700">{copilotResponse.input_type || 'new_question'}</span>
                  </div>

                  <div className="flex items-center justify-between pb-1.5 border-b border-slate-100">
                    <span className="text-slate-500">Chốt chặn Guardrail:</span>
                    <Badge
                      variant={
                        copilotResponse.guardrail?.action_type === 'PROCEED_TO_LLM'
                          ? 'success'
                          : copilotResponse.guardrail?.action_type === 'DIRECT_REFUND_FORM'
                            ? 'warning'
                            : 'danger'
                      }
                    >
                      {copilotResponse.guardrail?.action_type || 'PROCEED_TO_LLM'}
                    </Badge>
                  </div>

                  <div
                    className={`p-2.5 rounded-xl border space-y-1.5 text-[11px] ${
                      hasAnyFallbackComponent
                        ? 'bg-amber-50/70 border-amber-300'
                        : 'bg-slate-50 border-slate-100'
                    }`}
                  >
                    <span className="font-bold text-slate-700 mb-1 flex items-center justify-between gap-2">
                      <span>Thành phần Hệ thống đang dùng:</span>
                      {hasAnyFallbackComponent ? (
                        <span className="text-[10px] text-amber-900 font-bold bg-amber-200/80 px-2 py-0.5 rounded-full border border-amber-300">
                          ⚡ Đang chạy Fallback
                        </span>
                      ) : (
                        <span className="text-[10px] text-emerald-600 font-semibold bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-100">
                          Request gần nhất
                        </span>
                      )}
                    </span>
                    {copilotResponse?.circuit_breaker_tripped && (
                      <div className="px-2 py-1 rounded bg-amber-100 border border-amber-300 text-amber-950 font-semibold flex items-center justify-between">
                        <span>• Circuit Breaker Gateway:</span>
                        <span>[OPEN • FALLBACK]</span>
                      </div>
                    )}
                    {[
                      {
                        label: '• Phân loại Intent:',
                        val: componentsUsed.intent_classifier || 'Hybrid NLU (Quy tắc & Semantic Rules)',
                        normalCls: 'text-slate-800',
                      },
                      {
                        label: '• Tiền xử lý Ngữ cảnh:',
                        val: componentsUsed.query_rewriter || 'LLM Contextual Query Rewriter',
                        normalCls: 'text-blue-600',
                      },
                      {
                        label: '• Tra cứu RAG:',
                        val: componentsUsed.retrieval_engine || 'BM25 + Semantic Vector Retrieval',
                        normalCls: 'text-slate-800',
                      },
                      {
                        label: '• Sinh Bản nháp:',
                        val: componentsUsed.draft_engine || 'LLM Draft Engine',
                        normalCls: 'text-emerald-700',
                      },
                      {
                        label: '• Chốt chặn An toàn:',
                        val: componentsUsed.safety_envelope || 'NLI Faithfulness & Financial Hard Gate',
                        normalCls: 'text-slate-800',
                      },
                    ].map((row) => {
                      const isFb = isFallbackComponentLabel(row.val);
                      return (
                        <div
                          key={row.label}
                          className={`flex justify-between items-start gap-2 ${
                            isFb ? 'px-1.5 py-0.5 rounded bg-amber-100/80 text-amber-950' : 'text-slate-600'
                          }`}
                        >
                          <span className="font-medium text-slate-500 shrink-0">{row.label}</span>
                          <span className={`font-semibold text-right max-w-[215px] ${isFb ? 'text-amber-900' : row.normalCls}`}>
                            {isFb && <span className="mr-1 font-mono text-[10px] text-amber-700">[FALLBACK]</span>}
                            {row.val}
                          </span>
                        </div>
                      );
                    })}
                  </div>

                  <div>
                    <button
                      type="button"
                      onClick={onToggleAnalysisDetails}
                      className="flex items-center justify-between w-full text-[11px] font-semibold text-blue-600 hover:text-blue-700 pt-1 cursor-pointer"
                    >
                      <span>{showAnalysisDetails ? 'Thu gọn chi tiết phân tích' : 'Xem thêm chi tiết kiểm định an toàn'}</span>
                      {showAnalysisDetails ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                    </button>

                    {showAnalysisDetails && (
                      <div className="mt-2 p-2.5 bg-slate-50 rounded-lg border border-slate-100 space-y-1.5 text-[11px] text-slate-600">
                        {copilotResponse.rewritten_query && (
                          <p className="bg-white p-2 rounded border border-blue-100 text-blue-900">
                            <b>Truy vấn đã bổ sung ngữ cảnh:</b> "{copilotResponse.rewritten_query}"
                          </p>
                        )}
                        <p className="italic">
                          <b>Lý do Guardrail:</b> "{copilotResponse.guardrail?.reason}"
                        </p>
                        {copilotResponse.guardrail?.temporal_status && (
                          <p>
                            <b>Trạng thái Hiệu lực:</b> {copilotResponse.guardrail.temporal_status}
                          </p>
                        )}
                        <p>
                          <b>ID tương tác:</b> <span className="font-mono text-[10px]">{copilotResponse.interaction_id}</span>
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              </Card>
            )}

            {hasPendingCopilot && copilotResponse?.pending_action && (
              <OrderQuickApprovalCard
                pendingAction={copilotResponse.pending_action}
                decisionReason={actionDecisionReason}
                onChangeDecisionReason={onChangeActionDecisionReason}
                isDeciding={isDecidingOrderAction}
                feedback={orderActionFeedback}
                onDecide={onDecideOrderAction}
                isCollapsed={collapsedSections.pendingAction}
                onToggleCollapse={() => toggleSection('pendingAction')}
              />
            )}

            {hasPendingCopilot && copilotResponse?.order_data && (
              <Card
                title="Tra cứu Đơn hàng (Dynamic Tool Calling)"
                isCollapsed={collapsedSections.toolOrder}
                onToggleCollapse={() => toggleSection('toolOrder')}
              >
                <OrderDetailsCard
                  order={copilotResponse.order_data as CustomerOrderRecord}
                  defaultExpanded={false}
                  compact
                />
              </Card>
            )}

            {hasPendingCopilot && copilotResponse?.citations && copilotResponse.citations.length > 0 && (
              <Card
                title={`Căn cứ Chính sách Trích xuất (${copilotResponse.citations.length})`}
                isCollapsed={collapsedSections.citations}
                onToggleCollapse={() => toggleSection('citations')}
              >
                <div className="space-y-1.5 text-xs">
                  {copilotResponse.citations.map((c) => {
                    const isExpanded = Boolean(expandedCitationIds[c.doc_id]);
                    return (
                      <div
                        key={c.doc_id}
                        id={`policy-card-${c.doc_id}`}
                        className="rounded-lg border border-slate-200/80 bg-slate-50/70 overflow-hidden"
                      >
                        <div className="px-2.5 py-2 flex items-center justify-between gap-2">
                          <button
                            type="button"
                            onClick={() => toggleCitationExpand(c.doc_id)}
                            className="flex items-center gap-1.5 min-w-0 flex-1 text-left cursor-pointer"
                            title="Nhấp để mở rộng hoặc thu gọn nội dung tóm tắt"
                          >
                            {isExpanded ? (
                              <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                            ) : (
                              <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                            )}
                            <span className="font-mono text-[10px] font-bold text-blue-700 shrink-0">
                              {c.doc_id}
                            </span>
                            <span className="text-[11px] font-semibold text-slate-800 truncate">
                              {c.title}
                            </span>
                          </button>
                          <div className="flex items-center gap-1 shrink-0">
                            <Badge variant={c.is_active ? 'success' : 'danger'}>
                              {c.is_active ? 'Active' : 'Inactive'}
                            </Badge>
                            <button
                              type="button"
                              onClick={() => onViewPolicy(c)}
                              className="inline-flex items-center gap-1 text-[10px] text-blue-600 hover:text-blue-700 font-semibold bg-white hover:bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200 transition-colors cursor-pointer"
                              title="Mở toàn văn bản chính sách này"
                            >
                              <FileText className="w-3 h-3" />
                              <span>Xem</span>
                            </button>
                          </div>
                        </div>
                        {isExpanded && (
                          <div className="px-3 pb-2.5 pt-1 border-t border-slate-200/70 bg-white text-[11px] text-slate-600 leading-relaxed whitespace-pre-wrap">
                            {c.content}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </Card>
            )}

            {/* Customer Orders & Transactions Reference Card */}
            <Card
              title={`Đơn hàng & Giao dịch của ${currentCustomer.name} (${customerOrders.length})`}
              isCollapsed={collapsedSections.customerOrders}
              onToggleCollapse={() => toggleSection('customerOrders')}
            >
              {customerOrders.length === 0 ? (
                <p className="text-xs text-slate-400 italic">Khách hàng chưa có đơn hàng nào trên hệ thống.</p>
              ) : (
                <div className="space-y-2.5 max-h-[380px] overflow-y-auto overscroll-contain pr-1">
                  {customerOrders.map((ord) => (
                    <OrderDetailsCard key={ord.order_id} order={ord} compact />
                  ))}
                </div>
              )}
            </Card>
          </div>
        )}
      </div>
    </div>
  );
};
