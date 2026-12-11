import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Edit2,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import {
  paginateItems,
  resolveSessionAttentionStatus,
  resolveSessionBadges,
  SessionAttentionKind,
} from '../../../lib/chat-helpers';

const ATTENTION_BADGE_STYLES: Record<SessionAttentionKind, { list: string; selected: string; session: string }> = {
  live_chat: {
    list: 'bg-blue-600 text-white',
    selected: 'bg-white text-blue-700',
    session: 'bg-blue-100 text-blue-800 border border-blue-300',
  },
  needs_reconciliation: {
    list: 'bg-amber-600 text-white',
    selected: 'bg-amber-200 text-amber-950',
    session: 'bg-amber-100 text-amber-900 border border-amber-300',
  },
  needs_attention: {
    list: 'bg-rose-600 text-white',
    selected: 'bg-rose-200 text-rose-950',
    session: 'bg-rose-100 text-rose-800 border border-rose-300',
  },
  pending_draft: {
    list: 'bg-amber-500 text-white',
    selected: 'bg-amber-300 text-slate-900',
    session: 'bg-amber-100 text-amber-800 border border-amber-300',
  },
  idle: {
    list: '',
    selected: '',
    session: '',
  },
};
import {
  ConversationSession,
  CustomerActivitySummary,
  CustomerProfile,
} from '../../../types';

interface CustomerSessionSidebarProps {
  width: number;
  selectedStaffId?: string;
  allCustomers: CustomerProfile[];
  displayedCustomers: CustomerProfile[];
  selectedCustomerId: string;
  currentCustomer: CustomerProfile;
  initialFocusedCustomerId?: string;
  filterByStaff: boolean;
  onToggleFilterByStaff: () => void;
  onSelectCustomer: (customerId: string) => void;
  customerActivity: Record<string, CustomerActivitySummary>;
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

const PAGE_SIZE_OPTIONS = [5, 10, 20];

export const CustomerSessionSidebar: React.FC<CustomerSessionSidebarProps> = ({
  width,
  selectedStaffId,
  allCustomers,
  displayedCustomers,
  selectedCustomerId,
  currentCustomer,
  initialFocusedCustomerId,
  filterByStaff,
  onToggleFilterByStaff,
  onSelectCustomer,
  customerActivity,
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
  const [isCustomerFocused, setIsCustomerFocused] = useState<boolean>(Boolean(initialFocusedCustomerId));
  const [searchText, setSearchText] = useState('');
  const [pageSize, setPageSize] = useState<number>(5);
  const [currentPage, setCurrentPage] = useState<number>(1);

  // Auto-focus when opened directly from StaffCustomerManagerView
  useEffect(() => {
    if (initialFocusedCustomerId) {
      setIsCustomerFocused(true);
    }
  }, [initialFocusedCustomerId]);

  const filteredCustomers = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return displayedCustomers;
    return displayedCustomers.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q) ||
        (c.phone || '').toLowerCase().includes(q) ||
        (c.email || '').toLowerCase().includes(q)
    );
  }, [displayedCustomers, searchText]);

  // Reset to page 1 when search, staff filter, or page size changes
  useEffect(() => {
    setCurrentPage(1);
  }, [searchText, filterByStaff, pageSize]);

  const paginated = useMemo(
    () => paginateItems(filteredCustomers, currentPage, pageSize),
    [filteredCustomers, currentPage, pageSize]
  );

  const handleTargetCustomer = (customerId: string) => {
    onSelectCustomer(customerId);
    setIsCustomerFocused(true);
  };

  const handleExitFocus = () => {
    setIsCustomerFocused(false);
  };

  const currentActivity = customerActivity[currentCustomer.id];
  const isCurrentAssigned = Boolean(selectedStaffId && currentCustomer.assignedStaffId === selectedStaffId);

  return (
    <div
      data-tour="chat-sidebar"
      style={{ width: `${width}px` }}
      className="flex-shrink-0 flex flex-col bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden"
    >
      {/* Top Customer Area: Either Targeted/Focused Card OR Paginated Customer List */}
      <div className="p-3 border-b border-slate-100 bg-slate-50/70 shrink-0">
        {isCustomerFocused ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={handleExitFocus}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 text-[11px] font-semibold transition-colors cursor-pointer"
                title="Thoát chế độ tập trung để quay về danh sách khách hàng"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Thoát / Danh sách KH</span>
              </button>
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                Đang chọn
              </span>
            </div>

            <div
              onDoubleClick={handleExitFocus}
              className="p-3 rounded-xl bg-blue-600 text-white shadow-xs space-y-1.5 cursor-pointer select-none"
              title="Đúp click để thoát về danh sách khách hàng"
            >
              <div className="flex items-center justify-between gap-1.5">
                <span className="text-xs font-bold truncate">{currentCustomer.name}</span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/15 text-white shrink-0">
                  {currentCustomer.id}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2 text-[11px] text-blue-100">
                <span className="truncate">{currentCustomer.phone || 'Chưa cập nhật SĐT'}</span>
                {isCurrentAssigned && (
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-400/20 text-emerald-100 border border-emerald-300/30 shrink-0">
                    Phụ trách
                  </span>
                )}
              </div>
              {currentCustomer.email && (
                <p className="text-[10px] text-blue-100/90 truncate">{currentCustomer.email}</p>
              )}
              {(() => {
                const badges = currentActivity ? resolveSessionBadges(currentActivity) : [];
                if (badges.length === 0) return null;
                return (
                  <div className="flex flex-wrap gap-1">
                    {badges.map((b) => (
                      <span
                        key={b.kind}
                        className={`inline-block text-[10px] font-bold px-2 py-0.5 rounded-full ${ATTENTION_BADGE_STYLES[b.kind].selected}`}
                      >
                        {b.bannerLabel}
                      </span>
                    ))}
                  </div>
                );
              })()}
              <p className="text-[10px] text-blue-200/90 pt-1 border-t border-white/15">
                Đúp click thẻ này hoặc bấm "Thoát" để quay lại danh sách
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-2">
            {/* Header & Staff Filter */}
            <div className="flex items-center justify-between gap-1.5">
              <span className="text-[11px] font-bold text-slate-600 uppercase tracking-wider truncate">
                Khách hàng ({filteredCustomers.length})
              </span>
              {selectedStaffId && (
                <button
                  type="button"
                  onClick={onToggleFilterByStaff}
                  className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border transition-colors cursor-pointer shrink-0 ${
                    filterByStaff
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                  }`}
                  title="Chuyển giữa khách hàng phụ trách riêng hoặc toàn bộ khách hàng"
                >
                  {filterByStaff ? `Phụ trách (${displayedCustomers.length})` : `Tất cả (${allCustomers.length})`}
                </button>
              )}
            </div>

            {/* Search + Page Size Row */}
            <div className="flex items-center gap-1.5">
              <div className="relative flex-1 min-w-0">
                <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-slate-400" />
                <input
                  type="text"
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  placeholder="Tìm tên, mã KH, SĐT..."
                  className="w-full pl-8 pr-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-[11px] focus:outline-none focus:border-blue-500"
                />
              </div>
              <select
                aria-label="Số khách hàng mỗi trang"
                value={pageSize}
                onChange={(e) => setPageSize(Number(e.target.value))}
                className="px-2 py-1.5 rounded-xl border border-slate-200 bg-white text-[11px] font-semibold text-slate-700 focus:outline-none focus:border-blue-500 cursor-pointer shrink-0"
                title="Chọn số lượng khách hàng hiển thị mỗi trang"
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>
                    {size} / trang
                  </option>
                ))}
              </select>
            </div>

            {/* Paginated Sorted Customer List (Newest questions at top) */}
            <div className="max-h-56 overflow-y-auto overscroll-contain space-y-1 pr-0.5">
              {paginated.items.length === 0 ? (
                <p className="py-4 text-center text-[11px] text-slate-400">
                  Không tìm thấy khách hàng phù hợp.
                </p>
              ) : (
                paginated.items.map((c, idx) => {
                  const globalIdx = (paginated.page - 1) * paginated.pageSize + idx;
                  const isSelected = c.id === selectedCustomerId;
                  const act = customerActivity[c.id];
                  const actBadges = act ? resolveSessionBadges(act) : [];
                  const actAtt = act ? resolveSessionAttentionStatus(act) : resolveSessionAttentionStatus({});
                  const isAssigned = Boolean(selectedStaffId && c.assignedStaffId === selectedStaffId);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => handleTargetCustomer(c.id)}
                      onDoubleClick={() => handleTargetCustomer(c.id)}
                      className={`w-full text-left px-2.5 py-2 rounded-xl border text-[11px] transition-all cursor-pointer flex items-center justify-between gap-1.5 ${
                        isSelected
                          ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                          : actAtt.kind === 'live_chat'
                            ? 'bg-blue-50/90 hover:bg-blue-100/80 text-slate-800 border-blue-300'
                            : actAtt.kind === 'needs_attention'
                              ? 'bg-rose-50/90 hover:bg-rose-100/80 text-slate-800 border-rose-300'
                              : actAtt.kind === 'pending_draft'
                                ? 'bg-amber-50/90 hover:bg-amber-100/80 text-slate-800 border-amber-300'
                                : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200/80'
                      }`}
                      title="Bấm để tập trung vào khách hàng này"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1 font-bold truncate">
                          {globalIdx === 0 && act?.updatedAt && (
                            <span
                              className={`text-[9px] px-1.5 py-0.5 rounded font-bold shrink-0 ${
                                isSelected ? 'bg-white/20 text-white' : 'bg-blue-100 text-blue-700'
                              }`}
                            >
                              MỚI NHẤT
                            </span>
                          )}
                          <span className="truncate">{c.name}</span>
                        </div>
                        <div className="flex items-center gap-1.5 mt-0.5">
                          <span
                            className={`text-[10px] font-mono ${
                              isSelected ? 'text-blue-100' : 'text-slate-400'
                            }`}
                          >
                            {c.id}
                          </span>
                          {isAssigned && (
                            <span
                              className={`text-[9px] font-semibold px-1 rounded ${
                                isSelected
                                  ? 'bg-white/15 text-white'
                                  : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              }`}
                            >
                              Phụ trách
                            </span>
                          )}
                        </div>
                        {act?.lastTitle && (
                          <p
                            className={`text-[10px] truncate mt-0.5 ${
                              isSelected ? 'text-blue-100' : 'text-slate-500'
                            }`}
                          >
                            {act.lastTitle}
                          </p>
                        )}
                      </div>
                      {actBadges.length > 0 && (
                        <div className="flex flex-col items-end gap-0.5 shrink-0">
                          {actBadges.map((b) => (
                            <span
                              key={b.kind}
                              className={`px-1.5 py-0.5 rounded-full text-[9px] font-bold ${
                                isSelected
                                  ? ATTENTION_BADGE_STYLES[b.kind].selected
                                  : ATTENTION_BADGE_STYLES[b.kind].list
                              }`}
                            >
                              {b.shortLabel}
                            </span>
                          ))}
                        </div>
                      )}
                    </button>
                  );
                })
              )}
            </div>

            {/* Pagination Footer */}
            <div className="flex items-center justify-between pt-1.5 border-t border-slate-200/70 text-[10px] text-slate-500">
              <span>
                {paginated.totalItems > 0
                  ? `${paginated.startIndex}-${paginated.endIndex} / ${paginated.totalItems} KH`
                  : '0 KH'}
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  disabled={paginated.page <= 1}
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  className="p-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                  title="Trang trước"
                >
                  <ChevronLeft className="w-3 h-3" />
                </button>
                <span className="font-semibold text-slate-700 px-1">
                  {paginated.page}/{paginated.totalPages}
                </span>
                <button
                  type="button"
                  disabled={paginated.page >= paginated.totalPages}
                  onClick={() => setCurrentPage((p) => Math.min(paginated.totalPages, p + 1))}
                  className="p-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                  title="Trang sau"
                >
                  <ChevronRight className="w-3 h-3" />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Sessions Section Header with + New Session */}
      <div className="px-3.5 py-2.5 border-b border-slate-100 flex items-center justify-between shrink-0">
        <span className="text-xs font-bold text-slate-700 truncate">
          Lịch sử phiên chat <span className="text-[11px] text-slate-400 font-normal">({currentSessions.length})</span>
        </span>
        <button
          type="button"
          onClick={onCreateNewSession}
          className="flex items-center gap-1 px-2.5 py-1 bg-blue-50 hover:bg-blue-100 text-blue-600 rounded-lg text-xs font-semibold transition-colors shadow-2xs cursor-pointer shrink-0"
          title="Tạo cuộc hội thoại mới cho khách hàng này"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Mới</span>
        </button>
      </div>

      {/* Session List (Sorted newest first) */}
      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain p-2 space-y-1.5">
        {currentSessions.map((s) => {
          const isActive = s.sessionId === activeSessionId;
          const lastMsg = s.messages[s.messages.length - 1];
          const isEditing = editingSessionId === s.sessionId;
          const hasDraftWaiting = Boolean(s.editedDraft && s.editedDraft.trim());
          const sessBadges = resolveSessionBadges({
            hasPendingDraft: hasDraftWaiting,
            isLiveChat: s.isLiveChat ?? s.copilotResponse?.is_live_chat,
            needsReconciliation:
              s.needsReconciliation ??
              s.pendingDrafts?.some((d) =>
                Boolean(
                  d.copilotResponse?.pending_action ||
                    d.copilotResponse?.guardrail?.action_type === 'DIRECT_REFUND_FORM'
                )
              ),
            needsAttention: s.needsAttention,
            guardrailAction: s.copilotResponse?.guardrail?.action_type ?? s.guardrailAction,
            predictedIntent: s.copilotResponse?.intent?.intent ?? s.predictedIntent,
            generationMode: s.copilotResponse?.generation_mode ?? s.generationMode,
            hasPendingOrderAction: Boolean(s.copilotResponse?.pending_action),
          });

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
                    {sessBadges.length > 0 && (
                      <div className="flex flex-wrap items-center justify-end gap-1 shrink-0">
                        {sessBadges.map((b) => (
                          <span
                            key={b.kind}
                            className={`px-1.5 py-0.5 rounded-full text-[9px] font-bold shrink-0 ${ATTENTION_BADGE_STYLES[b.kind].session}`}
                          >
                            {b.shortLabel}
                          </span>
                        ))}
                      </div>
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
                <span className="bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded text-[10px]">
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
