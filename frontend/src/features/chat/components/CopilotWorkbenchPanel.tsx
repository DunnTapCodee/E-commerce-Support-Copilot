import React, { useState } from 'react';
import {
  CheckCircle,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  CornerUpLeft,
  Edit2,
  Eye,
  FileText,
} from 'lucide-react';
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

  const componentsUsed = copilotResponse?.components_used || {};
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

  return (
    <div
      data-tour="copilot-workbench"
      style={{ width: `${width}px` }}
      className="flex-shrink-0 flex flex-col space-y-3 overflow-y-auto overscroll-contain pr-0.5"
    >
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
              copilotResponse.guardrail?.action_type !== 'CHITCHAT_RESPONSE')) && (() => {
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
                  isSoftGroundingWarning
                    ? 'bg-amber-50 border-amber-300 text-amber-950'
                    : 'bg-rose-50 border-rose-200 text-rose-900'
                }`}
              >
                {copilotResponse?.agent_guidance && (
                  <p className="font-semibold leading-snug">{copilotResponse.agent_guidance}</p>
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
              <i>"{DEFAULT_WAITING_ACK}"</i>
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
                <div className="flex items-center justify-between pb-1.5 border-b border-slate-100">
                  <span className="text-slate-500">Ý định phân loại:</span>
                  <Badge variant="info">{copilotResponse.intent?.intent || 'out_of_scope'}</Badge>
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

                <div className="p-2.5 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5 text-[11px]">
                  <span className="font-bold text-slate-700 mb-1 flex items-center justify-between">
                    <span>Thành phần Hệ thống đang dùng:</span>
                    <span className="text-[10px] text-emerald-600 font-semibold bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-100">
                      Request gần nhất
                    </span>
                  </span>
                  <div className="flex justify-between items-start text-slate-600">
                    <span className="font-medium text-slate-500">• Phân loại Intent:</span>
                    <span className="font-semibold text-slate-800 text-right max-w-[210px]">
                      {componentsUsed.intent_classifier || 'Hybrid NLU (Quy tắc & Semantic Rules)'}
                    </span>
                  </div>
                  <div className="flex justify-between items-start text-slate-600">
                    <span className="font-medium text-slate-500">• Tiền xử lý Ngữ cảnh:</span>
                    <span className="font-semibold text-blue-600 text-right max-w-[210px]">
                      {componentsUsed.query_rewriter || 'LLM Contextual Query Rewriter'}
                    </span>
                  </div>
                  <div className="flex justify-between items-start text-slate-600">
                    <span className="font-medium text-slate-500">• Tra cứu RAG:</span>
                    <span className="font-semibold text-slate-800 text-right max-w-[210px]">
                      {componentsUsed.retrieval_engine || 'BM25 + Semantic Vector Retrieval'}
                    </span>
                  </div>
                  <div className="flex justify-between items-start text-slate-600">
                    <span className="font-medium text-slate-500">• Sinh Bản nháp:</span>
                    <span className="font-semibold text-emerald-700 text-right max-w-[210px]">
                      {componentsUsed.draft_engine || 'LLM Draft Engine'}
                    </span>
                  </div>
                  <div className="flex justify-between items-start text-slate-600">
                    <span className="font-medium text-slate-500">• Chốt chặn An toàn:</span>
                    <span className="font-semibold text-slate-800 text-right max-w-[210px]">
                      {componentsUsed.safety_envelope || 'NLI Faithfulness & Financial Hard Gate'}
                    </span>
                  </div>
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
