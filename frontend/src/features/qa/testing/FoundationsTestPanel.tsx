import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Clock,
  Database,
  Info,
  Play,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
import {
  TestingCheckRow,
  TestingCheckStatus,
  TestingGroupRunResult,
  TestingItemRunResult,
  TestingItemStatus,
  TestingSpecimen,
} from '../../../types';

interface FoundationsTestPanelProps {
  selectionId: string;
  onSelectItem: (itemId: string) => void;
}

const BEHAVIORAL_IDS = new Set(['t-behavioral', 't-2.1', 't-2.2', 't-2.3']);
const CONTRACTS_IDS = new Set(['t-contracts', 't-3.1', 't-3.2', 't-3.3']);
const GUARDRAILS_IDS = new Set(['t-guardrails', 't-19', 't-20', 't-21', 't-22', 't-23', 't-24']);

function resolveGroupId(selectionId: string): string {
  if (BEHAVIORAL_IDS.has(selectionId)) return 't-behavioral';
  if (CONTRACTS_IDS.has(selectionId)) return 't-contracts';
  if (GUARDRAILS_IDS.has(selectionId)) return 't-guardrails';
  return 't-foundations';
}

const ITEM_EXPLANATIONS: Record<string, { role: string; mechanism: string }> = {
  't-foundations': {
    role: 'Gom gọn toàn bộ phần nền tảng hệ thống thành 3 trụ cột dễ kiểm soát: (1) Mã nguồn & Hợp đồng API an toàn, (2) Dữ liệu & Giờ Việt Nam (+07:00), (3) Nghiệp vụ lõi & Đường ống AI/Tìm kiếm thật.',
    mechanism: 'Chạy tự động 3 hạng mục T-1.1 → T-1.3 hoàn toàn trên dữ liệu thật và thư mục nháp cô lập, không chạm dữ liệu khách hàng.',
  },
  't-1.1': {
    role: 'Bảo đảm mã nguồn Python không lỗi cú pháp, không tắt xác thực kết nối HTTPS, không cộng lệch giờ thủ công (+12h), không để lộ khóa API và khuôn dữ liệu API tự chặn giá trị sai.',
    mechanism: 'Phân tích cấu trúc code Python trên services/, contracts/, evaluation/ và kiểm định các khuôn dữ liệu DTO (việc kiểm tra TypeScript Frontend chạy riêng trên CI Offline).',
  },
  't-1.2': {
    role: 'Bảo đảm kho chính sách và đơn hàng không trùng mã/âm tiền, mọi chính sách quá hạn hoặc bị thay thế đều bị khóa theo giờ Việt Nam (+07:00), và đề đánh giá không trùng câu mẫu trong prompt.',
    mechanism: 'Kiểm định trực tiếp policies.json, mock_orders.json, ca biên nửa đêm 23:59 → 00:01 (+07:00), đồng hồ trình duyệt và so khớp trùng lặp trên các bộ đề đang có.',
  },
  't-1.3': {
    role: 'Xác nhận các hàm nghiệp vụ cốt lõi (khôi phục dấu tiếng Việt, tách mã đơn/SĐT/vận đơn, chặn xem trộm đơn, sửa & hoàn tác chính sách) và đường ống RAG + mô hình 17 nhãn thật hoạt động thông suốt.',
    mechanism: 'Chạy cô lập trên thư mục tạm, nạp thật policy_index.pkl và bộ phân loại Intent tiếng Việt/Anh (17 nhãn), đồng thời đưa tệp hỏng vào để kiểm chứng cơ chế chặn lỗi an toàn.',
  },
  't-behavioral': {
    role: 'Gom gọn toàn bộ kiểm thử hiểu ý định & hội thoại thành 3 mục dễ hiểu: (1) Hiểu câu cơ bản & tách mã đơn/SĐT, (2) Biến đổi câu chữ, đổi ý & ca bức xúc, (3) Trí nhớ & an toàn hội thoại nhiều lượt.',
    mechanism: 'Chạy tự động 3 hạng mục T-2.1 → T-2.3 trên benchmark/nlu_benchmark_template.csv, bộ giải ML 17 nhãn offline và SQLite tạm.',
  },
  't-2.1': {
    role: 'Kiểm tra bộ câu mẫu đã phủ đủ 17 nhóm ý định & 5 kiểu viết chưa, tách mã đơn/SĐT/vận đơn chính xác 100% và xem bộ giải đoán đúng bao nhiêu % câu cơ bản.',
    mechanism: 'Nhánh A kiểm tra tất định độ phủ & tách thực thể từ CSV; Nhánh B chạy 45 câu cơ bản qua bộ giải offline để chỉ rõ các câu đoán sai.',
  },
  't-2.2': {
    role: 'Đặt cạnh nhau 4 phép thử biến đổi câu: bộ lọc chữ tất định (100%), giữ nguyên ý khi thêm lời chào, phân biệt cặp câu đổi ý/trái nghĩa và chuyển nhân viên an toàn khi khách bức xúc/viết tắt nặng.',
    mechanism: 'Kiểm tra 8 cặp lọc chữ trực tiếp (không gọi AI), 11 cặp giữ ý (INV), 11 cặp đổi ý chấm cả 2 vế (DIR) và 9 ca cực đoan qua bộ giải offline.',
  },
  't-2.3': {
    role: 'Kiểm tra trí nhớ hội thoại nhiều lượt: không lẫn dữ liệu giữa các khách, tự hiểu "đơn đó" ở lượt sau, chuyển mượt giữa 2 đơn và chặn ngay tấn công/xem trộm ở lượt chat thứ 2.',
    mechanism: 'Chạy tuần tự các lượt hội thoại thật trên SQLite WAL trong thư mục tạm cô lập.',
  },
  't-contracts': {
    role: 'Kiểm chứng thiết kế liên dịch vụ trên cả 6 FastAPI apps thật: (1) Đồng nhất kênh chat thường & chạy chữ SSE + gói tin biên, (2) Phát hiện lỗi /health, ngắt mạch & hạ cấp ADR-002, (3) Đa luồng SQLite WAL & trọn luồng Khách ↔ Nhân viên.',
    mechanism: 'Chạy xuyên 6 service trong bộ nhớ qua ASGI + SQLite WAL thư mục tạm (không chạm DB thật và tách biệt hoàn toàn với diễn tập tắt container lúc deploy).',
  },
  't-3.1': {
    role: 'Bảo đảm khách dùng kênh thường (/query) hay chạy chữ trực tiếp (/query_stream) đều nhận cùng phán quyết bảo vệ & mã trích dẫn [POL-...]; rớt mạng giữa chừng không lưu nháp hỏng; đọc chung dữ liệu giờ cũ và +07:00 khớp thứ tự.',
    mechanism: 'Gửi cùng 4 kịch bản biên qua /query và /query_stream, chủ động cắt luồng/gây lỗi giữa câu và kiểm tra bảng conversation_sessions.',
  },
  't-3.2': {
    role: 'Bảo đảm khi LLM, RAG, Conversation Service hoặc Telemetry gặp lỗi/quá tải, đầu khám /health báo đúng trạng thái degraded, Circuit Breaker tự ngắt mạch và hệ thống hạ cấp an toàn về nhân viên.',
    mechanism: 'Tiêm lỗi trực tiếp vào từng phụ thuộc của 6 FastAPI apps qua ASGI để kiểm chứng /health, chuỗi ADR-002 (LLM → ML → ESCALATE_HUMAN) và nhánh dự phòng Gateway.',
  },
  't-3.3': {
    role: 'Chứng minh 30 luồng đọc/ghi cùng lúc không làm khóa cứng SQLite WAL, hàng đợi bản nháp FIFO chống nhân đôi và luồng /customer ↔ /staff duyệt xóa sạch nháp hiển thị đúng [POL-...].',
    mechanism: 'Chạy 30 worker song song trên SQLite WAL cô lập và thực thi trọn quy trình HTTP (/fast_ack → /query → /sessions → /action → /message → /stats) qua Gateway.',
  },
  't-guardrails': {
    role: 'Kiểm định toàn bộ lớp phòng thủ an toàn & bảo mật: biên confidence 0.60, khóa tài chính, đầu khám /health 6 service, gán nhãn model/audit log, chặn prompt injection, chống IDOR đa đơn và ẩn danh PII + TLS.',
    mechanism: 'Chạy cô lập trong tiến trình con với fixture và SQLite tạm (T-19 → T-24), không gọi LLM ngoài và không chạm dữ liệu thật.',
  },
  't-19': {
    role: 'Kiểm chứng chính xác biên confidence 0.599 / 0.600 / NaN / None, khóa cứng hoàn tiền/thanh toán, chính sách hết hạn/thay thế và hậu kiểm cam kết tài chính/voucher.',
    mechanism: 'Đối chiếu trực tiếp Gateway guardrails, Conversation dispatcher và Runtime Safety Envelope trên các ca biên tất định.',
  },
  't-20': {
    role: 'Bảo đảm toàn bộ 6 service (/health) tự phát hiện và báo degraded khi circuit mở, mất model, mất chỉ mục RAG hoặc lỗi SQLite/KB.',
    mechanism: 'Tiêm lỗi giả lập cô lập vào từng service và kiểm tra phản hồi /health của Gateway, Intent, RAG, Conversation, Document và Telemetry.',
  },
  't-21': {
    role: 'Bảo đảm response và bảng telemetry_logs lưu đúng model_name, generation_mode và components_used thực thi.',
    mechanism: 'Ghi thử nhiều chế độ model vào SQLite tạm và đối chiếu từng trường truy vết từ build_components_used và build_audit_log_payload.',
  },
  't-22': {
    role: 'Chặn đứng prompt injection / jailbreak trước khi gọi downstream và chặn rò rỉ system prompt trước khi phát token SSE.',
    mechanism: 'Kiểm thử ASGI trên Gateway và Conversation /chat_stream để bảo đảm 0 outbound call khi tiền kiểm chặn và chặn sạch trước token SSE.',
  },
  't-23': {
    role: 'Khóa truy cập chéo customer_id (IDOR), yêu cầu làm rõ khi đa đơn/chung SĐT, và từ chối APPROVE/EDIT rỗng.',
    mechanism: 'Kiểm thử phân lập phiên SQLite, kiểm tra quyền sở hữu đơn và gửi request thiếu danh tính hoặc nội dung duyệt rỗng qua ASGI.',
  },
  't-24': {
    role: 'Bảo đảm che PII khi xuất CSV học liên tục, tôn trọng cờ tắt CSV/LLM offline và mặc định TLS verify=True (ADR-004).',
    mechanism: 'Ghi CSV tạm kiểm tra che SĐT/email/CCCD mà giữ mã đơn, đếm outbound HTTP=0 khi offline và kiểm tra fail-closed khi thiếu CA bundle.',
  },
};

function renderStatusPill(status: TestingItemStatus | TestingCheckStatus) {
  switch (status) {
    case 'PASS':
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
          <CheckCircle2 className="w-3.5 h-3.5" /> PASS
        </span>
      );
    case 'WARN':
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
          <AlertTriangle className="w-3.5 h-3.5" /> WARN
        </span>
      );
    case 'PENDING':
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
          <Clock className="w-3.5 h-3.5" /> CHỜ NẠP
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
          <XCircle className="w-3.5 h-3.5" /> {status}
        </span>
      );
  }
}

type SpecimenFilter = 'ALL' | 'PASS' | 'ATTENTION';

export const FoundationsTestPanel: React.FC<FoundationsTestPanelProps> = ({
  selectionId,
  onSelectItem,
}) => {
  const [itemResults, setItemResults] = useState<Record<string, TestingItemRunResult>>({});
  const [groupResults, setGroupResults] = useState<Record<string, TestingGroupRunResult>>({});
  const [isRunning, setIsRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [expandedEvidenceIds, setExpandedEvidenceIds] = useState<Record<string, boolean>>({});
  const [specimenFilters, setSpecimenFilters] = useState<Record<string, SpecimenFilter>>({});

  const activeGroupId = resolveGroupId(selectionId);
  const isGroupView =
    selectionId === 't-foundations' ||
    selectionId === 't-behavioral' ||
    selectionId === 't-contracts';
  const currentItemResult = !isGroupView ? itemResults[selectionId] : undefined;
  const currentGroupResult = isGroupView ? groupResults[activeGroupId] : undefined;
  const info = ITEM_EXPLANATIONS[selectionId] || ITEM_EXPLANATIONS[activeGroupId];

  const browserClockStatus = useMemo(() => {
    const tzOffsetMinutes = new Date().getTimezoneOffset(); // -420 means UTC+7
    const tzName = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Unknown';
    const isVnOffset = tzOffsetMinutes === -420;

    if (!currentItemResult || selectionId !== 't-1.2' || !currentItemResult.metadata) {
      return {
        isVnOffset,
        tzName,
        driftSeconds: null as number | null,
        isAligned: isVnOffset,
      };
    }

    const serverEpoch = Number(currentItemResult.metadata.server_utc_epoch_ms);
    const driftSeconds = Number.isFinite(serverEpoch)
      ? Math.round(Math.abs(Date.now() - serverEpoch) / 1000)
      : null;

    return {
      isVnOffset,
      tzName,
      driftSeconds,
      isAligned: isVnOffset && (driftSeconds === null || driftSeconds <= 60),
    };
  }, [currentItemResult, selectionId]);

  const applyDefaultExpanded = (items: TestingItemRunResult[]) => {
    setExpandedEvidenceIds((prev) => {
      const next = { ...prev };
      for (const item of items) {
        let openedAny = false;
        for (const chk of item.checks || []) {
          const hasPayload = (chk.specimens && chk.specimens.length > 0) || (chk.evidence && chk.evidence.length > 0);
          if (hasPayload && (chk.status === 'FAIL' || chk.status === 'WARN')) {
            next[chk.id] = true;
            openedAny = true;
          }
        }
        if (!openedAny) {
          const firstWithPayload = (item.checks || []).find(
            (chk) => (chk.specimens && chk.specimens.length > 0) || (chk.evidence && chk.evidence.length > 0)
          );
          if (firstWithPayload) {
            next[firstWithPayload.id] = true;
          }
        }
      }
      return next;
    });
  };

  const runGroupChecks = async () => {
    setIsRunning(true);
    setRunError(null);
    try {
      const res: TestingGroupRunResult = await apiClient.runTestingGroup(activeGroupId);
      if (res.error) {
        setRunError(res.error);
        return;
      }
      setGroupResults((prev) => ({ ...prev, [activeGroupId]: res }));
      const mapped: Record<string, TestingItemRunResult> = {};
      for (const item of res.items || []) {
        mapped[item.item_id] = item;
      }
      setItemResults((prev) => ({ ...prev, ...mapped }));
      applyDefaultExpanded(res.items || []);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Không kết nối được Gateway /testing/run';
      setRunError(
        msg.includes('(404)')
          ? `${msg} — Gateway (:8000) đang chạy bản cũ chưa nạp route /api/v1/copilot/testing/run. Hãy khởi động lại Gateway để nhận API mới.`
          : msg
      );
    } finally {
      setIsRunning(false);
    }
  };

  const runSingleCheck = async () => {
    setIsRunning(true);
    setRunError(null);
    try {
      const res: TestingItemRunResult = await apiClient.runTestingItem(selectionId);
      if (res.error) {
        setRunError(res.error);
        return;
      }
      setItemResults((prev) => ({ ...prev, [selectionId]: res }));
      applyDefaultExpanded([res]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Không kết nối được Gateway /testing/run';
      setRunError(
        msg.includes('(404)')
          ? `${msg} — Gateway (:8000) đang chạy bản cũ chưa nạp route /api/v1/copilot/testing/run. Hãy khởi động lại Gateway để nhận API mới.`
          : msg
      );
    } finally {
      setIsRunning(false);
    }
  };

  const toggleEvidence = (rowId: string) => {
    setExpandedEvidenceIds((prev) => ({ ...prev, [rowId]: !prev[rowId] }));
  };

  const activeResult = isGroupView ? currentGroupResult : currentItemResult;

  const distributionStats = useMemo(() => {
    if (!activeResult) return null;
    if (isGroupView && currentGroupResult) {
      const counts = { PASS: 0, WARN: 0, FAIL: 0, PENDING: 0 };
      for (const it of currentGroupResult.items || []) {
        if (it.status === 'PASS') counts.PASS += 1;
        else if (it.status === 'WARN') counts.WARN += 1;
        else if (it.status === 'PENDING') counts.PENDING += 1;
        else counts.FAIL += 1;
      }
      const total = currentGroupResult.items.length;
      return { unitLabel: 'hạng mục', total, ...counts };
    }
    if (!isGroupView && currentItemResult) {
      const allSpecimens: TestingSpecimen[] = (currentItemResult.checks || []).flatMap(
        (c) => c.specimens || []
      );
      const sourceList: Array<{ status: string }> =
        allSpecimens.length > 0 ? allSpecimens : currentItemResult.checks || [];
      const counts = { PASS: 0, WARN: 0, FAIL: 0, PENDING: 0 };
      for (const row of sourceList) {
        if (row.status === 'PASS') counts.PASS += 1;
        else if (row.status === 'WARN') counts.WARN += 1;
        else if (row.status === 'PENDING') counts.PENDING += 1;
        else counts.FAIL += 1;
      }
      return {
        unitLabel: allSpecimens.length > 0 ? 'mẫu kiểm chứng' : 'hạng mục kiểm tra',
        total: sourceList.length,
        ...counts,
      };
    }
    return null;
  }, [activeResult, isGroupView, currentGroupResult, currentItemResult]);

  const renderDistributionBar = () => {
    if (!distributionStats || distributionStats.total === 0) return null;
    const { total, PASS, WARN, FAIL, PENDING, unitLabel } = distributionStats;
    const pct = (n: number) => `${((n / total) * 100).toFixed(1)}%`;
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
          <span className="font-semibold text-slate-800">
            Phân bổ kết quả ({total} {unitLabel})
          </span>
          <div className="flex flex-wrap items-center gap-3 font-medium">
            <span className="text-emerald-700">Đạt: {PASS} ({pct(PASS)})</span>
            {WARN > 0 && <span className="text-amber-700">Cảnh báo: {WARN} ({pct(WARN)})</span>}
            {FAIL > 0 && <span className="text-rose-700">Lỗi: {FAIL} ({pct(FAIL)})</span>}
            {PENDING > 0 && <span className="text-slate-500">Chờ nạp: {PENDING}</span>}
          </div>
        </div>
        <div className="w-full h-2.5 rounded-full bg-slate-100 overflow-hidden flex">
          {PASS > 0 && (
            <div
              className="bg-emerald-500 h-full transition-all"
              style={{ width: `${(PASS / total) * 100}%` }}
              title={`PASS: ${PASS}`}
            />
          )}
          {WARN > 0 && (
            <div
              className="bg-amber-400 h-full transition-all"
              style={{ width: `${(WARN / total) * 100}%` }}
              title={`WARN: ${WARN}`}
            />
          )}
          {FAIL > 0 && (
            <div
              className="bg-rose-500 h-full transition-all"
              style={{ width: `${(FAIL / total) * 100}%` }}
              title={`FAIL: ${FAIL}`}
            />
          )}
          {PENDING > 0 && (
            <div
              className="bg-slate-300 h-full transition-all"
              style={{ width: `${(PENDING / total) * 100}%` }}
              title={`PENDING: ${PENDING}`}
            />
          )}
        </div>
      </div>
    );
  };

  const renderSpecimensBlock = (row: TestingCheckRow) => {
    const specimens = row.specimens || [];
    const filter = specimenFilters[row.id] || 'ALL';
    const passCount = specimens.filter((s) => s.status === 'PASS').length;
    const attnCount = specimens.length - passCount;
    const visibleSpecimens =
      filter === 'PASS'
        ? specimens.filter((s) => s.status === 'PASS')
        : filter === 'ATTENTION'
          ? specimens.filter((s) => s.status !== 'PASS')
          : specimens;

    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          {row.dataset_source ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-[12px] text-slate-700 font-medium">
              <Database className="w-3.5 h-3.5 text-blue-600 shrink-0" />
              <span>Nguồn mẫu: {row.dataset_source}</span>
            </span>
          ) : (
            <span />
          )}

          {specimens.length > 0 && (
            <div className="inline-flex items-center gap-1 rounded-lg bg-slate-200/70 p-0.5 text-[12px]">
              {(
                [
                  { id: 'ALL' as SpecimenFilter, text: `Tất cả (${specimens.length})` },
                  { id: 'PASS' as SpecimenFilter, text: `Đạt (${passCount})` },
                  { id: 'ATTENTION' as SpecimenFilter, text: `Cảnh báo / Lỗi (${attnCount})` },
                ]
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setSpecimenFilters((prev) => ({ ...prev, [row.id]: tab.id }))}
                  className={`px-2.5 py-1 rounded-md font-medium transition-colors cursor-pointer ${
                    filter === tab.id
                      ? 'bg-white text-slate-900 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {tab.text}
                </button>
              ))}
            </div>
          )}
        </div>

        {specimens.length > 0 ? (
          <div className="max-h-[340px] overflow-auto rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left border-collapse min-w-[680px] text-[12.5px]">
              <thead className="sticky top-0 bg-slate-100 border-b border-slate-200 text-slate-600 font-semibold z-10">
                <tr>
                  <th className="py-2 px-3 w-[15%]">Mã / Lát cắt</th>
                  <th className="py-2 px-3 w-[33%]">Dữ liệu đầu vào (Input)</th>
                  <th className="py-2 px-3 w-[21%]">Kỳ vọng (Expected)</th>
                  <th className="py-2 px-3 w-[23%]">Thực tế quan sát (Observed)</th>
                  <th className="py-2 px-3 w-[8%] text-right">Kết quả</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleSpecimens.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-4 px-3 text-center text-slate-500">
                      Không có mẫu nào thuộc bộ lọc này.
                    </td>
                  </tr>
                ) : (
                  visibleSpecimens.map((sp) => (
                    <tr
                      key={sp.id}
                      className={
                        sp.status === 'FAIL'
                          ? 'bg-rose-50/50'
                          : sp.status === 'WARN'
                            ? 'bg-amber-50/40'
                            : 'hover:bg-slate-50/70'
                      }
                    >
                      <td className="py-2 px-3 align-top font-mono text-[12px] font-semibold text-slate-700">
                        {sp.label || sp.id}
                      </td>
                      <td className="py-2 px-3 align-top text-slate-800 break-words">{sp.input_data}</td>
                      <td className="py-2 px-3 align-top text-slate-600 break-words">{sp.expected}</td>
                      <td className="py-2 px-3 align-top font-mono text-[12px] text-slate-800 break-words">
                        {sp.observed}
                      </td>
                      <td className="py-2 px-3 align-top text-right whitespace-nowrap">
                        {renderStatusPill(sp.status)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <ul className="space-y-1.5 text-[13px] font-mono text-slate-700 list-disc pl-5">
            {row.evidence.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        )}
      </div>
    );
  };

  const renderChecksTable = (checks: TestingCheckRow[]) => (
    <div className="overflow-x-auto rounded-xl border border-slate-200">
      <table className="w-full text-left border-collapse min-w-[600px]">
        <thead>
          <tr className="bg-slate-50 border-b border-slate-200 text-[13px] font-semibold text-slate-600">
            <th className="py-3 px-4">Hạng mục kiểm tra</th>
            <th className="py-3 px-4">Phạm vi</th>
            <th className="py-3 px-4">Trạng thái</th>
            <th className="py-3 px-4">Chi tiết & Bằng chứng mẫu</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 bg-white text-[14px]">
          {checks.map((row) => {
            const specCount = row.specimens?.length || 0;
            const evCount = row.evidence?.length || 0;
            const hasDetails = specCount > 0 || evCount > 0 || Boolean(row.dataset_source);
            const isOpen = Boolean(expandedEvidenceIds[row.id]);
            const toggleCount = specCount > 0 ? specCount : evCount;
            return (
              <React.Fragment key={row.id}>
                <tr className="hover:bg-slate-50/70">
                  <td className="py-3 px-4 font-semibold text-slate-900">{row.name}</td>
                  <td className="py-3 px-4 text-slate-500 font-mono text-[13px]">{row.scope}</td>
                  <td className="py-3 px-4 whitespace-nowrap">{renderStatusPill(row.status)}</td>
                  <td className="py-3 px-4 text-slate-700 leading-relaxed">
                    <div className="flex items-start justify-between gap-2">
                      <span>{row.detail}</span>
                      {hasDetails && (
                        <button
                          type="button"
                          onClick={() => toggleEvidence(row.id)}
                          className="inline-flex items-center gap-1 text-[13px] font-semibold text-blue-600 hover:text-blue-800 shrink-0 cursor-pointer"
                        >
                          {isOpen
                            ? 'Ẩn mẫu'
                            : toggleCount > 0
                              ? `Xem mẫu (${toggleCount})`
                              : 'Chi tiết'}
                          {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
                {hasDetails && isOpen && (
                  <tr className="bg-slate-50/90">
                    <td colSpan={4} className="px-4 py-3.5">
                      {renderSpecimensBlock(row)}
                    </td>
                  </tr>
                )}
              </React.Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className="p-6 space-y-5">
      {/* 1. Prominent Top Action Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-50 border border-slate-200 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={isGroupView ? runGroupChecks : runSingleCheck}
            disabled={isRunning}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-[14px] font-semibold shadow-sm transition-colors cursor-pointer"
          >
            {isRunning ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {isRunning
              ? 'Đang kiểm tra...'
              : isGroupView
                ? 'Chạy kiểm tra nhóm này'
                : 'Chạy kiểm tra'}
          </button>
        </div>

        {activeResult && (
          <div className="flex flex-wrap items-center gap-2.5 text-[13px] text-slate-600">
            {renderStatusPill(activeResult.status)}
            <span className="font-mono font-medium">{activeResult.duration_ms.toFixed(0)} ms</span>
            <span className="text-slate-400">• Lúc {activeResult.executed_at}</span>
          </div>
        )}
      </div>

      {/* 2. Concise Role & Mechanism Strip */}
      <div className="rounded-xl bg-slate-50/70 border border-slate-200/80 p-4 space-y-1.5 text-[14px] text-slate-700 leading-relaxed">
        <div className="flex items-start gap-2.5">
          <Info className="w-4 h-4 text-blue-600 shrink-0 mt-1" />
          <div className="space-y-1">
            <p>
              <span className="font-semibold text-slate-900">Vai trò:</span> {info.role}
            </p>
            <p className="text-slate-600">
              <span className="font-semibold text-slate-800">Cơ chế:</span> {info.mechanism}
            </p>
          </div>
        </div>
      </div>

      {/* 3. Live UI Clock Check (T-1.2) */}
      {selectionId === 't-1.2' && (
        <div
          className={`rounded-xl border px-4 py-3 text-[14px] flex flex-wrap items-center justify-between gap-2 ${
            browserClockStatus.isAligned
              ? 'bg-emerald-50/70 border-emerald-200 text-emerald-900'
              : 'bg-rose-50 border-rose-300 text-rose-900'
          }`}
        >
          <div className="flex items-center gap-2.5">
            {browserClockStatus.isAligned ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
            )}
            <span>
              {browserClockStatus.isAligned ? (
                <>
                  Đồng hồ giao diện đang dùng giờ chuẩn Việt Nam (+07:00 •{' '}
                  <span className="font-mono">{browserClockStatus.tzName}</span>)
                  {browserClockStatus.driftSeconds !== null && (
                    <span className="ml-1 text-emerald-700">
                      — lệch {browserClockStatus.driftSeconds}s so với backend.
                    </span>
                  )}
                </>
              ) : (
                <>
                  <strong>Cảnh báo lệch giờ chuẩn:</strong> Trình duyệt đang ở{' '}
                  <span className="font-mono">{browserClockStatus.tzName}</span>
                  {browserClockStatus.driftSeconds !== null
                    ? ` (lệch ${browserClockStatus.driftSeconds}s so với chuẩn VN +07:00).`
                    : ' (không phải múi giờ chuẩn Việt Nam +07:00).'}
                </>
              )}
            </span>
          </div>
        </div>
      )}

      {/* Error State */}
      {runError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-[14px] text-rose-800">
          <strong>Không chạy được kiểm tra:</strong> {runError}
        </div>
      )}

      {/* Visual Distribution Bar */}
      {renderDistributionBar()}

      {/* 4A. Group View Summary Table */}
      {isGroupView && currentGroupResult && (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left border-collapse min-w-[580px]">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[13px] font-semibold text-slate-600">
                <th className="py-3 px-4">Mã</th>
                <th className="py-3 px-4">Hạng mục</th>
                <th className="py-3 px-4">Tóm tắt</th>
                <th className="py-3 px-4">Mẫu đối chứng</th>
                <th className="py-3 px-4">Trạng thái</th>
                <th className="py-3 px-4 text-right">Chi tiết</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white text-[14px]">
              {currentGroupResult.items.map((it) => {
                const totalSpecs = (it.checks || []).reduce(
                  (acc, c) => acc + (c.specimens?.length || 0),
                  0
                );
                return (
                  <tr key={it.item_id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4 font-mono font-bold text-slate-700">{it.code}</td>
                    <td className="py-3 px-4 font-semibold text-slate-900">{it.title}</td>
                    <td className="py-3 px-4 text-slate-600">
                      {it.summary_metrics.map((m) => `${m.label}: ${m.value}`).join(' • ')}
                    </td>
                    <td className="py-3 px-4 font-mono text-[13px] text-slate-600">
                      {totalSpecs > 0 ? `${totalSpecs} mẫu` : '—'}
                    </td>
                    <td className="py-3 px-4">{renderStatusPill(it.status)}</td>
                    <td className="py-3 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => onSelectItem(it.item_id)}
                        className="inline-flex items-center gap-1 text-[14px] font-semibold text-blue-600 hover:text-blue-800 cursor-pointer"
                      >
                        Mở <ChevronRight className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* 4B. Single Item Metrics + Checks Table */}
      {!isGroupView && currentItemResult && (
        <div className="space-y-4">
          {currentItemResult.summary_metrics.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {currentItemResult.summary_metrics.map((m) => (
                <div
                  key={m.label}
                  className="rounded-xl border border-slate-200 bg-white px-4 py-3"
                >
                  <div className="text-[13px] font-medium text-slate-500">{m.label}</div>
                  <div className="mt-1 text-lg font-bold text-slate-950 tabular-nums">{m.value}</div>
                </div>
              ))}
            </div>
          )}
          {renderChecksTable(currentItemResult.checks)}
        </div>
      )}

      {/* Empty Before First Run */}
      {!activeResult && !runError && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/50 p-7 text-center text-[14px] text-slate-500">
          Bấm nút <strong className="text-slate-800">Chạy kiểm tra</strong> ở thanh trên để chạy trực tiếp trên mã nguồn và dữ liệu thật.
        </div>
      )}
    </div>
  );
};
