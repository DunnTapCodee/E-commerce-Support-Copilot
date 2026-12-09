import React from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';

interface CardProps {
  title?: string;
  subtitle?: string;
  children: React.ReactNode;
  className?: string;
  action?: React.ReactNode;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  collapseLabel?: { expand?: string; collapse?: string };
  dataTour?: string;
}

export const Card: React.FC<CardProps> = ({
  title,
  subtitle,
  children,
  className = '',
  action,
  isCollapsed = false,
  onToggleCollapse,
  collapseLabel,
  dataTour,
}) => {
  const hasHeader = Boolean(title || action || onToggleCollapse);
  return (
    <div
      data-tour={dataTour}
      className={`bg-white rounded-xl border border-slate-200 shadow-sm ${
        isCollapsed ? 'px-4 py-3' : 'p-5'
      } ${className}`}
    >
      {hasHeader && (
        <div className={`flex items-center justify-between gap-2 ${isCollapsed ? 'mb-0' : 'mb-4'}`}>
          <div
            onClick={onToggleCollapse}
            className={`min-w-0 flex-1 ${onToggleCollapse ? 'cursor-pointer select-none' : ''}`}
          >
            {title && <h3 className="text-sm sm:text-base font-semibold text-slate-800 truncate">{title}</h3>}
            {subtitle && !isCollapsed && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {action}
            {onToggleCollapse && (
              <button
                type="button"
                onClick={onToggleCollapse}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-slate-900 text-[11px] font-semibold transition-colors cursor-pointer"
                title={isCollapsed ? 'Mở rộng mục này' : 'Thu gọn mục này'}
              >
                <span>{isCollapsed ? collapseLabel?.expand || 'Mở rộng' : collapseLabel?.collapse || 'Thu gọn'}</span>
                {isCollapsed ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronUp className="w-3.5 h-3.5" />}
              </button>
            )}
          </div>
        </div>
      )}
      {!isCollapsed && children}
    </div>
  );
};

