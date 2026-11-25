import React, { useState } from 'react';
import { apiClient } from '../../../lib/api-client';
import { ConversationSession, CustomerOrderRecord } from '../../../types';

interface UseOrderQuickApprovalOptions {
  selectedCustomerId: string;
  selectedStaffName?: string;
  activeSession: ConversationSession | null;
  setSessionsByCustomer: React.Dispatch<React.SetStateAction<Record<string, ConversationSession[]>>>;
  setCustomerOrders: React.Dispatch<React.SetStateAction<CustomerOrderRecord[]>>;
}

export function useOrderQuickApproval({
  selectedCustomerId,
  selectedStaffName,
  activeSession,
  setSessionsByCustomer,
  setCustomerOrders,
}: UseOrderQuickApprovalOptions) {
  const [actionDecisionReason, setActionDecisionReason] = useState('');
  const [isDecidingOrderAction, setIsDecidingOrderAction] = useState(false);
  const [orderActionFeedback, setOrderActionFeedback] = useState<string | null>(null);

  const handleDecideOrderAction = async (decision: 'APPROVE' | 'REJECT') => {
    if (!activeSession?.copilotResponse?.pending_action) return;
    const pending = activeSession.copilotResponse.pending_action;
    const trimmedReason = actionDecisionReason.trim();
    if (decision === 'REJECT' && !trimmedReason) {
      setOrderActionFeedback('⚠️ Vui lòng nhập lý do từ chối trước khi bấm Từ chối yêu cầu.');
      return;
    }

    setIsDecidingOrderAction(true);
    setOrderActionFeedback(null);
    try {
      await apiClient.proposeOrderAction(pending);
      const res = await apiClient.decideOrderAction(pending.action_id, {
        decision,
        reason: trimmedReason || (decision === 'APPROVE' ? 'Nhân viên CSKH đã duyệt' : undefined),
        performed_by: selectedStaffName || 'CS Staff',
      });
      const updatedAction = res.action || {
        ...pending,
        status: decision === 'APPROVE' ? 'APPROVED' : 'REJECTED',
        decision_reason: trimmedReason,
      };
      const updatedOrder = res.order || activeSession.copilotResponse.order_data;
      const replySuggestion = res.reply_message || activeSession.editedDraft;

      setSessionsByCustomer((prev) => {
        const list = prev[selectedCustomerId] || [];
        return {
          ...prev,
          [selectedCustomerId]: list.map((s) =>
            s.sessionId === activeSession.sessionId && s.copilotResponse
              ? {
                  ...s,
                  editedDraft: replySuggestion,
                  copilotResponse: {
                    ...s.copilotResponse,
                    order_data: updatedOrder,
                    pending_action: updatedAction,
                  },
                }
              : s
          ),
        };
      });
      if (decision === 'APPROVE' && selectedCustomerId) {
        apiClient.getCustomerOrders(selectedCustomerId).then((ords) => setCustomerOrders(ords as CustomerOrderRecord[]));
      }
      setActionDecisionReason('');
      setOrderActionFeedback(
        decision === 'APPROVE'
          ? `✅ Đã duyệt & cập nhật đơn #${pending.order_id}. Đã điền câu xác nhận vào bản nháp.`
          : `🛑 Đã từ chối yêu cầu cho đơn #${pending.order_id}. Đã điền câu giải thích vào bản nháp.`
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Không thể cập nhật';
      setOrderActionFeedback(`⚠️ Lỗi xử lý yêu cầu: ${msg}`);
    } finally {
      setIsDecidingOrderAction(false);
    }
  };

  return {
    actionDecisionReason,
    setActionDecisionReason,
    isDecidingOrderAction,
    orderActionFeedback,
    handleDecideOrderAction,
  };
}
