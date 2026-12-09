import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { CheckCircle2, ChevronLeft, ChevronRight, X } from 'lucide-react';
import { computeTourPopoverPosition, TourPlacement, TourRect } from '../../lib/chat-helpers';

export const STAFF_ONBOARDING_STORAGE_KEY = 'copilot_staff_onboarding_dismissed';

export type StaffTourTab =
  | 'customers'
  | 'policies'
  | 'chat'
  | 'notifications'
  | 'telemetry'
  | 'testing'
  | 'evaluation';

interface StaffOnboardingModalProps {
  isOpen: boolean;
  activeTab: StaffTourTab;
  onSwitchTab: (tab: StaffTourTab) => void;
  onClose: () => void;
}

interface SpotlightTourStep {
  id: string;
  target: string;
  tab: StaffTourTab;
  placement: TourPlacement;
  title: string;
  description: string;
  tip?: string;
}

const SPOTLIGHT_STEPS: SpotlightTourStep[] = [
  {
    id: 'nav-tabs',
    target: 'staff-nav-tabs',
    tab: 'chat',
    placement: 'bottom',
    title: 'Thanh điều hướng nghiệp vụ',
    description:
      'Chuyển nhanh giữa các khu vực làm việc: Hỗ trợ & Copilot, Quản lý Khách hàng, Chính sách RAG, Biến động, Telemetry, Testing và Evaluation. Di chuột vào từng biểu tượng để xem tên chức năng.',
  },
  {
    id: 'staff-account',
    target: 'staff-account-controls',
    tab: 'chat',
    placement: 'bottom',
    title: 'Tài khoản Nhân viên & Mở lại hướng dẫn',
    description:
      'Chọn đúng nhân viên đang trực ca để lọc khách phụ trách và lưu vết thao tác. Bấm "Hướng dẫn" bất kỳ lúc nào để xem lại từng phần, hoặc bấm "Đổi vai trò" để về màn hình chọn cổng.',
  },
  {
    id: 'chat-sidebar',
    target: 'chat-sidebar',
    tab: 'chat',
    placement: 'right',
    title: 'Danh sách Khách hàng, Phân trang & Chế độ Target',
    description:
      'Khách có câu hỏi mới nhất hoặc bản nháp chờ duyệt luôn tự đẩy lên đầu. Bạn có thể chọn hiển thị 5/10/20 khách mỗi trang; bấm chọn một khách để Target (tập trung) vào riêng khách đó, và bấm "Thoát" hoặc đúp click thẻ khách để quay về danh sách.',
  },
  {
    id: 'chat-stream',
    target: 'chat-stream',
    tab: 'chat',
    placement: 'right',
    title: 'Khung hội thoại đồng bộ trực tuyến',
    description:
      'Đồng bộ 2 chiều với cổng Khách hàng (/customer). Tin nhắn nhân viên nằm bên phải (màu xanh), khách hàng bên trái (màu trắng) kèm trích dẫn mờ câu hỏi kiểu Messenger. Hệ thống chỉ gửi duy nhất 1 câu chờ chuẩn, không lặp lại khi khách nhắn nhiều dòng.',
  },
  {
    id: 'copilot-draft',
    target: 'copilot-draft-card',
    tab: 'chat',
    placement: 'left',
    title: 'Bản nháp Đề xuất AI Copilot',
    description:
      'Khung bản nháp luôn giữ cố định ở vị trí trên cùng bên phải. Bạn có thể bấm trực tiếp mã [POL-xxx] để đối chiếu văn bản gốc, chuyển sang tab "Chỉnh sửa" nếu cần điều chỉnh nội dung, sau đó bấm "Duyệt & Gửi Khách Hàng".',
  },
  {
    id: 'copilot-supplementary',
    target: 'copilot-supplementary-section',
    tab: 'chat',
    placement: 'left',
    title: 'Phân tích thông minh, Đơn hàng & Nút Thu gọn',
    description:
      'Toàn bộ phần bên dưới bản nháp (Phân tích Guardrail, Duyệt yêu cầu nhanh, Chi tiết thuộc tính đơn hàng, Căn cứ chính sách) đều có nút "Thu gọn tất cả" hoặc thu gọn từng thẻ riêng để màn hình luôn gọn gàng khi cần tập trung soạn thảo.',
  },
  {
    id: 'customer-manager',
    target: 'customer-manager-list',
    tab: 'customers',
    placement: 'right',
    title: 'Quản lý Khách hàng phụ trách & Đơn hàng chi tiết',
    description:
      'Danh sách khách hàng cuộn độc lập kèm phân trang 5/10/20 nằm sát ngay dưới khách cuối cùng. Chọn từng khách để xem đầy đủ thuộc tính đơn hàng (sản phẩm, thanh toán, vận đơn, điều kiện hủy/đổi trả/bảo hành) hoặc can thiệp trực tiếp vào phiên chat.',
  },
  {
    id: 'policies-toolbar',
    target: 'policy-toolbar',
    tab: 'policies',
    placement: 'bottom',
    title: 'Quản lý Chính sách: Thu gọn, Gom nhóm & Sắp xếp',
    description:
      'Các chính sách mặc định hiển thị gọn 1 dòng (bấm vào từng dòng để mở nhanh nội dung). Dùng nút "Gom theo nhóm" theo danh mục, bộ "Sắp xếp" và "Mở rộng/Thu gọn tất cả". Mọi chỉnh sửa sẽ tự động đồng bộ vào RAG ngay lập tức.',
  },
  {
    id: 'telemetry-header',
    target: 'telemetry-header-section',
    tab: 'telemetry',
    placement: 'bottom',
    title: 'Giám sát Telemetry & Xử lý Sự vụ',
    description:
      'Theo dõi tổng lượt truy vấn, độ trễ và chốt chặn Guardrail theo trang 5/10/20 có lọc nhanh trạng thái và đánh giá 👍/👎 CSV. Chuyển sang các tab "Dữ liệu Học liên tục", "Phiên bản & Khôi phục" hoặc "Đơn trễ & Sự vụ" để giám sát, rollback hệ thống và xử lý đơn trễ > 3 ngày.',
    tip: 'Bấm "Hoàn tất" hoặc nhấp chuột vào màn hình để quay lại không gian làm việc ngay.',
  },
];

const SPOTLIGHT_PADDING = 8;

export const StaffOnboardingModal: React.FC<StaffOnboardingModalProps> = ({
  isOpen,
  activeTab,
  onSwitchTab,
  onClose,
}) => {
  const [stepIndex, setStepIndex] = useState(0);
  const [dontShowAgain, setDontShowAgain] = useState<boolean>(true);
  const [targetRect, setTargetRect] = useState<TourRect | null>(null);
  const [popoverSize, setPopoverSize] = useState<{ width: number; height: number }>({
    width: 368,
    height: 230,
  });
  const [viewport, setViewport] = useState<{ width: number; height: number }>({
    width: typeof window !== 'undefined' ? window.innerWidth : 1280,
    height: typeof window !== 'undefined' ? window.innerHeight : 720,
  });

  const originTabRef = useRef<StaffTourTab>(activeTab);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const currentStep = SPOTLIGHT_STEPS[stepIndex] || SPOTLIGHT_STEPS[0];

  // Remember the starting tab whenever the tour opens
  useEffect(() => {
    if (isOpen) {
      originTabRef.current = activeTab;
      setStepIndex(0);
    }
  }, [isOpen]);

  // Auto-switch to the step's tab when active step changes
  useEffect(() => {
    if (!isOpen) return;
    if (currentStep.tab !== activeTab) {
      onSwitchTab(currentStep.tab);
    }
  }, [isOpen, currentStep.tab, activeTab, onSwitchTab]);

  const measureTarget = useCallback(() => {
    if (!isOpen || currentStep.tab !== activeTab) return;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    setViewport({ width: vw, height: vh });

    const el = document.querySelector<HTMLElement>(`[data-tour="${currentStep.target}"]`);
    if (!el) {
      setTargetRect(null);
      return;
    }

    const raw = el.getBoundingClientRect();
    if (raw.width === 0 && raw.height === 0) {
      setTargetRect(null);
      return;
    }

    const top = Math.max(4, raw.top - SPOTLIGHT_PADDING);
    const left = Math.max(4, raw.left - SPOTLIGHT_PADDING);
    const right = Math.min(vw - 4, raw.right + SPOTLIGHT_PADDING);
    const bottom = Math.min(vh - 4, raw.bottom + SPOTLIGHT_PADDING);

    setTargetRect({
      top,
      left,
      width: Math.max(0, right - left),
      height: Math.max(0, bottom - top),
    });
  }, [isOpen, activeTab, currentStep.tab, currentStep.target]);

  // Measure on step/tab change, scroll into view if needed, and re-measure on resize/scroll
  useEffect(() => {
    if (!isOpen || currentStep.tab !== activeTab) return;

    const el = document.querySelector<HTMLElement>(`[data-tour="${currentStep.target}"]`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
    }

    const rafId = window.requestAnimationFrame(measureTarget);
    const timer1 = window.setTimeout(measureTarget, 80);
    const timer2 = window.setTimeout(measureTarget, 220);

    window.addEventListener('resize', measureTarget);
    window.addEventListener('scroll', measureTarget, true);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.clearTimeout(timer1);
      window.clearTimeout(timer2);
      window.removeEventListener('resize', measureTarget);
      window.removeEventListener('scroll', measureTarget, true);
    };
  }, [isOpen, stepIndex, activeTab, currentStep.target, measureTarget]);

  // Measure actual rendered popover height so viewport clamping is exact
  useLayoutEffect(() => {
    if (!isOpen || !popoverRef.current) return;
    const rect = popoverRef.current.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) {
      setPopoverSize((prev) =>
        Math.abs(prev.width - rect.width) > 2 || Math.abs(prev.height - rect.height) > 2
          ? { width: rect.width, height: rect.height }
          : prev
      );
    }
  }, [isOpen, stepIndex, targetRect]);

  const finishTour = useCallback(() => {
    try {
      if (dontShowAgain) {
        localStorage.setItem(STAFF_ONBOARDING_STORAGE_KEY, 'true');
      } else {
        localStorage.removeItem(STAFF_ONBOARDING_STORAGE_KEY);
      }
    } catch {
      // ignore storage errors
    }
    if (originTabRef.current && originTabRef.current !== activeTab) {
      onSwitchTab(originTabRef.current);
    }
    setStepIndex(0);
    onClose();
  }, [dontShowAgain, activeTab, onSwitchTab, onClose]);

  const handleNext = useCallback(() => {
    if (stepIndex >= SPOTLIGHT_STEPS.length - 1) {
      finishTour();
    } else {
      setStepIndex((i) => i + 1);
    }
  }, [stepIndex, finishTour]);

  const handlePrev = useCallback(() => {
    setStepIndex((i) => Math.max(0, i - 1));
  }, []);

  // Keyboard navigation: Right/Enter = Next, Left = Back, Esc = Skip
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        finishTour();
      } else if (e.key === 'ArrowRight' || e.key === 'Enter') {
        e.preventDefault();
        handleNext();
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        handlePrev();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, finishTour, handleNext, handlePrev]);

  if (!isOpen) return null;

  const isFirst = stepIndex === 0;
  const isLast = stepIndex === SPOTLIGHT_STEPS.length - 1;

  const popoverPos = targetRect
    ? computeTourPopoverPosition(targetRect, viewport, currentStep.placement, popoverSize)
    : {
        left: Math.max(16, (viewport.width - popoverSize.width) / 2),
        top: Math.max(16, (viewport.height - popoverSize.height) / 2),
        placement: 'bottom' as TourPlacement,
      };

  const cutTop = targetRect ? targetRect.top : 0;
  const cutLeft = targetRect ? targetRect.left : 0;
  const cutWidth = targetRect ? targetRect.width : 0;
  const cutHeight = targetRect ? targetRect.height : 0;
  const cutRight = cutLeft + cutWidth;
  const cutBottom = cutTop + cutHeight;

  return (
    <div
      className="fixed inset-0 z-[100] select-none"
      role="dialog"
      aria-modal="true"
      aria-label={`Hướng dẫn bước ${stepIndex + 1}: ${currentStep.title}`}
    >
      {/* 4-Panel Dim + Blur Backdrop surrounding the exact spotlight cutout (clicking anywhere advances to next step) */}
      {targetRect && cutWidth > 0 && cutHeight > 0 ? (
        <>
          {/* Top dimmed + blurred strip */}
          <div
            onClick={handleNext}
            style={{ top: 0, left: 0, right: 0, height: `${cutTop}px` }}
            className="fixed bg-slate-900/60 backdrop-blur-[2px] transition-all duration-300 ease-out cursor-pointer"
          />
          {/* Bottom dimmed + blurred strip */}
          <div
            onClick={handleNext}
            style={{ top: `${cutBottom}px`, left: 0, right: 0, bottom: 0 }}
            className="fixed bg-slate-900/60 backdrop-blur-[2px] transition-all duration-300 ease-out cursor-pointer"
          />
          {/* Left dimmed + blurred strip */}
          <div
            onClick={handleNext}
            style={{ top: `${cutTop}px`, left: 0, width: `${cutLeft}px`, height: `${cutHeight}px` }}
            className="fixed bg-slate-900/60 backdrop-blur-[2px] transition-all duration-300 ease-out cursor-pointer"
          />
          {/* Right dimmed + blurred strip */}
          <div
            onClick={handleNext}
            style={{ top: `${cutTop}px`, left: `${cutRight}px`, right: 0, height: `${cutHeight}px` }}
            className="fixed bg-slate-900/60 backdrop-blur-[2px] transition-all duration-300 ease-out cursor-pointer"
          />

          {/* Transparent click-catcher over the sharp spotlight cutout so clicking anywhere advances cleanly */}
          <div
            onClick={handleNext}
            style={{
              top: `${cutTop}px`,
              left: `${cutLeft}px`,
              width: `${cutWidth}px`,
              height: `${cutHeight}px`,
            }}
            className="fixed rounded-2xl ring-2 ring-blue-500 shadow-[0_0_0_6px_rgba(59,130,246,0.28)] transition-all duration-300 ease-out cursor-pointer"
            title="Nhấp chuột để chuyển sang phần tiếp theo"
          />
        </>
      ) : (
        <div
          onClick={handleNext}
          className="fixed inset-0 bg-slate-900/60 backdrop-blur-[2px] cursor-pointer"
        />
      )}

      {/* Floating Guide Popover Card (stops propagation so buttons/checkbox work cleanly) */}
      <div
        ref={popoverRef}
        onClick={(e) => e.stopPropagation()}
        style={{
          top: `${popoverPos.top}px`,
          left: `${popoverPos.left}px`,
          width: `${Math.min(368, viewport.width - 32)}px`,
        }}
        className="fixed z-[101] bg-white rounded-2xl border border-slate-200 shadow-2xl overflow-hidden transition-all duration-300 ease-out"
      >
        {/* Top Progress Strip */}
        <div className="h-1 bg-slate-100 w-full">
          <div
            className="h-full bg-blue-600 transition-all duration-300"
            style={{ width: `${((stepIndex + 1) / SPOTLIGHT_STEPS.length) * 100}%` }}
          />
        </div>

        <div className="p-4 space-y-3">
          {/* Header Row */}
          <div className="flex items-start justify-between gap-2">
            <div>
              <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-50 text-blue-700 border border-blue-200 mb-1">
                Hướng dẫn • Bước {stepIndex + 1} / {SPOTLIGHT_STEPS.length}
              </span>
              <h3 className="text-sm font-bold text-slate-900 leading-snug">{currentStep.title}</h3>
            </div>
            <button
              type="button"
              onClick={finishTour}
              className="w-7 h-7 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-500 hover:text-slate-800 flex items-center justify-center transition-colors cursor-pointer shrink-0"
              title="Bỏ qua hướng dẫn (Esc)"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Description */}
          <p className="text-xs text-slate-600 leading-relaxed">{currentStep.description}</p>

          {currentStep.tip ? (
            <p className="text-[11px] text-blue-700 bg-blue-50 border border-blue-100 rounded-xl px-2.5 py-1.5 font-medium">
              {currentStep.tip}
            </p>
          ) : (
            <p className="text-[11px] text-slate-400">
              Mẹo: Nhấp chuột vào bất kỳ đâu bên ngoài hộp này (hoặc phím →) để sang phần tiếp theo.
            </p>
          )}

          {/* Step Dots + Don't show again */}
          <div className="flex items-center justify-between gap-2 pt-1">
            <label className="flex items-center gap-1.5 text-[11px] text-slate-500 cursor-pointer">
              <input
                type="checkbox"
                checked={dontShowAgain}
                onChange={(e) => setDontShowAgain(e.target.checked)}
                className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
              />
              <span>Không tự hiện lại</span>
            </label>

            <div className="flex items-center gap-1">
              {SPOTLIGHT_STEPS.map((st, idx) => (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => setStepIndex(idx)}
                  className={`h-1.5 rounded-full transition-all cursor-pointer ${
                    idx === stepIndex
                      ? 'w-4 bg-blue-600'
                      : idx < stepIndex
                        ? 'w-1.5 bg-blue-300'
                        : 'w-1.5 bg-slate-200 hover:bg-slate-300'
                  }`}
                  title={`Bước ${idx + 1}: ${st.title}`}
                />
              ))}
            </div>
          </div>

          {/* Footer Action Buttons */}
          <div className="pt-2.5 border-t border-slate-100 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={finishTour}
              className="px-2.5 py-1.5 rounded-xl text-xs font-semibold text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              Bỏ qua
            </button>

            <div className="flex items-center gap-1.5">
              {!isFirst && (
                <button
                  type="button"
                  onClick={handlePrev}
                  className="px-3 py-1.5 rounded-xl bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 text-xs font-semibold flex items-center gap-1 cursor-pointer transition-colors"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Quay lại</span>
                </button>
              )}
              <button
                type="button"
                onClick={handleNext}
                className={`px-3.5 py-1.5 rounded-xl text-white text-xs font-semibold flex items-center gap-1 cursor-pointer transition-colors shadow-sm ${
                  isLast ? 'bg-emerald-600 hover:bg-emerald-700' : 'bg-blue-600 hover:bg-blue-700'
                }`}
              >
                {isLast ? (
                  <>
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Hoàn tất</span>
                  </>
                ) : (
                  <>
                    <span>Tiếp theo</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
