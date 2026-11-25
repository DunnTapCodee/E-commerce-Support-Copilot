import React from 'react';
import {
  Bot,
  CheckCircle,
  CornerUpLeft,
  FileText,
  MessageSquare,
  RefreshCw,
  Send,
  User,
  Zap,
} from 'lucide-react';
import { extractPolicyCodes, findRepliedCustomerQuestion } from '../../../lib/chat-helpers';
import {
  ChatMessage,
  ConversationSession,
  CustomerProfile,
  RetrievedDocument,
} from '../../../types';
import { renderTextWithPolicyLinks } from './PolicyTextRenderer';

interface ConversationStreamPanelProps {
  currentCustomer: CustomerProfile;
  selectedStaffName?: string;
  activeSession: ConversationSession | null;
  messages: ChatMessage[];
  allPolicies: RetrievedDocument[];
  isSyncing: boolean;
  isLoading: boolean;
  isSessionGenerating: boolean;
  hasPendingCopilot: boolean;
  hasUnrespondedCustomerMsg: boolean;
  chatInputMode: 'staff_reply' | 'simulate_customer';
  autoTriggerCopilot: boolean;
  inputQuery: string;
  onChangeChatInputMode: (mode: 'staff_reply' | 'simulate_customer') => void;
  onToggleAutoTriggerCopilot: (checked: boolean) => void;
  onChangeInputQuery: (val: string) => void;
  onSyncManual: () => void;
  onSend: (e: React.FormEvent) => void;
  onManualRequestResponse: () => void;
  onOpenPolicyDoc: (docId: string, citations?: RetrievedDocument[]) => void;
}

export const ConversationStreamPanel: React.FC<ConversationStreamPanelProps> = ({
  currentCustomer,
  selectedStaffName,
  activeSession,
  messages,
  allPolicies,
  isSyncing,
  isLoading,
  isSessionGenerating,
  hasPendingCopilot,
  hasUnrespondedCustomerMsg,
  chatInputMode,
  autoTriggerCopilot,
  inputQuery,
  onChangeChatInputMode,
  onToggleAutoTriggerCopilot,
  onChangeInputQuery,
  onSyncManual,
  onSend,
  onManualRequestResponse,
  onOpenPolicyDoc,
}) => {
  return (
    <div className="flex-1 min-w-[320px] flex flex-col bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      {/* Chat Header */}
      <div className="p-3.5 border-b border-slate-100 flex items-center justify-between bg-slate-50/50">
        <div className="flex items-center space-x-2">
          <div className="w-3 h-3 rounded-full bg-emerald-500 animate-pulse"></div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="text-sm font-bold text-slate-800">{currentCustomer.name}</span>
              <span className="text-[10px] text-slate-400 font-mono">({activeSession?.sessionId})</span>
              <span className="text-[10px] px-1.5 py-0.2 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                Đồng bộ trực tuyến /customer
              </span>
            </div>
            <span className="text-[11px] text-slate-500">{activeSession?.title}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onSyncManual}
            className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-xs font-semibold text-slate-600 cursor-pointer transition-colors"
            title="Đồng bộ tin nhắn mới nhất từ Khách hàng (/customer)"
          >
            <RefreshCw className={`w-3 h-3 ${isSyncing ? 'animate-spin text-blue-600' : ''}`} />
            <span>Đồng bộ</span>
          </button>
        </div>
      </div>

      {/* Message Stream */}
      <div className="flex-1 overflow-y-auto overscroll-contain p-4 space-y-4 bg-slate-50/40">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center text-slate-400 p-8">
            <MessageSquare className="w-12 h-12 mb-3 text-slate-300 stroke-[1.5]" />
            <p className="text-sm font-semibold text-slate-600">Bắt đầu hoặc chờ tin nhắn từ Khách hàng</p>
            <p className="text-xs mt-1 text-slate-400 max-w-xs">
              Đang kết nối phiên chat của khách hàng <b>{currentCustomer.name} ({currentCustomer.id})</b>. Khi khách gửi tin bên <b>/customer</b>, tin nhắn và bản nháp Copilot sẽ tự động hiển thị tại đây.
            </p>
          </div>
        ) : (
          messages.map((m, idx) => {
            const isAck = Boolean(m.isAcknowledgement || m.role === 'acknowledgement');
            const isAgentSide = m.role === 'agent' || m.role === 'acknowledgement';
            const isBlueStaffBubble = isAgentSide && !isAck;
            const repliedQuestion = isAgentSide ? findRepliedCustomerQuestion(messages, idx) : null;

            return (
              <div
                key={m.id}
                className={`flex gap-3 ${isAgentSide ? 'justify-end' : 'justify-start'}`}
              >
                {m.role === 'customer' && (
                  <div className="w-8 h-8 rounded-full bg-white border border-slate-200 text-slate-700 flex items-center justify-center flex-shrink-0 text-sm shadow-2xs">
                    <User className="w-4 h-4" />
                  </div>
                )}

                <div className={`max-w-[82%] flex flex-col ${isAgentSide ? 'items-end' : 'items-start'}`}>
                  {isAgentSide && repliedQuestion && (
                    <div
                      className="mb-1 px-3 py-1.5 rounded-xl bg-slate-200/65 border border-slate-300/60 text-[11px] text-slate-600 max-w-full opacity-85 flex items-start gap-1.5 shadow-2xs"
                      title={`Đang trả lời câu hỏi của ${currentCustomer.name}: "${repliedQuestion.content}"`}
                    >
                      <CornerUpLeft className="w-3.5 h-3.5 text-slate-500 shrink-0 mt-0.5" />
                      <div className="truncate">
                        <span className="font-semibold text-slate-700 mr-1">
                          Trả lời {currentCustomer.name}:
                        </span>
                        <span className="italic text-slate-600">"{repliedQuestion.content}"</span>
                      </div>
                    </div>
                  )}

                  <div
                    className={`w-full rounded-2xl p-3.5 text-xs whitespace-pre-wrap leading-relaxed ${
                      m.role === 'customer'
                        ? 'bg-white text-slate-800 border border-slate-200 rounded-tl-sm shadow-xs'
                        : isAck
                          ? 'bg-amber-50/95 text-amber-950 border border-amber-200 rounded-tr-sm shadow-2xs'
                          : 'bg-blue-600 text-white rounded-tr-sm shadow-sm'
                    }`}
                  >
                    {m.role === 'customer' && (
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-500 mb-1.5 pb-1 border-b border-slate-100">
                        <span>👤 Khách hàng ({currentCustomer.name})</span>
                      </div>
                    )}
                    {isAck && (
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-amber-700 mb-1.5 pb-1 border-b border-amber-200/50">
                        <span>⚡ Phản hồi đệm tức thì (Copilot)</span>
                      </div>
                    )}
                    {!isAck && isAgentSide && (
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-blue-100 mb-1.5 pb-1 border-b border-blue-500/60">
                        <span>👨‍💼 Nhân viên CSKH ({selectedStaffName || 'Đã duyệt'})</span>
                      </div>
                    )}

                    <div className="leading-relaxed whitespace-pre-wrap">
                      {renderTextWithPolicyLinks(m.content, m.citations, onOpenPolicyDoc, isBlueStaffBubble)}
                    </div>

                    {(() => {
                      const citedSet = new Set(extractPolicyCodes(m.content));
                      const activeCitations =
                        m.citations && m.citations.length > 0
                          ? m.citations.filter((c) => citedSet.has(c.doc_id.toUpperCase()))
                          : Array.from(citedSet).map((code) => {
                              const found = allPolicies.find((p) => p.doc_id.toUpperCase() === code);
                              return (
                                found || {
                                  doc_id: code,
                                  title: `Chính sách ${code}`,
                                  content: '',
                                  version: '2.0',
                                  is_active: true,
                                  policy_type: 'permanent' as const,
                                  tags: [],
                                }
                              );
                            });

                      if (activeCitations.length === 0) return null;

                      return (
                        <div
                          className={`mt-2.5 pt-2 border-t text-[11px] ${
                            isBlueStaffBubble
                              ? 'border-blue-500/60 text-blue-100'
                              : 'border-slate-200/60 text-slate-500'
                          }`}
                        >
                          <span className="font-semibold block mb-1">
                            📚 File chính sách đính kèm (Bấm để xem):
                          </span>
                          <div className="flex flex-wrap gap-1.5">
                            {activeCitations.map((c) => (
                              <button
                                key={c.doc_id}
                                type="button"
                                onClick={() => onOpenPolicyDoc(c.doc_id, m.citations)}
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold cursor-pointer transition-colors ${
                                  isBlueStaffBubble
                                    ? 'bg-white text-blue-700 hover:bg-blue-50 border border-blue-200 shadow-2xs'
                                    : 'bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100'
                                }`}
                              >
                                <FileText className="w-3 h-3 text-blue-600" />
                                <span>
                                  [{c.doc_id}] {c.title}
                                </span>
                              </button>
                            ))}
                          </div>
                        </div>
                      );
                    })()}

                    <span
                      className={`block text-[10px] mt-1.5 text-right ${
                        m.role === 'customer'
                          ? 'text-slate-400'
                          : isAck
                            ? 'text-amber-600/70'
                            : 'text-blue-200'
                      }`}
                    >
                      {m.timestamp}
                    </span>
                  </div>
                </div>

                {isAgentSide && (
                  <div
                    className={`w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 text-sm shadow-2xs ${
                      isAck ? 'bg-amber-100 text-amber-600' : 'bg-blue-600 text-white'
                    }`}
                  >
                    {isAck ? <Bot className="w-4 h-4" /> : <CheckCircle className="w-4 h-4" />}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* E-commerce Multi-message Banner & Trigger Button */}
      {hasUnrespondedCustomerMsg && !isSessionGenerating && !hasPendingCopilot && (
        <div className="px-4 py-2 bg-blue-50/90 border-t border-blue-100 flex items-center justify-between">
          <span className="text-[11px] text-blue-700">
            Khách đang chờ phản hồi. Bấm để yêu cầu AI Copilot phân tích &amp; soạn bản nháp trả lời:
          </span>
          <button
            type="button"
            onClick={onManualRequestResponse}
            disabled={isSessionGenerating}
            className="flex items-center gap-1.5 px-3 py-1 bg-blue-600 hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed text-white rounded-lg text-xs font-semibold transition-all shadow-xs cursor-pointer animate-pulse"
          >
            <Zap className="w-3.5 h-3.5" />
            <span>⚡ Yêu cầu Copilot soạn nháp</span>
          </button>
        </div>
      )}

      {/* Input Bar with Mode Switcher */}
      <div className="p-3 border-t border-slate-100 bg-white space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 px-1">
          <div className="flex items-center gap-1 bg-slate-100 p-0.5 rounded-lg">
            <button
              type="button"
              onClick={() => onChangeChatInputMode('simulate_customer')}
              className={`px-2.5 py-1 rounded-md font-semibold transition-all cursor-pointer ${
                chatInputMode === 'simulate_customer'
                  ? 'bg-white text-blue-700 shadow-2xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              🧪 Giả lập Khách hỏi (Test Copilot)
            </button>
            <button
              type="button"
              onClick={() => onChangeChatInputMode('staff_reply')}
              className={`px-2.5 py-1 rounded-md font-semibold transition-all cursor-pointer ${
                chatInputMode === 'staff_reply'
                  ? 'bg-white text-emerald-700 shadow-2xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              👤 Nhân viên nhắn trực tiếp
            </button>
          </div>

          {chatInputMode === 'simulate_customer' && (
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={autoTriggerCopilot}
                onChange={(e) => onToggleAutoTriggerCopilot(e.target.checked)}
                className="rounded text-blue-600 focus:ring-blue-500 cursor-pointer"
              />
              <span className="font-medium text-slate-600">Tự động gọi Copilot</span>
            </label>
          )}
        </div>

        <form onSubmit={onSend} className="flex gap-2">
          <input
            type="text"
            value={inputQuery}
            onChange={(e) => onChangeInputQuery(e.target.value)}
            placeholder={
              chatInputMode === 'staff_reply'
                ? `Nhập phản hồi trực tiếp của Nhân viên gửi tới ${currentCustomer.name}...`
                : autoTriggerCopilot
                  ? `Nhập câu hỏi từ khách hàng ${currentCustomer.name} để Copilot phân tích...`
                  : "Nhập dòng tin nhắn của khách hàng (bấm gửi rồi bấm 'Yêu cầu trả lời')..."
            }
            disabled={isLoading || !activeSession}
            className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 disabled:bg-slate-50"
          />
          <button
            type="submit"
            disabled={isLoading || !inputQuery.trim() || !activeSession}
            className={`px-4 py-2.5 text-white rounded-xl text-xs font-semibold transition-colors disabled:opacity-50 flex items-center gap-1.5 cursor-pointer shadow-sm ${
              chatInputMode === 'staff_reply'
                ? 'bg-emerald-600 hover:bg-emerald-700'
                : 'bg-blue-600 hover:bg-blue-700'
            }`}
          >
            {isLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            <span>
              {chatInputMode === 'staff_reply'
                ? 'Gửi cho Khách'
                : autoTriggerCopilot
                  ? 'Gửi & Soạn nháp'
                  : 'Gửi dòng tin'}
            </span>
          </button>
          {chatInputMode === 'simulate_customer' && !autoTriggerCopilot && (
            <button
              type="button"
              onClick={onManualRequestResponse}
              disabled={isSessionGenerating || !activeSession || activeSession.messages.length === 0}
              className="px-3.5 py-2.5 bg-amber-500 hover:bg-amber-600 text-white rounded-xl text-xs font-semibold transition-colors disabled:opacity-50 flex items-center gap-1 cursor-pointer shadow-sm"
              title="Yêu cầu Copilot tổng hợp các tin nhắn trên và soạn bản nháp"
            >
              <Zap className="w-4 h-4" />
              <span>{isSessionGenerating ? 'Đang soạn...' : 'Yêu cầu trả lời'}</span>
            </button>
          )}
        </form>
      </div>
    </div>
  );
};
