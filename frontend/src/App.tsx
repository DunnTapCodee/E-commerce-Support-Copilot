import React, { useEffect, useState } from 'react';
import {
  MessageSquare,
  FileText,
  Bell,
  BarChart3,
  Bot,
  ArrowLeftRight,
  Users,
  ShieldCheck,
  CheckSquare,
  Gauge,
  HelpCircle,
} from 'lucide-react';
import { ChatView } from './features/chat/ChatView';
import { PolicyListView } from './features/policies/PolicyListView';
import { AuditNotificationView } from './features/notifications/AuditNotificationView';
import { TelemetryDashboardView } from './features/telemetry/TelemetryDashboardView';
import { TestingWorkspaceView } from './features/qa/TestingWorkspaceView';
import { EvaluationWorkspaceView } from './features/qa/EvaluationWorkspaceView';
import { RoleSelectorView } from './features/role/RoleSelectorView';
import { CustomerPortalView } from './features/customer/CustomerPortalView';
import { StaffCustomerManagerView } from './features/staff/StaffCustomerManagerView';
import {
  StaffOnboardingModal,
  STAFF_ONBOARDING_STORAGE_KEY,
} from './features/staff/StaffOnboardingModal';
import { apiClient } from './lib/api-client';
import { StaffProfile } from './types';

type RoutePath = '/' | '/customer' | '/staff';
type TabType = 'customers' | 'policies' | 'chat' | 'notifications' | 'telemetry' | 'testing' | 'evaluation';

interface StaffNavTabItem {
  id: TabType;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  dividerBefore?: boolean;
}

const STAFF_NAV_TABS: StaffNavTabItem[] = [
  { id: 'chat', label: 'Hỗ trợ & Copilot', icon: MessageSquare },
  { id: 'customers', label: 'Quản lý Khách hàng', icon: Users },
  { id: 'policies', label: 'Quản lý Chính sách (Bot Knowledge)', icon: FileText },
  { id: 'notifications', label: 'Biến động Chính sách', icon: Bell },
  { id: 'telemetry', label: 'Giám sát Telemetry', icon: BarChart3 },
  { id: 'testing', label: 'Testing — Kiểm thử Đúng / Sai', icon: CheckSquare, dividerBefore: true },
  { id: 'evaluation', label: 'Evaluation — Đo lường & Cổng phát hành', icon: Gauge },
];

const FALLBACK_STAFF: StaffProfile[] = [
  {
    staff_id: 'staff-01',
    name: 'Nguyễn Minh Anh',
    email: 'minhanh@tiki-copilot.vn',
    role: 'Senior CS',
    department: 'Chăm sóc Đơn hàng & Vận chuyển',
  },
  {
    staff_id: 'staff-02',
    name: 'Trần Hoàng Nam',
    email: 'hoangnam@tiki-copilot.vn',
    role: 'Policy Admin',
    department: 'Quản lý Chính sách & Khiếu nại',
  },
  {
    staff_id: 'staff-03',
    name: 'Lê Thảo Vy',
    email: 'thaovy@tiki-copilot.vn',
    role: 'CS Agent',
    department: 'Hỗ trợ Thanh toán & Hoàn tiền',
  },
];

function normalizeRoute(pathname: string): RoutePath {
  if (pathname.startsWith('/customer')) return '/customer';
  if (pathname.startsWith('/staff')) return '/staff';
  return '/';
}

export const App: React.FC = () => {
  const [route, setRoute] = useState<RoutePath>(() => normalizeRoute(window.location.pathname));
  // Default to 'chat' (Hỗ trợ & Copilot) so Staff's core support workbench is front-and-center on /staff
  const [activeTab, setActiveTab] = useState<TabType>('chat');

  const [staffList, setStaffList] = useState<StaffProfile[]>(FALLBACK_STAFF);
  const [selectedStaffId, setSelectedStaffId] = useState<string>('staff-01');
  const [copilotTarget, setCopilotTarget] = useState<{ customerId?: string; sessionId?: string }>({});
  const [isOnboardingOpen, setIsOnboardingOpen] = useState<boolean>(false);

  // Auto-open Staff Onboarding Guide on first visit to /staff unless dismissed
  useEffect(() => {
    if (route !== '/staff') return;
    try {
      const dismissed = localStorage.getItem(STAFF_ONBOARDING_STORAGE_KEY) === 'true';
      if (!dismissed) {
        setIsOnboardingOpen(true);
      }
    } catch {
      // ignore storage errors
    }
  }, [route]);

  useEffect(() => {
    const handlePopState = () => {
      setRoute(normalizeRoute(window.location.pathname));
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    let mounted = true;
    const loadStaff = async () => {
      const list = await apiClient.listStaff();
      if (mounted && list.length > 0) {
        setStaffList(list);
        setSelectedStaffId((prev) => (list.some((s) => s.staff_id === prev) ? prev : list[0].staff_id));
      }
    };
    loadStaff();
    return () => {
      mounted = false;
    };
  }, []);

  const navigateTo = (target: RoutePath) => {
    if (window.location.pathname !== target) {
      window.history.pushState({}, '', target);
    }
    setRoute(target);
  };

  const currentStaff = staffList.find((s) => s.staff_id === selectedStaffId) || staffList[0];

  // Route 1: Landing / Role Switcher (/)
  if (route === '/') {
    return (
      <RoleSelectorView
        onSelectRole={(role) => navigateTo(role === 'customer' ? '/customer' : '/staff')}
      />
    );
  }

  // Route 2: Customer Portal (/customer)
  if (route === '/customer') {
    return <CustomerPortalView onSwitchRole={() => navigateTo('/')} />;
  }

  // Route 3: Staff Workspace (/staff)
  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      {/* Top Navbar — Facebook-style centered icon navigation with hover tooltips */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-40 shadow-sm">
        <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 h-14 flex items-center justify-between gap-3">
          {/* Left: Brand & Portal Label */}
          <div className="flex items-center gap-2.5 shrink-0">
            <div className="w-9 h-9 rounded-xl bg-blue-600 text-white flex items-center justify-center shadow-sm shadow-blue-500/20">
              <Bot className="w-5 h-5" />
            </div>
            <div className="hidden sm:block">
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-bold text-slate-900 leading-tight">
                  Cổng Quản trị (Staff)
                </h1>
                <span className="px-2 py-0.5 text-[10px] font-semibold rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                  {currentStaff?.role || 'Staff'}
                </span>
              </div>
              <p className="text-[11px] text-slate-500 truncate max-w-[200px]">
                {currentStaff?.department || 'Hệ thống CSKH & Tri thức'}
              </p>
            </div>
          </div>

          {/* Center: Facebook-style Icon-only Navigation Strip */}
          <nav
            data-tour="staff-nav-tabs"
            aria-label="Điều hướng chính"
            className="flex items-center justify-center gap-0.5 sm:gap-1"
          >
            {STAFF_NAV_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <React.Fragment key={tab.id}>
                  {tab.dividerBefore && (
                    <span
                      aria-hidden="true"
                      className="h-7 w-px bg-slate-200 mx-1 sm:mx-1.5 shrink-0"
                    />
                  )}
                  <button
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    aria-label={tab.label}
                    aria-current={isActive ? 'page' : undefined}
                    className="group relative flex items-center justify-center h-14 px-0.5 focus:outline-none cursor-pointer"
                  >
                    <span
                      className={`w-10 sm:w-14 lg:w-20 h-11 rounded-xl flex items-center justify-center transition-colors ${
                        isActive
                          ? 'text-blue-600'
                          : 'text-slate-500 group-hover:bg-slate-100 group-hover:text-slate-800'
                      }`}
                    >
                      <Icon className="w-5 h-5" />
                    </span>
                    {isActive && (
                      <span
                        aria-hidden="true"
                        className="absolute bottom-0 left-1.5 right-1.5 h-[3px] rounded-t-full bg-blue-600"
                      />
                    )}
                    {/* Instant floating tooltip on hover/focus */}
                    <span
                      role="tooltip"
                      className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100 transition-opacity duration-150 absolute top-full mt-1.5 z-50 px-2.5 py-1.5 rounded-lg bg-slate-900/95 text-white text-xs font-medium whitespace-nowrap shadow-lg"
                    >
                      {tab.label}
                    </span>
                  </button>
                </React.Fragment>
              );
            })}
          </nav>

          {/* Right: Staff Selector + Guide + Role Switch */}
          <div data-tour="staff-account-controls" className="flex items-center gap-2 shrink-0">
            <div className="flex items-center gap-1.5 bg-slate-100 hover:bg-slate-200/70 border border-slate-200 rounded-full px-3 py-1.5 transition-colors">
              <ShieldCheck className="w-4 h-4 text-blue-600 shrink-0" />
              <select
                id="staff-selector"
                aria-label="Chọn nhân viên"
                value={selectedStaffId}
                onChange={(e) => setSelectedStaffId(e.target.value)}
                className="bg-transparent text-xs font-bold text-slate-800 focus:outline-none cursor-pointer max-w-[130px] sm:max-w-none"
              >
                {staffList.map((st) => (
                  <option key={st.staff_id} value={st.staff_id}>
                    {st.name} ({st.staff_id})
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={() => setIsOnboardingOpen(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 transition-colors shrink-0 cursor-pointer"
              title="Mở hướng dẫn sử dụng dành cho nhân viên mới"
            >
              <HelpCircle className="w-3.5 h-3.5" />
              <span className="hidden xl:inline">Hướng dẫn</span>
            </button>

            <button
              type="button"
              onClick={() => navigateTo('/')}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 hover:text-slate-900 transition-colors shrink-0 cursor-pointer"
              title="Quay lại màn hình chọn vai trò"
            >
              <ArrowLeftRight className="w-3.5 h-3.5 text-blue-600" />
              <span className="hidden xl:inline">Đổi vai trò</span>
            </button>
          </div>
        </div>
      </header>

      <StaffOnboardingModal
        isOpen={isOnboardingOpen}
        activeTab={activeTab}
        onSwitchTab={setActiveTab}
        onClose={() => setIsOnboardingOpen(false)}
      />

      {/* Main View Area */}
      <main className="flex-1 w-full max-w-[1920px] mx-auto px-2 sm:px-4 py-2 sm:py-3">
        <div className={activeTab === 'chat' ? 'block' : 'hidden'}>
          <ChatView
            selectedStaffId={selectedStaffId}
            selectedStaffName={currentStaff?.name || selectedStaffId}
            initialCustomerId={copilotTarget.customerId}
            initialSessionId={copilotTarget.sessionId}
          />
        </div>
        <div className={activeTab === 'customers' ? 'block' : 'hidden'}>
          <StaffCustomerManagerView
            selectedStaffId={selectedStaffId}
            selectedStaffName={currentStaff?.name || selectedStaffId}
            onOpenInCopilot={(custId, sessId) => {
              setCopilotTarget({ customerId: custId, sessionId: sessId });
              setActiveTab('chat');
            }}
          />
        </div>
        <div className={activeTab === 'policies' ? 'block' : 'hidden'}>
          <PolicyListView currentStaffId={selectedStaffId} />
        </div>
        <div className={activeTab === 'notifications' ? 'block' : 'hidden'}>
          <AuditNotificationView />
        </div>
        <div className={activeTab === 'telemetry' ? 'block' : 'hidden'}>
          <TelemetryDashboardView />
        </div>
        <div className={activeTab === 'testing' ? 'block' : 'hidden'}>
          {activeTab === 'testing' && <TestingWorkspaceView />}
        </div>
        <div className={activeTab === 'evaluation' ? 'block' : 'hidden'}>
          {activeTab === 'evaluation' && <EvaluationWorkspaceView />}
        </div>
      </main>
    </div>
  );
};
