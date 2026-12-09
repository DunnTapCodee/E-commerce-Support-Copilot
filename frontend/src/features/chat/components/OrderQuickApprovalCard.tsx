import React from 'react';
import { Card } from '../../../components/ui/Card';
import { Badge } from '../../../components/ui/Badge';
import { OrderActionProposal } from '../../../types';

const ACTION_LABELS: Record<string, string> = {
  cancel_order: 'Hủy đơn hàng',
  update_address: 'Đổi địa chỉ giao hàng',
  update_receiver: 'Đổi thông tin người nhận',
  return_product: 'Yêu cầu trả hàng',
};

interface OrderQuickApprovalCardProps {
  pendingAction: OrderActionProposal;
  decisionReason: string;
  onChangeDecisionReason: (val: string) => void;
  isDeciding: boolean;
  feedback: string | null;
  onDecide: (decision: 'APPROVE' | 'REJECT') => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
}

export const OrderQuickApprovalCard: React.FC<OrderQuickApprovalCardProps> = ({
  pendingAction,
  decisionReason,
  onChangeDecisionReason,
  isDeciding,
  feedback,
  onDecide,
  isCollapsed,
  onToggleCollapse,
}) => {
  const statusColor =
    pendingAction.status === 'APPROVED'
      ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
      : pendingAction.status === 'REJECTED'
        ? 'bg-rose-50 border-rose-200 text-rose-900'
        : 'bg-amber-50/70 border-amber-200 text-slate-800';

  return (
    <Card
      title="Duyệt yêu cầu nhanh (Tác nghiệp đơn hàng)"
      isCollapsed={isCollapsed}
      onToggleCollapse={onToggleCollapse}
    >
      <div className={`p-3 rounded-xl border text-xs space-y-2.5 ${statusColor}`}>
        <div className="flex items-center justify-between gap-2">
          <span className="font-bold text-slate-900">
            {ACTION_LABELS[pendingAction.action_type] || pendingAction.action_type} • #{pendingAction.order_id}
          </span>
          <Badge
            variant={
              pendingAction.status === 'APPROVED'
                ? 'success'
                : pendingAction.status === 'REJECTED'
                  ? 'danger'
                  : pendingAction.eligible
                    ? 'warning'
                    : 'danger'
            }
          >
            {pendingAction.status === 'PENDING'
              ? pendingAction.eligible
                ? 'Chờ duyệt'
                : 'Không đủ ĐK'
              : pendingAction.status}
          </Badge>
        </div>

        {!pendingAction.eligible && pendingAction.ineligibility_reason && (
          <p className="text-[11px] font-medium text-rose-700 bg-white/80 p-2 rounded-lg border border-rose-200">
            {pendingAction.ineligibility_reason}
          </p>
        )}

        <div className="bg-white/90 rounded-lg border border-slate-200 p-2 space-y-1 text-[11px]">
          <span className="font-semibold text-slate-600 block">Thay đổi đề xuất (Trước → Sau):</span>
          {Object.keys(pendingAction.proposed_values || {}).map((field) => (
            <div key={field} className="flex flex-col gap-0.5 border-t border-slate-100 pt-1">
              <span className="font-mono text-[10px] text-slate-500">{field}:</span>
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="line-through text-rose-600">
                  {String(pendingAction.before_values?.[field] ?? 'N/A')}
                </span>
                <span className="text-slate-400">→</span>
                <span className="font-semibold text-emerald-700">
                  {String(pendingAction.proposed_values?.[field] ?? '')}
                </span>
              </div>
            </div>
          ))}
        </div>

        {pendingAction.status === 'PENDING' && (
          <div className="space-y-2">
            <input
              type="text"
              value={decisionReason}
              onChange={(e) => onChangeDecisionReason(e.target.value)}
              placeholder="Nhập lý do duyệt / từ chối (bắt buộc khi từ chối)..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-[11px] focus:outline-none focus:border-blue-500"
            />
            <div className="flex gap-2">
              <button
                type="button"
                disabled={!pendingAction.eligible || isDeciding}
                onClick={() => onDecide('APPROVE')}
                className="flex-1 py-1.5 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-semibold text-[11px] cursor-pointer transition-colors"
              >
                {isDeciding ? 'Đang xử lý...' : 'Duyệt & Cập nhật DB'}
              </button>
              <button
                type="button"
                disabled={isDeciding}
                onClick={() => onDecide('REJECT')}
                className="py-1.5 px-2.5 rounded-lg bg-white hover:bg-rose-50 text-rose-700 border border-rose-200 font-semibold text-[11px] cursor-pointer transition-colors"
              >
                Từ chối
              </button>
            </div>
          </div>
        )}

        {feedback && (
          <p className="text-[11px] font-medium bg-white/90 px-2 py-1 rounded border border-slate-200">
            {feedback}
          </p>
        )}
      </div>
    </Card>
  );
};
