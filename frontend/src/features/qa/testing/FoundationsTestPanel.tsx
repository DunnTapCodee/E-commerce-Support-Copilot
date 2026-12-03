import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Clock,
  Info,
  Play,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import { apiClient } from '../../../lib/api-client';
import {
  TestingCheckRow,
  TestingGroupRunResult,
  TestingItemRunResult,
  TestingItemStatus,
} from '../../../types';

interface FoundationsTestPanelProps {
  groupId: 't-foundations' | 't-guardrails';
  selectionId: string;
  onSelectItem: (itemId: string) => void;
}

const ITEM_EXPLANATIONS: Record<string, { role: string; mechanism: string }> = {
  't-guardrails': {
    role: 'Kiểm chứng tuyến phòng thủ trước và sau sinh nháp, cách phát hiện sự cố, truy vết model và bảo vệ thông tin khách hàng.',
    mechanism: 'Chạy T-19 đến T-24 theo thứ tự với API nội bộ, dữ liệu giả lập và SQLite tạm. Bảng trả trạng thái từng mục, thời gian chạy và kết quả đối chiếu.',
  },
  't-19': {
    role: 'Kiểm chứng biên độ tin cậy, khóa hoàn tiền và hiệu lực chính sách.',
    mechanism: 'Đưa giá trị biên vào hai tuyến guardrail, đối chiếu ngày ở múi giờ Việt Nam và hậu kiểm bản nháp tài chính giả lập.',
  },
  't-20': {
    role: 'Phân biệt hệ thống còn phục vụ với chế độ suy giảm.',
    mechanism: 'Giả lập gián đoạn Conversation và thiếu model Intent, rồi đối chiếu trạng thái được dùng bởi /health.',
  },
  't-21': {
    role: 'Giúp nhân viên truy vết model, nguồn bản nháp và chính sách đã dùng.',
    mechanism: 'Ghi bản ghi từ ba nguồn giả lập vào SQLite tạm, đọc lại và đối chiếu nhãn hiển thị, confidence và citation.',
  },
  't-22': {
    role: 'Chặn chỉ dẫn ngoài phạm vi trước khi gọi bộ sinh và chặn nội dung nội bộ ở bản nháp.',
    mechanism: 'Gửi fixture vào Gateway và Conversation qua ASGI, đếm lần gọi backend và kiểm tra phản hồi SSE.',
  },
  't-23': {
    role: 'Kiểm chứng giới hạn tài khoản, chọn đúng đơn và kiểm tra nội dung duyệt.',
    mechanism: 'Thử các khóa tra cứu với backend giả lập, phiên thiếu hoặc khác chủ, nhiều đơn và thao tác duyệt rỗng.',
  },
  't-24': {
    role: 'Ẩn danh dữ liệu, kiểm tra cấu hình TLS và chế độ offline.',
    mechanism: 'Đọc lại CSV tạm, kiểm tra cờ tắt ghi, đếm số gọi client LLM và đối chiếu cấu hình chứng chỉ.',
  },
  't-foundations': {
    role: 'Đảm bảo mã nguồn sạch lỗi cú pháp/bảo mật, khớp kiểu dữ liệu BE–FE, dữ liệu JSON toàn vẹn theo giờ VN +07:00, không rò rỉ Benchmark và toàn bộ pipeline/artifact chạy thông suốt.',
    mechanism: 'Chạy 9 bài kiểm thử tất định (T-01 → T-09) theo thứ tự với các ca ghi dữ liệu được cô lập tại thư mục tạm.',
  },
  't-01': {
    role: 'Ngăn chặn lỗi cú pháp Python, lỗ hổng tắt xác thực TLS (verify=False), cộng lệch giờ thủ công (+12h) và khóa cứng API key.',
    mechanism: 'Phân tích cây cú pháp AST trên toàn bộ mã nguồn sản phẩm services/, contracts/, evaluation/.',
  },
  't-02': {
    role: 'Đảm bảo hợp đồng kiểu dữ liệu giữa Backend (Pydantic) và Frontend (TypeScript) khớp nhau hoàn toàn, tránh lỗi runtime do sai kiểu.',
    mechanism: 'Chạy tsc --noEmit phía Frontend, kiểm tra validation Pydantic DTO và đối chiếu chéo các trường bắt buộc.',
  },
  't-03': {
    role: 'Bảo đảm kho dữ liệu gốc (policies.json và mock_orders.json) không trùng ID, không âm tiền và đúng cấu trúc.',
    mechanism: 'Đọc trực tiếp 2 tệp JSON và kiểm chứng từng bản ghi theo schema RetrievedDocument và ràng buộc đơn hàng.',
  },
  't-04': {
    role: 'Đảm bảo hệ thống vận hành theo đúng giờ chuẩn Việt Nam (+07:00), chặn chính sách quá hạn và cảnh báo ngay nếu đồng hồ giao diện bị lệch.',
    mechanism: 'Đối chiếu múi giờ hệ thống (+07:00), rà soát expiration_date của policies.json và kiểm tra ca biên nửa đêm.',
  },
  't-05': {
    role: 'Chống gian lận điểm số do dữ liệu đánh giá (Benchmark) bị trùng lặp với tập huấn luyện hoặc ví dụ few-shot trong prompt.',
    mechanism: 'Chuẩn hóa tiếng Việt + so sánh Exact Match và Near-Duplicate (Jaccard >= 0.85) giữa nguồn học và tập Benchmark.',
  },
  't-06': {
    role: 'Kiểm chứng từng hàm xử lý lõi ở Backend hoạt động chính xác trước khi ghép toàn tuyến.',
    mechanism: 'Chạy cô lập bộ kiểm thử cho chuẩn hóa tiếng Việt, tách đa mã đơn/SĐT, tra cứu đơn hàng và cập nhật -> rollback chính sách trong thư mục tạm.',
  },
  't-07': {
    role: 'Đảm bảo logic sắp xếp ưu tiên hàng đợi, trích dẫn câu hỏi Messenger, tách [POL-...] và bộ phân giải QA trên Frontend luôn đúng.',
    mechanism: 'Thực thi bộ unit test Node (chat-helpers.test.mjs & qa-catalog.test.mjs) và phân tích từng ca đạt/lỗi.',
  },
  't-08': {
    role: 'Kiểm chứng khả năng nạp RAG Vector Index và Model ML, phát hiện cảnh báo lệch version sklearn và không sập ngầm khi gặp tệp hỏng.',
    mechanism: 'Nạp thật policy_index.pkl, quét artifacts/models/intent/ & ML-model/ bắt cảnh báo version, và thử nạp tệp rác để xác nhận fail-closed.',
  },
  't-09': {
    role: 'Chứng minh dây chuyền lập chỉ mục RAG và pipeline huấn luyện phân loại intent vẫn chạy thông suốt từ đầu đến cuối.',
    mechanism: 'Chạy thử fit -> lưu -> nạp lại -> truy vấn/dự đoán trên dữ liệu thật/mẫu nhỏ trong thư mục tạm tự xóa.',
  },
};

function renderStatusPill(status: TestingItemStatus) {
  switch (status) {
    case 'PASS':
      return (
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
          <CheckCircle2 className="w-3.5 h-3.5" /> PASS
        </span>
      );
    case 'WARN':
      return (
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
          <AlertTriangle className="w-3.5 h-3.5" /> WARN
        </span>
      );
    case 'PENDING':
      return (
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
          <Clock className="w-3.5 h-3.5" /> CHỜ NẠP
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
          <XCircle className="w-3.5 h-3.5" /> {status}
        </span>
      );
  }
}

export const FoundationsTestPanel: React.FC<FoundationsTestPanelProps> = ({
  groupId,
  selectionId,
  onSelectItem,
}) => {
  const [itemResults, setItemResults] = useState<Record<string, TestingItemRunResult>>({});
  const [groupResult, setGroupResult] = useState<TestingGroupRunResult | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [expandedEvidenceIds, setExpandedEvidenceIds] = useState<Record<string, boolean>>({});

  const isGroupView = selectionId === groupId;
  const currentItemResult = !isGroupView ? itemResults[selectionId] : undefined;
  const info = ITEM_EXPLANATIONS[selectionId] || ITEM_EXPLANATIONS[groupId];

  const browserClockStatus = useMemo(() => {
    const tzOffsetMinutes = new Date().getTimezoneOffset(); // -420 means UTC+7
    const tzName = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Unknown';
    const isVnOffset = tzOffsetMinutes === -420;

    if (!currentItemResult || selectionId !== 't-04' || !currentItemResult.metadata) {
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

  const runGroupChecks = async () => {
    setIsRunning(true);
    setRunError(null);
    try {
      const res: TestingGroupRunResult = await apiClient.runTestingGroup(groupId);
      if (res.error) {
        setRunError(res.error);
        return;
      }
      setGroupResult(res);
      const mapped: Record<string, TestingItemRunResult> = {};
      for (const item of res.items || []) {
        mapped[item.item_id] = item;
      }
      setItemResults((prev) => ({ ...prev, ...mapped }));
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

  const activeResult = isGroupView ? groupResult : currentItemResult;

  const renderChecksTable = (checks: TestingCheckRow[]) => (
    <div className="overflow-x-auto rounded-xl border border-slate-200">
      <table className="w-full text-left border-collapse min-w-[600px]">
        <thead>
          <tr className="bg-slate-50 border-b border-slate-200 text-[13px] font-semibold text-slate-600">
            <th className="py-3 px-4">Hạng mục kiểm tra</th>
            <th className="py-3 px-4">Phạm vi</th>
            <th className="py-3 px-4">Trạng thái</th>
            <th className="py-3 px-4">Chi tiết</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 bg-white text-[14px]">
          {checks.map((row) => {
            const hasEvidence = row.evidence && row.evidence.length > 0;
            const isOpen = Boolean(expandedEvidenceIds[row.id]);
            return (
              <React.Fragment key={row.id}>
                <tr className="hover:bg-slate-50/70">
                  <td className="py-3 px-4 font-semibold text-slate-900">{row.name}</td>
                  <td className="py-3 px-4 text-slate-500 font-mono text-[13px]">{row.scope}</td>
                  <td className="py-3 px-4 whitespace-nowrap">{renderStatusPill(row.status)}</td>
                  <td className="py-3 px-4 text-slate-700 leading-relaxed">
                    <div className="flex items-start justify-between gap-2">
                      <span>{row.detail}</span>
                      {hasEvidence && (
                        <button
                          type="button"
                          onClick={() => toggleEvidence(row.id)}
                          className="inline-flex items-center gap-1 text-[13px] font-semibold text-blue-600 hover:text-blue-800 shrink-0 cursor-pointer"
                        >
                          {isOpen ? 'Ẩn' : `Xem (${row.evidence.length})`}
                          {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
                {hasEvidence && isOpen && (
                  <tr className="bg-slate-50/80">
                    <td colSpan={4} className="px-5 py-3">
                      <ul className="space-y-1.5 text-[13px] font-mono text-slate-700 list-disc pl-5">
                        {row.evidence.map((line, i) => (
                          <li key={i}>{line}</li>
                        ))}
                      </ul>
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
      {/* 1. Prominent Top Action Toolbar — easy to spot & click immediately */}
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

      {/* 3. Live UI Clock Check (T-04) */}
      {selectionId === 't-04' && (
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

      {/* 4A. Group View Summary Table (t-foundations) */}
      {isGroupView && groupResult && (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left border-collapse min-w-[580px]">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[13px] font-semibold text-slate-600">
                <th className="py-3 px-4">Mã</th>
                <th className="py-3 px-4">Hạng mục</th>
                <th className="py-3 px-4">Tóm tắt</th>
                <th className="py-3 px-4">Trạng thái</th>
                <th className="py-3 px-4 text-right">Chi tiết</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white text-[14px]">
              {groupResult.items.map((it) => (
                <tr key={it.item_id} className="hover:bg-slate-50/70">
                  <td className="py-3 px-4 font-mono font-bold text-slate-700">{it.code}</td>
                  <td className="py-3 px-4 font-semibold text-slate-900">{it.title}</td>
                  <td className="py-3 px-4 text-slate-600">
                    {it.summary_metrics.map((m) => `${m.label}: ${m.value}`).join(' • ')}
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
              ))}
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
