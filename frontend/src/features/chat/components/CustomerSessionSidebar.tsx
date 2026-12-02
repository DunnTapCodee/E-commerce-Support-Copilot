import React from 'react';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Edit2,
  MessageSquare,
  Package,
  Phone,
  Plus,
  Trash2,
  X,
} from 'lucide-react';
import {
  ConversationSession,
  CustomerActivitySummary,
  CustomerOrderRecord,
  CustomerProfile,
} from '../../../types';

interface CustomerSessionSidebarProps {
  width: number;
  selectedStaffId?: string;
  allCustomers: CustomerProfile[];
  displayedCustomers: CustomerProfile[];
  selectedCustomerId: string;
  currentCustomer: CustomerProfile;
  filterByStaff: boolean;
  onToggleFilterByStaff: () => void;
  onSelectCustomer: (customerId: string) => void;
  customerActivity: Record<string, CustomerActivitySummary>;
  customerOrders: CustomerOrderRecord[];
  showOrdersDrawer: boolean;
  onToggleOrdersDrawer: () => void;
  currentSessions: ConversationSession[];
  activeSessionId: string;
  onSelectSession: (sessionId: string) => void;
  onCreateNewSession: () => void;
  onDeleteSession: (sessionId: string, e: React.MouseEvent) => void;
  editingSessionId: string | null;
  tempTitle: string;
  onChangeTempTitle: (val: string) => void;
  onStartRename: (session: ConversationSession, e: React.MouseEvent) => void;
  onSaveRename: (sessionId: string, e?: React.FormEvent) => void;
  onCancelRename: () => void;
}

export const CustomerSessionSidebar: React.FC<CustomerSessionSidebarProps> = ({
  width,
  selectedStaffId,
  allCustomers,
  displayedCustomers,
  selectedCustomerId,
  currentCustomer,
  filterByStaff,
  onToggleFilterByStaff,
  onSelectCustomer,
  customerActivity,
  customerOrders,
  showOrdersDrawer,
  onToggleOrdersDrawer,
  currentSessions,
  activeSessionId,
  onSelectSession,
  onCreateNewSession,
  onDeleteSession,
  editingSessionId,
  tempTitle,
  onChangeTempTitle,
  onStartRename,
  onSaveRename,
  onCancelRename,
}) => {
  const latestCustomerOrder = customerOrders[0];

  return (
    <div
      style={{ width: `${width}px` }}
      className="flex-shrink-0 flex flex-col bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden"
    >
      {/* Customer Selector & Priority Queue (Newest Questions First) */}
      <div className="p-3.5 border-b border-slate-100 bg-slate-50/70">
        <div className="flex items-center justify-between mb-1.5">
          <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
            Khách Hàng (Mới nhất lên đầu)
          </span>
          {selectedStaffId && (
            <button
              type="button"
              onClick={onToggleFilterByStaff}
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border transition-colors cursor-pointer ${
                filterByStaff
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-blue-50 text-blue-600 border-blue-100 hover:bg-blue-100'
              }`}
              title="Bấm để chuyển đổi giữa danh sách khách phụ trách riêng hoặc toàn bộ khách hàng"
            >
              {filterByStaff ? `Phụ trách (${displayedCustomers.length})` : `Tất cả (${allCustomers.length})`}
            </button>
          )}
        </div>
        <select
          value={selectedCustomerId}
          onChange={(e) => onSelectCustomer(e.target.value)}
          className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all cursor-pointer shadow-2xs"
        >
          {displayedCustomers.map((c) => {
            const isAssigned = selectedStaffId && c.assignedStaffId === selectedStaffId;
            const act = customerActivity[c.id];
            return (
              <option key={c.id} value={c.id}>
                {act?.hasPendingDraft ? '🔴 [Chờ trả lời] ' : ''}
                {isAssigned ? '★ ' : ''}
                {c.name} ({c.id})
              </option>
            );
          })}
        </select>

        {/* Sorted Customer List (Newest questions at top for 1-click switching) */}
        <div className="mt-2 max-h-36 overflow-y-auto overscroll-contain space-y-1 pr-0.5">
          {displayedCustomers.map((c, idx) => {
            const isSelected = c.id === selectedCustomerId;
            const act = customerActivity[c.id];
            const isAssigned = selectedStaffId && c.assignedStaffId === selectedStaffId;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => onSelectCustomer(c.id)}
                className={`w-full text-left px-2.5 py-1.5 rounded-xl border text-[11px] transition-all cursor-pointer flex items-center justify-between gap-1.5 ${
                  isSelected
                    ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                    : act?.hasPendingDraft
                      ? 'bg-amber-50/90 hover:bg-amber-100/80 text-slate-800 border-amber-300'
                      : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200/80'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1 font-bold truncate">
                    {idx === 0 && act?.updatedAt && (
                      <span
                        className={`text-[9px] px-1 py-0.2 rounded font-extrabold ${
                          isSelected ? 'bg-white/20 text-white' : 'bg-blue-100 text-blue-700'
                        }`}
                      >
                        MỚI NHẤT
                      </span>
                    )}
                    {isAssigned && <span title="Khách do bạn phụ trách">★</span>}
                    <span className="truncate">{c.name}</span>
                  </div>
                  {act?.lastTitle && (
                    <p
                      className={`text-[10px] truncate mt-0.5 ${
                        isSelected ? 'text-blue-100' : 'text-slate-500'
                      }`}
                    >
                      💬 {act.lastTitle}
                    </p>
                  )}
                </div>
                {act?.hasPendingDraft && (
                  <span
                    className={`shrink-0 px-1.5 py-0.5 rounded-full text-[9px] font-bold ${
                      isSelected
                        ? 'bg-amber-300 text-slate-900'
                        : 'bg-amber-500 text-white animate-pulse'
                    }`}
                  >
                    Chờ duyệt
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Quick info card + Orders toggle */}
        <div className="mt-2.5 p-2.5 bg-white rounded-xl border border-slate-200/80 text-[11px] space-y-1.5">
          <div className="flex items-center justify-between text-slate-600">
            <span className="flex items-center gap-1">
              <Phone className="w-3 h-3 text-slate-400" />
              <span>{currentCustomer.phone || 'Chưa cập nhật'}</span>
            </span>
            {selectedStaffId && currentCustomer.assignedStaffId === selectedStaffId && (
              <span className="text-[10px] font-semibold text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-200">
                Phụ trách
              </span>
            )}
          </div>

          {(latestCustomerOrder || currentCustomer.orderId) && (
            <div className="flex items-center justify-between text-slate-600 pt-1 border-t border-blue-100/60">
              <span className="flex items-center gap-1">
                <Package className="w-3 h-3 text-blue-500" />
                <b>#{latestCustomerOrder?.order_id || currentCustomer.orderId}</b>
              </span>
              <span className="text-[10px] font-medium text-emerald-700 bg-emerald-100/80 px-1.5 py-0.5 rounded truncate max-w-[130px]">
                {latestCustomerOrder?.order_status || currentCustomer.orderStatus}
              </span>
            </div>
          )}

          <button
            type="button"
            onClick={onToggleOrdersDrawer}
            className="w-full mt-1 pt-1.5 border-t border-slate-100 flex items-center justify-between text-[11px] font-semibold text-blue-600 hover:text-blue-700 cursor-pointer"
          >
            <span>📦 Đơn hàng &amp; Giao dịch ({customerOrders.length})</span>
            {showOrdersDrawer ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          {showOrdersDrawer && (
            <div className="pt-1.5 space-y-1.5 max-h-40 overflow-y-auto">
              {customerOrders.length === 0 ? (
                <p className="text-[10px] text-slate-400 italic">Khách hàng chưa có đơn hàng nào.</p>
              ) : (
                customerOrders.map((ord) => (
                  <div key={ord.order_id} className="p-2 rounded-lg bg-slate-50 border border-slate-200/70 text-[10px] space-y-0.5">
                    <div className="flex items-center justify-between font-bold text-slate-800">
                      <span>#{ord.order_id}</span>
                      <span className="text-blue-600">{ord.total_amount?.toLocaleString('vi-VN')}đ</span>
                    </div>
                    <p className="text-slate-600 truncate">
                      {ord.product_name || ord.items?.map((i) => i.name).join(', ')}
                    </p>
                    <span className="inline-block text-[9px] font-semibold px-1.5 py-0.2 rounded bg-white border border-slate-200 text-slate-600">
                      {ord.order_status}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      {/* Sessions Section Header with + New Session */}
      <div className="px-3.5 py-2.5 border-b border-slate-100 flex items-center justify-between">
        <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
          <MessageSquare className="w-3.5 h-3.5 text-slate-500" />
          <span>Lịch sử phiên chat</span>
          <span className="text-[11px] text-slate-400 font-normal">({currentSessions.length})</span>
        </span>
        <button
          type="button"
          onClick={onCreateNewSession}
          className="flex items-center gap-1 px-2.5 py-1 bg-blue-50 hover:bg-blue-100 text-blue-600 rounded-lg text-xs font-semibold transition-colors shadow-2xs cursor-pointer"
          title="Tạo cuộc hội thoại mới cho khách hàng này"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Mới</span>
        </button>
      </div>

      {/* Session List (Sorted newest first) */}
      <div className="flex-1 overflow-y-auto overscroll-contain p-2 space-y-1.5">
        {currentSessions.map((s) => {
          const isActive = s.sessionId === activeSessionId;
          const lastMsg = s.messages[s.messages.length - 1];
          const isEditing = editingSessionId === s.sessionId;
          const hasDraftWaiting = Boolean(s.editedDraft && s.editedDraft.trim());

          return (
            <div
              key={s.sessionId}
              onClick={() => {
                if (!isEditing) onSelectSession(s.sessionId);
              }}
              className={`p-2.5 rounded-xl cursor-pointer transition-all border group relative ${
                isActive
                  ? 'bg-blue-50/80 border-blue-200 shadow-2xs'
                  : 'bg-white border-transparent hover:bg-slate-50 hover:border-slate-200'
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                {isEditing ? (
                  <form
                    onSubmit={(e) => onSaveRename(s.sessionId, e)}
                    onClick={(e) => e.stopPropagation()}
                    className="flex items-center gap-1 w-full"
                  >
                    <input
                      type="text"
                      value={tempTitle}
                      onChange={(e) => onChangeTempTitle(e.target.value)}
                      className="w-full px-2 py-0.5 text-xs border border-blue-400 rounded bg-white focus:outline-none"
                      autoFocus
                    />
                    <button type="submit" className="p-1 text-emerald-600 hover:text-emerald-700 cursor-pointer" title="Lưu">
                      <Check className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={onCancelRename}
                      className="p-1 text-slate-400 hover:text-slate-600 cursor-pointer"
                      title="Hủy"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </form>
                ) : (
                  <>
                    <span
                      className={`text-xs font-semibold truncate flex-1 ${
                        isActive ? 'text-blue-900' : 'text-slate-700'
                      }`}
                      title={s.title}
                    >
                      {s.title}
                    </span>
                    {hasDraftWaiting && (
                      <span className="px-1.5 py-0.2 rounded-full bg-amber-100 text-amber-800 text-[9px] font-bold border border-amber-300">
                        Chờ duyệt
                      </span>
                    )}
                    <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                      <button
                        type="button"
                        onClick={(e) => onStartRename(s, e)}
                        className="text-slate-400 hover:text-blue-600 p-0.5 transition-colors cursor-pointer"
                        title="Đổi tên hội thoại"
                      >
                        <Edit2 className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => onDeleteSession(s.sessionId, e)}
                        className="text-slate-400 hover:text-red-500 p-0.5 transition-colors cursor-pointer"
                        title="Xóa phiên"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </>
                )}
              </div>
              <div className="flex items-center justify-between mt-1 text-[11px] text-slate-400">
                <span className="flex items-center gap-1">
                  <Clock className="w-2.5 h-2.5" />
                  <span>{s.createdAt}</span>
                </span>
                <span className="bg-slate-100 text-slate-500 px-1.5 py-0.2 rounded text-[10px]">
                  {s.messageCount ?? s.messages.length} tin
                </span>
              </div>
              {lastMsg && (
                <p className="text-[11px] text-slate-500 truncate mt-1 italic">
                  {lastMsg.content}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
