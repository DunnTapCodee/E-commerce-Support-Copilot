import React, { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { CustomerOrderRecord } from '../../types';

interface OrderDetailsCardProps {
  order: CustomerOrderRecord;
  defaultExpanded?: boolean;
  compact?: boolean;
}

function getOrderStatusVariant(status?: string): 'success' | 'warning' | 'danger' | 'info' | 'neutral' {
  const s = (status || '').toLowerCase();
  if (s.includes('deliver') || s.includes('hoàn thành') || s.includes('đã giao')) return 'success';
  if (s.includes('cancel') || s.includes('hủy') || s.includes('fail') || s.includes('trả')) return 'danger';
  if (s.includes('ship') || s.includes('vận chuyển') || s.includes('đang giao')) return 'info';
  if (s.includes('process') || s.includes('chờ') || s.includes('xử lý')) return 'warning';
  return 'neutral';
}

export const OrderDetailsCard: React.FC<OrderDetailsCardProps> = ({
  order,
  defaultExpanded = false,
  compact = false,
}) => {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const statusText = order.order_status || order.status || 'Chưa rõ';
  const items = Array.isArray(order.items) ? order.items : [];
  const timeline = Array.isArray(order.shipping_timeline) ? order.shipping_timeline : [];

  const hasExtraDetails = Boolean(
    order.shipping_address ||
      order.customer_name ||
      order.phone ||
      order.promised_delivery_date ||
      timeline.length > 0 ||
      items.length > 1
  );

  return (
    <div
      className={`rounded-xl border border-slate-200/90 bg-slate-50/80 ${
        compact ? 'p-2.5 text-[11px]' : 'p-3.5 text-xs'
      } space-y-2`}
    >
      {/* Header Row: Order ID + Status Badge */}
      <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-slate-200/80">
        <div className="flex items-center gap-2 min-w-0">
          <span className="font-mono font-bold text-blue-700">#{order.order_id}</span>
          {order.created_at && (
            <span className="text-[10px] text-slate-400 font-mono truncate">{order.created_at}</span>
          )}
        </div>
        <Badge variant={getOrderStatusVariant(statusText)}>{statusText}</Badge>
      </div>

      {/* Structured Key-Value Attributes Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1.5">
        <div className="sm:col-span-2">
          <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 block">
            Sản phẩm
          </span>
          {items.length > 0 ? (
            <ul className="space-y-0.5 mt-0.5">
              {items.map((it, idx) => (
                <li key={idx} className="text-slate-800 font-medium leading-snug flex items-baseline justify-between gap-2">
                  <span className="truncate">
                    {it.name} <span className="text-slate-500 font-normal">(x{it.quantity || 1})</span>
                  </span>
                  {typeof it.price === 'number' && (
                    <span className="text-[10px] font-mono text-slate-500 shrink-0">
                      {it.price.toLocaleString('vi-VN')} ₫
                    </span>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-slate-800 font-medium">{order.product_name || 'Chưa có thông tin sản phẩm'}</p>
          )}
        </div>

        <div>
          <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 block">
            Tổng tiền
          </span>
          <span className="font-bold text-slate-900">
            {typeof order.total_amount === 'number'
              ? `${order.total_amount.toLocaleString('vi-VN')} ₫`
              : 'N/A'}
          </span>
        </div>

        <div>
          <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 block">
            Thanh toán
          </span>
          <span className="text-slate-700 font-medium">
            {order.payment_method || 'N/A'}
            {order.payment_status ? (
              <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                {order.payment_status}
              </span>
            ) : null}
          </span>
        </div>

        <div>
          <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 block">
            Đơn vị &amp; Mã vận đơn
          </span>
          <span className="text-slate-700 font-medium block truncate">
            {order.carrier || 'Tiki Delivery'}
          </span>
          {order.tracking_code && (
            <span className="font-mono text-[10px] text-slate-500">{order.tracking_code}</span>
          )}
        </div>

        <div>
          <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 block">
            {order.delivery_date ? 'Ngày giao thành công' : 'Dự kiến giao hàng'}
          </span>
          <span className="text-slate-700 font-medium block">
            {order.delivery_date || order.estimated_delivery || order.promised_delivery_date || 'Đang cập nhật'}
          </span>
          {order.promised_delivery_date && order.estimated_delivery && (
            <span className="font-mono text-[10px] text-slate-400">
              Cam kết: {order.promised_delivery_date}
            </span>
          )}
        </div>
      </div>

      {/* Policy Eligibility Pills (Cancel / Return / Warranty) */}
      {(typeof order.can_cancel === 'boolean' ||
        typeof order.eligible_for_return === 'boolean' ||
        typeof order.warranty_active === 'boolean') && (
        <div className="flex flex-wrap gap-1.5 pt-1 border-t border-slate-200/70">
          {typeof order.can_cancel === 'boolean' && (
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                order.can_cancel
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-slate-100 text-slate-600 border-slate-200'
              }`}
            >
              {order.can_cancel ? 'Cho phép hủy đơn' : 'Không thể hủy'}
            </span>
          )}
          {typeof order.eligible_for_return === 'boolean' && (
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                order.eligible_for_return
                  ? 'bg-blue-50 text-blue-700 border-blue-200'
                  : 'bg-slate-100 text-slate-500 border-slate-200'
              }`}
            >
              {order.eligible_for_return
                ? `Đủ ĐK đổi trả${order.return_deadline ? ` (hạn ${order.return_deadline})` : ''}`
                : 'Hết hạn đổi trả'}
            </span>
          )}
          {typeof order.warranty_active === 'boolean' && (
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                order.warranty_active
                  ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                  : 'bg-slate-100 text-slate-500 border-slate-200'
              }`}
            >
              {order.warranty_active
                ? `Còn bảo hành${order.warranty_expiry ? ` đến ${order.warranty_expiry}` : ''}`
                : 'Hết bảo hành'}
            </span>
          )}
        </div>
      )}

      {/* Expandable Details Toggle (Address, Contact, Shipping Timeline) */}
      {hasExtraDetails && (
        <div className="pt-1 border-t border-slate-200/70">
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="w-full flex items-center justify-between text-[11px] font-semibold text-blue-600 hover:text-blue-700 cursor-pointer"
          >
            <span>{expanded ? 'Thu gọn chi tiết vận đơn' : 'Xem chi tiết vận đơn & địa chỉ'}</span>
            {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          {expanded && (
            <div className="mt-2 p-2.5 rounded-lg bg-white border border-slate-200/80 space-y-2 text-[11px]">
              {(order.customer_name || order.phone) && (
                <div className="flex flex-wrap gap-x-4 gap-y-0.5 text-slate-600">
                  {order.customer_name && (
                    <span>
                      <b className="text-slate-700">Người nhận:</b> {order.customer_name}
                    </span>
                  )}
                  {order.phone && (
                    <span>
                      <b className="text-slate-700">SĐT:</b> {order.phone}
                    </span>
                  )}
                </div>
              )}
              {order.shipping_address && (
                <p className="text-slate-600">
                  <b className="text-slate-700">Địa chỉ giao:</b> {order.shipping_address}
                </p>
              )}
              {timeline.length > 0 && (
                <div>
                  <span className="font-semibold text-slate-700 block mb-1">Hành trình vận chuyển:</span>
                  <ol className="space-y-1 border-l-2 border-blue-200 pl-2.5 ml-1">
                    {timeline.map((step, sIdx) => (
                      <li key={sIdx} className="text-[10px] leading-snug">
                        <span className="font-mono text-slate-400 mr-1.5">{step.time}</span>
                        <span className="text-slate-700">{step.status}</span>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
