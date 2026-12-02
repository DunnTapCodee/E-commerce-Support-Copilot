import React from 'react';
import { Check, Copy, FileText, X } from 'lucide-react';
import { Badge } from '../../../components/ui/Badge';
import { RetrievedDocument } from '../../../types';

interface PolicyViewerModalProps {
  policy: RetrievedDocument | null;
  copied: boolean;
  onCopy: (content: string) => void;
  onClose: () => void;
}

export const PolicyViewerModal: React.FC<PolicyViewerModalProps> = ({
  policy,
  copied,
  onCopy,
  onClose,
}) => {
  if (!policy) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-xs p-4">
      <div className="bg-white rounded-2xl max-w-2xl w-full p-6 shadow-2xl space-y-4 border border-slate-200">
        <div className="flex items-center justify-between pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <FileText className="w-5 h-5 text-blue-600" />
            <div>
              <h3 className="text-sm font-bold text-slate-800">
                [{policy.doc_id}] {policy.title}
              </h3>
              <span className="text-[11px] text-slate-400">
                Văn bản quy định chính sách thương mại điện tử Tiki
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-full bg-slate-100 hover:bg-red-100 text-slate-500 hover:text-red-600 flex items-center justify-center transition-colors cursor-pointer"
            title="Đóng cửa sổ xem chính sách (X)"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center justify-between py-1 px-3 bg-slate-50 rounded-xl text-xs">
          <div className="flex items-center gap-2">
            <span className="text-slate-500">Trạng thái hiệu lực:</span>
            <Badge variant={policy.is_active ? 'success' : 'danger'}>
              {policy.is_active ? 'Đang hiệu lực (ACTIVE)' : 'Hết hiệu lực (INACTIVE)'}
            </Badge>
          </div>
          <button
            type="button"
            onClick={() => onCopy(policy.content)}
            className="flex items-center gap-1 text-xs text-blue-600 hover:text-blue-700 font-semibold cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? 'Đã sao chép!' : 'Sao chép văn bản'}</span>
          </button>
        </div>

        <div>
          <span className="text-xs font-bold text-slate-700 block mb-1">Toàn văn tài liệu:</span>
          <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 max-h-80 overflow-y-auto whitespace-pre-wrap text-xs text-slate-700 leading-relaxed font-sans">
            {policy.content}
          </div>
        </div>

        <div className="pt-2 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-semibold cursor-pointer transition-colors"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>
  );
};
