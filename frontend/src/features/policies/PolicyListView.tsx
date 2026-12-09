import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Copy,
  Edit2,
  Eye,
  FileText,
  Layers,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  XCircle,
} from 'lucide-react';
import { apiClient } from '../../lib/api-client';
import {
  getPolicyCategoryLabel,
  groupPoliciesByCategory,
  paginateItems,
  POLICY_CATEGORY_LABELS,
  PolicySortKey,
  sortPolicies,
} from '../../lib/chat-helpers';
import { RetrievedDocument } from '../../types';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Modal } from '../../components/ui/Modal';
import { PolicyFilterPreviewModal } from './PolicyFilterPreviewModal';

interface PolicyListViewProps {
  currentStaffId?: string;
}

const PAGE_SIZE_OPTIONS = [
  { value: 5, label: '5 / trang' },
  { value: 10, label: '10 / trang' },
  { value: 20, label: '20 / trang' },
  { value: 0, label: 'Tất cả' },
];

export const PolicyListView: React.FC<PolicyListViewProps> = ({ currentStaffId }) => {
  const [policies, setPolicies] = useState<RetrievedDocument[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [sortBy, setSortBy] = useState<PolicySortKey>('category');
  const [isGroupedByCategory, setIsGroupedByCategory] = useState<boolean>(false);
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [expandedDocIds, setExpandedDocIds] = useState<Record<string, boolean>>({});
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});

  const [isFilterModalOpen, setIsFilterModalOpen] = useState(false);
  const [isQuickCreateOpen, setIsQuickCreateOpen] = useState(false);

  // Quick Create state
  const [newDocId, setNewDocId] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newCategory, setNewCategory] = useState('return_refund');
  const [newContent, setNewContent] = useState('');
  const [newTags, setNewTags] = useState('');

  // View state
  const [viewingPolicy, setViewingPolicy] = useState<RetrievedDocument | null>(null);
  const [copied, setCopied] = useState(false);

  // Edit state
  const [editingPolicy, setEditingPolicy] = useState<RetrievedDocument | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editContent, setEditContent] = useState('');
  const [editEffDate, setEditEffDate] = useState('');
  const [editExpDate, setEditExpDate] = useState('');
  const [editType, setEditType] = useState<'permanent' | 'temporary' | 'superseded'>('permanent');

  const fetchPolicies = async () => {
    setIsLoading(true);
    try {
      const data = await apiClient.listPolicies();
      setPolicies(data);
    } catch (err: any) {
      alert(`Lỗi tải chính sách: ${err.message}`);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchPolicies();
  }, []);

  const handleOpenEdit = (p: RetrievedDocument) => {
    setEditingPolicy(p);
    setEditTitle(p.title || '');
    setEditContent(p.content || '');
    setEditEffDate(p.effective_date || '');
    setEditExpDate(p.expiration_date || '');
    setEditType(p.policy_type || 'permanent');
  };

  const editComputedStatus = useMemo(() => {
    const today = new Date().toISOString().split('T')[0];
    if (editType === 'superseded') {
      return { isActive: false, reason: 'Chính sách đã bị thay thế (superseded).' };
    }
    if (editEffDate && today < editEffDate) {
      return { isActive: false, reason: `Chưa đến ngày áp dụng (${editEffDate}).` };
    }
    if (editExpDate && today > editExpDate) {
      return { isActive: false, reason: `Đã quá hạn ngày ${editExpDate}.` };
    }
    if (editType === 'temporary' && !editExpDate) {
      return { isActive: false, reason: 'Chính sách tạm thời bắt buộc có ngày hết hạn.' };
    }
    return { isActive: true, reason: 'Đang có hiệu lực áp dụng.' };
  }, [editType, editEffDate, editExpDate]);

  const handleSaveEdit = async () => {
    if (!editingPolicy) return;
    try {
      await apiClient.updatePolicy(
        editingPolicy.doc_id,
        {
          title: editTitle.trim() || editingPolicy.title,
          content: editContent.trim() || editingPolicy.content,
          effective_date: editEffDate || null,
          expiration_date: editExpDate || null,
          policy_type: editType,
        },
        currentStaffId
      );
      alert(`Đã cập nhật chính sách [${editingPolicy.doc_id}] và đồng bộ vào RAG!`);
      setEditingPolicy(null);
      fetchPolicies();
    } catch (err: any) {
      alert(`Lỗi cập nhật: ${err.message}`);
    }
  };

  const handleQuickCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newDocId.trim() || !newTitle.trim() || !newContent.trim()) {
      alert('Vui lòng nhập đầy đủ Mã chính sách, Tiêu đề và Nội dung.');
      return;
    }
    try {
      const doc: RetrievedDocument = {
        doc_id: newDocId.trim().toUpperCase(),
        title: newTitle.trim(),
        category: newCategory,
        content: newContent.trim(),
        version: '1.0',
        is_active: true,
        policy_type: 'permanent',
        effective_date: new Date().toISOString().split('T')[0],
        expiration_date: null,
        tags: newTags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      };
      await apiClient.createPolicy(doc, 'Tạo mới trực tiếp từ cổng Nhân viên', currentStaffId);
      setIsQuickCreateOpen(false);
      setNewDocId('');
      setNewTitle('');
      setNewContent('');
      setNewTags('');
      fetchPolicies();
    } catch (err: any) {
      alert(`Lỗi tạo chính sách: ${err.message}`);
    }
  };

  const handleDelete = async (docId: string) => {
    if (!window.confirm(`Bạn có chắc chắn muốn xóa chính sách [${docId}]?`)) return;
    try {
      await apiClient.deletePolicy(docId, currentStaffId);
      fetchPolicies();
    } catch (err: any) {
      alert(`Lỗi xóa: ${err.message}`);
    }
  };

  const handleSyncActive = async () => {
    try {
      const res = await apiClient.syncActiveStatus();
      alert(`Đồng bộ thành công! Có ${res.result?.updated_count || 0} chính sách đổi trạng thái theo ngày hôm nay.`);
      fetchPolicies();
    } catch (err: any) {
      alert(`Lỗi đồng bộ: ${err.message}`);
    }
  };

  const filteredAndSorted = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = policies.filter((p) => {
      const matchSearch =
        !q ||
        p.title.toLowerCase().includes(q) ||
        p.doc_id.toLowerCase().includes(q) ||
        p.content.toLowerCase().includes(q) ||
        (p.tags || []).some((t) => t.toLowerCase().includes(q));
      const matchCategory = selectedCategory === 'ALL' || (p.category || 'support') === selectedCategory;
      return matchSearch && matchCategory;
    });
    return sortPolicies(filtered, sortBy);
  }, [policies, searchQuery, selectedCategory, sortBy]);

  useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery, selectedCategory, sortBy, pageSize, isGroupedByCategory]);

  const paginated = useMemo(
    () => paginateItems(filteredAndSorted, currentPage, pageSize),
    [filteredAndSorted, currentPage, pageSize]
  );

  const groupedPolicies = useMemo(
    () => groupPoliciesByCategory(filteredAndSorted, sortBy),
    [filteredAndSorted, sortBy]
  );

  const visibleDocIds = useMemo(
    () => (isGroupedByCategory ? filteredAndSorted : paginated.items).map((p) => p.doc_id),
    [isGroupedByCategory, filteredAndSorted, paginated.items]
  );

  const areAllExpanded =
    visibleDocIds.length > 0 && visibleDocIds.every((id) => Boolean(expandedDocIds[id]));

  const handleToggleExpandAll = () => {
    if (areAllExpanded) {
      setExpandedDocIds({});
    } else {
      const next: Record<string, boolean> = {};
      visibleDocIds.forEach((id) => {
        next[id] = true;
      });
      setExpandedDocIds(next);
    }
  };

  const toggleDocExpanded = (docId: string) => {
    setExpandedDocIds((prev) => ({ ...prev, [docId]: !prev[docId] }));
  };

  const toggleGroupCollapsed = (category: string) => {
    setCollapsedGroups((prev) => ({ ...prev, [category]: !prev[category] }));
  };

  const renderPolicyAccordionRow = (p: RetrievedDocument) => {
    const isExpanded = Boolean(expandedDocIds[p.doc_id]);
    return (
      <div
        key={p.doc_id}
        className="bg-white border-b border-slate-100 last:border-b-0 transition-colors hover:bg-slate-50/60"
      >
        {/* Compact 1-line summary header */}
        <div className="px-4 py-2.5 flex items-center justify-between gap-3 text-xs">
          <button
            type="button"
            onClick={() => toggleDocExpanded(p.doc_id)}
            className="flex items-center gap-2.5 min-w-0 flex-1 text-left cursor-pointer"
            title="Nhấp để mở rộng hoặc thu gọn nội dung chính sách"
          >
            {isExpanded ? (
              <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
            ) : (
              <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
            )}
            <span className="font-mono text-[11px] font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200/80 shrink-0">
              {p.doc_id}
            </span>
            <span className="font-semibold text-slate-800 truncate">{p.title}</span>
          </button>

          <div className="flex items-center gap-2 shrink-0">
            {!isGroupedByCategory && (
              <span className="hidden md:inline-block text-[10px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                {getPolicyCategoryLabel(p.category)}
              </span>
            )}
            <span className="hidden lg:inline-block text-[10px] font-mono text-slate-400 capitalize">
              {p.policy_type}
            </span>
            {p.policy_type === 'superseded' ? (
              <Badge variant="neutral">Superseded</Badge>
            ) : p.is_active ? (
              <Badge variant="success">Active</Badge>
            ) : (
              <Badge variant="danger">Inactive</Badge>
            )}
            <div className="flex items-center gap-0.5 pl-1 border-l border-slate-200">
              <button
                type="button"
                onClick={() => {
                  setViewingPolicy(p);
                  setCopied(false);
                }}
                className="p-1.5 hover:bg-blue-50 rounded-lg text-slate-500 hover:text-blue-600 transition-colors cursor-pointer"
                title="Xem toàn văn bản chính sách"
              >
                <Eye className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => handleOpenEdit(p)}
                className="p-1.5 hover:bg-slate-100 rounded-lg text-slate-500 hover:text-blue-600 transition-colors cursor-pointer"
                title="Chỉnh sửa chính sách"
              >
                <Edit2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => handleDelete(p.doc_id)}
                className="p-1.5 hover:bg-rose-50 rounded-lg text-slate-500 hover:text-rose-600 transition-colors cursor-pointer"
                title="Xóa chính sách"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Expanded inline detail body */}
        {isExpanded && (
          <div className="px-10 pb-3.5 pt-2 bg-slate-50/70 border-t border-slate-100 space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[11px] text-slate-500">
              <span>
                <b className="text-slate-700">Danh mục:</b> {getPolicyCategoryLabel(p.category)}
              </span>
              <span>
                <b className="text-slate-700">Loại văn bản:</b> {p.policy_type}
              </span>
              <span className="font-mono">
                <b className="text-slate-700 font-sans">Hiệu lực:</b> {p.effective_date || 'N/A'} →{' '}
                {p.expiration_date || 'Vô hạn'}
              </span>
            </div>

            {p.tags && p.tags.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {p.tags.map((tag, idx) => (
                  <span
                    key={idx}
                    className="text-[10px] px-1.5 py-0.5 rounded bg-white text-slate-600 border border-slate-200"
                  >
                    #{tag}
                  </span>
                ))}
              </div>
            )}

            <div className="p-3 rounded-xl bg-white border border-slate-200/80 text-slate-700 leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
              {p.content}
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-5">
      {/* Action Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-800">Quản lý Tri thức &amp; Chính sách (Bot Knowledge)</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Hiển thị gọn dạng thu gọn — nhấp vào từng chính sách để xem nhanh nội dung, gom theo nhóm danh mục hoặc cập nhật đồng bộ RAG.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleSyncActive}
            className="px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Đối soát mốc ngày</span>
          </button>
          <button
            type="button"
            onClick={() => setIsQuickCreateOpen(true)}
            className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-sm cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>Thêm nhanh Chính sách</span>
          </button>
          <button
            type="button"
            onClick={() => setIsFilterModalOpen(true)}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-sm cursor-pointer"
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Trích xuất từ File / AI</span>
          </button>
        </div>
      </div>

      {/* Filter / Sort / Group / Collapse Toolbar */}
      <Card dataTour="policy-toolbar">
        <div className="flex flex-col lg:flex-row gap-3">
          <div className="flex-1 relative">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm kiếm theo mã, tiêu đề, từ khóa hoặc nội dung..."
              className="w-full pl-9 pr-4 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Lọc theo danh mục"
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white text-slate-700 cursor-pointer"
            >
              <option value="ALL">Tất cả danh mục ({policies.length})</option>
              {Object.entries(POLICY_CATEGORY_LABELS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>

            <select
              aria-label="Sắp xếp chính sách"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as PolicySortKey)}
              className="px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white text-slate-700 font-medium cursor-pointer"
            >
              <option value="category">Sắp xếp: Theo nhóm danh mục</option>
              <option value="active_first">Sắp xếp: Hiệu lực (Active trước)</option>
              <option value="doc_id_asc">Sắp xếp: Mã chính sách (A-Z)</option>
              <option value="title_asc">Sắp xếp: Tiêu đề (A-Z)</option>
            </select>

            <button
              type="button"
              onClick={() => setIsGroupedByCategory((v) => !v)}
              className={`px-3 py-2 rounded-xl border text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer ${
                isGroupedByCategory
                  ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
              }`}
              title="Gom chính sách thành các nhóm danh mục có thể thu gọn"
            >
              <Layers className="w-3.5 h-3.5" />
              <span>Gom theo nhóm</span>
            </button>

            <button
              type="button"
              onClick={handleToggleExpandAll}
              disabled={visibleDocIds.length === 0}
              className="px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-40"
            >
              {areAllExpanded ? 'Thu gọn tất cả' : 'Mở rộng tất cả'}
            </button>

            {!isGroupedByCategory && (
              <select
                aria-label="Số chính sách mỗi trang"
                value={pageSize}
                onChange={(e) => setPageSize(Number(e.target.value))}
                className="px-2.5 py-2 rounded-xl border border-slate-200 text-xs bg-white text-slate-700 font-semibold cursor-pointer"
              >
                {PAGE_SIZE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      </Card>

      {/* Policy List Content: Grouped by Category OR Flat Compact Accordion */}
      {isLoading ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-400">
          Đang tải dữ liệu chính sách...
        </div>
      ) : filteredAndSorted.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-400">
          Không tìm thấy chính sách phù hợp.
        </div>
      ) : isGroupedByCategory ? (
        <div className="space-y-3">
          {groupedPolicies.map((group) => {
            const isGroupCollapsed = Boolean(collapsedGroups[group.category]);
            const activeCount = group.items.filter((i) => i.is_active).length;
            return (
              <div
                key={group.category}
                className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden"
              >
                <button
                  type="button"
                  onClick={() => toggleGroupCollapsed(group.category)}
                  className="w-full px-4 py-3 bg-slate-50 hover:bg-slate-100/80 border-b border-slate-100 flex items-center justify-between text-xs cursor-pointer transition-colors"
                >
                  <div className="flex items-center gap-2">
                    {isGroupCollapsed ? (
                      <ChevronRight className="w-4 h-4 text-slate-500" />
                    ) : (
                      <ChevronDown className="w-4 h-4 text-slate-500" />
                    )}
                    <span className="font-bold text-slate-800">{group.label}</span>
                    <span className="font-mono text-[10px] text-slate-400">({group.category})</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                      {group.items.length} chính sách
                    </span>
                    <span className="text-[11px] text-emerald-700 font-medium">
                      {activeCount} Active
                    </span>
                  </div>
                </button>
                {!isGroupCollapsed && <div>{group.items.map(renderPolicyAccordionRow)}</div>}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-100 flex items-center justify-between text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
            <span>Danh sách chính sách thu gọn ({filteredAndSorted.length})</span>
            <span>Nhấp vào dòng để mở nội dung</span>
          </div>
          <div>{paginated.items.map(renderPolicyAccordionRow)}</div>

          {/* Pagination Footer */}
          <div className="px-4 py-3 border-t border-slate-100 bg-slate-50/60 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span>
              Hiển thị <b>{paginated.startIndex}–{paginated.endIndex}</b> / {paginated.totalItems} chính sách
            </span>
            {paginated.totalPages > 1 && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={paginated.page <= 1}
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-semibold flex items-center gap-1 cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Trước</span>
                </button>
                <span className="px-2 font-semibold text-slate-700">
                  Trang {paginated.page} / {paginated.totalPages}
                </span>
                <button
                  type="button"
                  disabled={paginated.page >= paginated.totalPages}
                  onClick={() => setCurrentPage((p) => Math.min(paginated.totalPages, p + 1))}
                  className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-semibold flex items-center gap-1 cursor-pointer disabled:cursor-not-allowed"
                >
                  <span>Sau</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Edit Policy Modal */}
      {editingPolicy && (
        <Modal
          isOpen={true}
          onClose={() => setEditingPolicy(null)}
          title={`Chỉnh sửa Chính sách [${editingPolicy.doc_id}]`}
        >
          <div className="space-y-3.5 text-xs">
            <div>
              <label className="block text-slate-600 font-semibold mb-1">Tiêu đề chính sách:</label>
              <input
                type="text"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-200"
              />
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Nội dung quy định (đồng bộ RAG):</label>
              <textarea
                rows={5}
                value={editContent}
                onChange={(e) => setEditContent(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-200 leading-relaxed"
              />
            </div>

            <div>
              <label className="block text-slate-500 mb-1">Loại văn bản:</label>
              <select
                value={editType}
                onChange={(e) => setEditType(e.target.value as any)}
                className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white"
              >
                <option value="permanent">permanent (Vĩnh viễn)</option>
                <option value="temporary">temporary (Có thời hạn)</option>
                <option value="superseded">superseded (Đã thay thế)</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-500 mb-1">Ngày hiệu lực:</label>
                <input
                  type="date"
                  value={editEffDate}
                  onChange={(e) => setEditEffDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-500 mb-1">Ngày hết hạn:</label>
                <input
                  type="date"
                  value={editExpDate}
                  onChange={(e) => setEditExpDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200"
                />
              </div>
            </div>

            <div
              className={`p-3 rounded-xl border flex items-center gap-2 ${
                editComputedStatus.isActive
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-rose-50 border-rose-200 text-rose-800'
              }`}
            >
              {editComputedStatus.isActive ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
              ) : (
                <XCircle className="w-4 h-4 text-rose-600 flex-shrink-0" />
              )}
              <span>
                Trạng thái tự động sau khi lưu: <b>{editComputedStatus.isActive ? 'Active' : 'Inactive'}</b> ({editComputedStatus.reason})
              </span>
            </div>

            <div className="pt-3 flex justify-end gap-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setEditingPolicy(null)}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl cursor-pointer"
              >
                Hủy
              </button>
              <button
                type="button"
                onClick={handleSaveEdit}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-semibold shadow-sm cursor-pointer"
              >
                Lưu thay đổi &amp; Cập nhật
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* View Full Policy Modal */}
      {viewingPolicy && (
        <Modal
          isOpen={true}
          onClose={() => setViewingPolicy(null)}
          title={`Chi tiết Chính sách [${viewingPolicy.doc_id}]`}
        >
          <div className="space-y-4 text-xs">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="font-mono text-xs font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                  {viewingPolicy.doc_id}
                </span>
                <span className="text-[10px] text-slate-600 bg-slate-100 px-2 py-0.5 rounded font-semibold">
                  {getPolicyCategoryLabel(viewingPolicy.category)}
                </span>
                {viewingPolicy.policy_type === 'superseded' ? (
                  <Badge variant="neutral">Superseded</Badge>
                ) : viewingPolicy.is_active ? (
                  <Badge variant="success">Active</Badge>
                ) : (
                  <Badge variant="danger">Inactive</Badge>
                )}
              </div>
              <h3 className="text-sm font-bold text-slate-800">{viewingPolicy.title}</h3>
            </div>

            <div className="grid grid-cols-2 gap-3 p-3 bg-slate-50 rounded-xl border border-slate-200/80 font-mono text-[11px]">
              <div>
                <span className="text-slate-400 block mb-0.5 font-sans">Hiệu lực từ:</span>
                <span className="font-semibold text-slate-700">{viewingPolicy.effective_date || 'N/A (Áp dụng ngay)'}</span>
              </div>
              <div>
                <span className="text-slate-400 block mb-0.5 font-sans">Ngày hết hạn:</span>
                <span className="font-semibold text-slate-700">{viewingPolicy.expiration_date || 'Vô hạn (Thường trực)'}</span>
              </div>
            </div>

            {viewingPolicy.tags && viewingPolicy.tags.length > 0 && (
              <div>
                <span className="text-slate-500 font-semibold block mb-1">Thẻ từ khóa (Tags):</span>
                <div className="flex flex-wrap gap-1.5">
                  {viewingPolicy.tags.map((tag, idx) => (
                    <span
                      key={idx}
                      className="px-2 py-0.5 rounded-md bg-blue-50 text-blue-700 border border-blue-200 text-[11px] font-medium"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-slate-700 font-bold">Toàn văn quy định chính sách:</span>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(viewingPolicy.content);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 2000);
                  }}
                  className="flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-700 font-semibold cursor-pointer"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Đã sao chép' : 'Sao chép văn bản'}</span>
                </button>
              </div>
              <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 text-slate-800 leading-relaxed font-sans text-xs whitespace-pre-wrap max-h-72 overflow-y-auto">
                {viewingPolicy.content}
              </div>
            </div>

            <div className="flex justify-end pt-3 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setViewingPolicy(null)}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-semibold transition-colors cursor-pointer text-xs"
              >
                Đóng
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Quick Create Policy Modal */}
      {isQuickCreateOpen && (
        <Modal
          isOpen={true}
          onClose={() => setIsQuickCreateOpen(false)}
          title="Thêm nhanh Chính sách mới (Đồng bộ RAG)"
        >
          <form onSubmit={handleQuickCreate} className="space-y-3.5 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Mã chính sách (VD: POL-NEW-01):</label>
                <input
                  type="text"
                  required
                  value={newDocId}
                  onChange={(e) => setNewDocId(e.target.value)}
                  placeholder="POL-RETURN-05"
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 font-mono"
                />
              </div>
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Danh mục:</label>
                <select
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white"
                >
                  {Object.entries(POLICY_CATEGORY_LABELS).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label} ({key})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Tiêu đề chính sách:</label>
              <input
                type="text"
                required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="VD: Chính sách đổi trả miễn phí 30 ngày"
                className="w-full px-3 py-2 rounded-lg border border-slate-200"
              />
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Nội dung chi tiết:</label>
              <textarea
                rows={5}
                required
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                placeholder="Nhập nội dung quy định để Chatbot áp dụng trả lời khách hàng..."
                className="w-full px-3 py-2 rounded-lg border border-slate-200 leading-relaxed"
              />
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Từ khóa (cách nhau bởi dấu phẩy):</label>
              <input
                type="text"
                value={newTags}
                onChange={(e) => setNewTags(e.target.value)}
                placeholder="đổi trả, hoàn tiền, 30 ngày"
                className="w-full px-3 py-2 rounded-lg border border-slate-200"
              />
            </div>

            <div className="pt-3 flex justify-end gap-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setIsQuickCreateOpen(false)}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl cursor-pointer"
              >
                Hủy
              </button>
              <button
                type="submit"
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-semibold shadow-sm cursor-pointer"
              >
                Lưu &amp; Đồng bộ RAG
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Creation / Filter Modal */}
      <PolicyFilterPreviewModal
        isOpen={isFilterModalOpen}
        onClose={() => setIsFilterModalOpen(false)}
        onSuccess={fetchPolicies}
      />
    </div>
  );
};
