import React, { useMemo, useState } from 'react';
import {
  Activity,
  Award,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Database,
  Gauge,
  GitBranch,
  Home,
  Layers,
  Lock,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import {
  findGroupById,
  findItemById,
  QaCatalogGroup,
  QaPillarConfig,
} from '../../lib/qa-catalog';
import { FoundationsTestPanel } from './testing/FoundationsTestPanel';
import { LiveOpsPanel } from './testing/LiveOpsPanel';

const IMPLEMENTED_TESTING_IDS = new Set([
  't-foundations',
  't-1.1',
  't-1.2',
  't-1.3',
  't-behavioral',
  't-2.1',
  't-2.2',
  't-2.3',
  't-contracts',
  't-3.1',
  't-3.2',
  't-3.3',
  't-guardrails',
  't-19',
  't-20',
  't-21',
  't-22',
  't-23',
  't-24',
]);

const LIVE_OPS_TESTING_IDS = new Set([
  't-versioning',
  't-5.1',
  't-5.2',
  't-5.3',
]);

interface QaWorkspaceShellProps {
  config: QaPillarConfig;
}

function renderGroupIcon(iconKey: QaCatalogGroup['iconKey']) {
  switch (iconKey) {
    case 'database':
      return <Database className="w-4 h-4" />;
    case 'sparkles':
      return <Sparkles className="w-4 h-4" />;
    case 'git_branch':
      return <GitBranch className="w-4 h-4" />;
    case 'shield':
      return <ShieldCheck className="w-4 h-4" />;
    case 'activity':
      return <Activity className="w-4 h-4" />;
    case 'lock':
      return <Lock className="w-4 h-4" />;
    case 'layers':
      return <Layers className="w-4 h-4" />;
    case 'gauge':
      return <Gauge className="w-4 h-4" />;
    case 'award':
      return <Award className="w-4 h-4" />;
  }
}

export const QaWorkspaceShell: React.FC<QaWorkspaceShellProps> = ({ config }) => {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {};
    if (config.groups[0]) initial[config.groups[0].id] = true;
    return initial;
  });
  const [selectedId, setSelectedId] = useState<string>('overview');

  const activeHeader = useMemo(() => {
    if (selectedId === 'overview') {
      return {
        code: null as string | null,
        title: config.overviewTitle,
      };
    }
    const group = findGroupById(config, selectedId);
    if (group) {
      return {
        code: null as string | null,
        title: group.title,
      };
    }
    const item = findItemById(config, selectedId);
    if (item) {
      return {
        code: item.code,
        title: item.title,
      };
    }
    return {
      code: null as string | null,
      title: config.overviewTitle,
    };
  }, [config, selectedId]);

  const handleToggleGroup = (groupId: string) => {
    setExpandedGroups((prev) => ({ ...prev, [groupId]: !prev[groupId] }));
    setSelectedId(groupId);
  };

  return (
    <div className="flex flex-col lg:flex-row min-h-[calc(100vh-5.5rem)] rounded-2xl overflow-hidden border border-slate-200/80 bg-[#f0f2f5]">
      {/* LEFT SIDEBAR — Clean Facebook-style Accordion Menu */}
      <aside
        className={`bg-white border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col shrink-0 transition-all duration-200 ${
          sidebarCollapsed ? 'lg:w-[76px]' : 'w-full lg:w-[320px]'
        }`}
      >
        {/* Sidebar Header */}
        <div className="px-4 py-4 border-b border-slate-100 flex items-center justify-between gap-2">
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <h2 className="text-lg font-bold text-slate-900 truncate">{config.title}</h2>
              <p className="text-[13px] text-slate-500 truncate">{config.subtitle}</p>
            </div>
          )}
          <button
            type="button"
            onClick={() => setSidebarCollapsed((v) => !v)}
            aria-label={sidebarCollapsed ? 'Mở rộng thanh danh mục' : 'Thu gọn thanh danh mục'}
            title={sidebarCollapsed ? 'Mở rộng thanh danh mục' : 'Thu gọn thanh danh mục'}
            className="w-9 h-9 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-600 flex items-center justify-center shrink-0 cursor-pointer"
          >
            {sidebarCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>
        </div>

        {/* Sidebar Navigation Items */}
        <div className="flex-1 overflow-y-auto p-3 space-y-1 max-h-[380px] lg:max-h-[calc(100vh-10rem)]">
          {/* Overview Row */}
          <button
            type="button"
            onClick={() => setSelectedId('overview')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
              selectedId === 'overview'
                ? 'bg-slate-100 font-bold text-slate-900'
                : 'text-slate-700 hover:bg-slate-50 font-medium'
            }`}
            title="Trang tổng quan"
          >
            <span
              className={`w-9 h-9 rounded-full flex items-center justify-center shrink-0 ${
                selectedId === 'overview' ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              <Home className="w-4 h-4" />
            </span>
            {!sidebarCollapsed && <span className="text-[15px] truncate">Trang tổng quan</span>}
          </button>

          {/* Accordion Groups */}
          {config.groups.map((group) => {
            const isExpanded = Boolean(expandedGroups[group.id]);
            const isGroupSelected = selectedId === group.id;
            const hasSelectedChild = group.items.some((it) => it.id === selectedId);
            return (
              <div key={group.id} className="space-y-0.5">
                <button
                  type="button"
                  onClick={() => handleToggleGroup(group.id)}
                  className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
                    isGroupSelected
                      ? 'bg-blue-50 text-blue-900 font-bold'
                      : hasSelectedChild
                        ? 'bg-slate-50 text-slate-900 font-semibold'
                        : 'text-slate-700 hover:bg-slate-50 font-semibold'
                  }`}
                  title={group.title}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span
                      className={`w-9 h-9 rounded-full flex items-center justify-center shrink-0 ${
                        isGroupSelected || hasSelectedChild
                          ? 'bg-blue-100 text-blue-700'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      {renderGroupIcon(group.iconKey)}
                    </span>
                    {!sidebarCollapsed && (
                      <span className="text-[14.5px] leading-snug truncate">{group.title}</span>
                    )}
                  </div>
                  {!sidebarCollapsed && (
                    <span className="text-slate-400 shrink-0">
                      {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                    </span>
                  )}
                </button>

                {!sidebarCollapsed && isExpanded && (
                  <div className="pl-5 pr-1 py-1 space-y-0.5 border-l-2 border-slate-100 ml-7">
                    {group.items.map((item) => {
                      const active = selectedId === item.id;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setSelectedId(item.id)}
                          className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-left text-[14px] transition-colors cursor-pointer ${
                            active
                              ? 'bg-blue-600 text-white font-semibold shadow-sm'
                              : 'text-slate-700 hover:bg-slate-100 hover:text-slate-950'
                          }`}
                        >
                          <span className="truncate">
                            <span
                              className={`font-mono text-xs mr-1.5 ${
                                active ? 'text-blue-100' : 'text-slate-400'
                              }`}
                            >
                              {item.code}
                            </span>
                            {item.shortTitle}
                          </span>
                          {active && <ChevronRight className="w-4 h-4 shrink-0" />}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </aside>

      {/* RIGHT CONTENT CANVAS */}
      <main className="flex-1 min-w-0 bg-[#f0f2f5] p-4 sm:p-6 flex flex-col">
        <div className="bg-white rounded-2xl border border-slate-200/70 shadow-[0_1px_3px_rgba(0,0,0,0.12),0_2px_6px_rgba(0,0,0,0.06)] flex-1 flex flex-col">
          {/* Selected Section Header (title only) */}
          <div className="px-6 py-4 border-b border-slate-100">
            <div className="flex flex-wrap items-center gap-2.5">
              {activeHeader.code && (
                <span className="px-2.5 py-0.5 rounded-md bg-blue-50 text-blue-700 border border-blue-200 font-mono text-xs font-bold">
                  {activeHeader.code}
                </span>
              )}
              <h1 className="text-xl font-bold text-slate-950">{activeHeader.title}</h1>
            </div>
          </div>

          {/* Workspace Body: Plug in implemented waves, keep clean placeholder for upcoming ones */}
          {config.id === 'testing' && LIVE_OPS_TESTING_IDS.has(selectedId) ? (
            <LiveOpsPanel selectionId={selectedId} onSelectItem={setSelectedId} />
          ) : config.id === 'testing' && IMPLEMENTED_TESTING_IDS.has(selectedId) ? (
            <FoundationsTestPanel selectionId={selectedId} onSelectItem={setSelectedId} />
          ) : (
            <div className="flex-1 flex items-center justify-center p-8">
              <div className="max-w-md text-center space-y-2.5">
                <div className="w-12 h-12 rounded-2xl bg-slate-100 text-slate-500 flex items-center justify-center mx-auto">
                  <Layers className="w-6 h-6" />
                </div>
                <p className="text-[15px] font-semibold text-slate-800">
                  Chưa có nội dung hiển thị
                </p>
                <p className="text-[14px] text-slate-500 leading-relaxed">
                  Khung giao diện đã sẵn sàng. Dữ liệu, bảng biểu và công cụ chạy thực tế cho mục này sẽ được đưa vào lần lượt theo lộ trình cuốn chiếu.
                </p>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
};
