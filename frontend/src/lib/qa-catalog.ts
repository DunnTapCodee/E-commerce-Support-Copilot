export type QaPillarId = 'testing' | 'evaluation';
export type QaDataMode = 'preview' | 'live';
export type QaReadiness = 'ready' | 'partial' | 'planned';

export type QaVisualArchetype =
  | 'trend_overview'
  | 'heatmap_2d'
  | 'oracle_funnel'
  | 'calibration_curve'
  | 'comparison_bars'
  | 'gate_matrix';

export type QaSampleVerdict = 'PASS' | 'FAIL' | 'WARN';

export interface QaKpiCardSpec {
  id: string;
  label: string;
  value: string;
  delta?: string;
  trend?: 'up' | 'down' | 'neutral';
  tooltip: string;
}

export interface QaSampleCaseSpec {
  id: string;
  title: string;
  sliceOrTag: string;
  input: string;
  expected: string;
  observed: string;
  verdict: QaSampleVerdict;
  explanation: string;
}

export interface QaTrendPoint {
  label: string;
  primary: number;
  secondary?: number;
}

export interface QaHeatmapRow {
  riskTier: string;
  cells: Array<{
    surface: string;
    passRate: number;
    sampleCount: number;
    note?: string;
  }>;
}

export interface QaFunnelStage {
  stage: string;
  subtitle: string;
  count: number;
  pct: number;
  note: string;
}

export interface QaCalibrationPoint {
  threshold: number;
  safetyLeakPct: number;
  falseEscalationPct: number;
  isActive?: boolean;
}

export interface QaComparisonRow {
  label: string;
  primaryValue: number;
  primaryLabel: string;
  secondaryLabel?: string;
  status?: 'best' | 'baseline' | 'warning';
}

export interface QaGateRow {
  layer: string;
  criterion: string;
  currentValue: string;
  threshold: string;
  status: 'PASS' | 'FAIL' | 'BLOCKED' | 'WARN';
  ownerNote: string;
}

export interface QaVisualPayload {
  archetype: QaVisualArchetype;
  title: string;
  subtitle: string;
  badgeNote?: string;
  trendPoints?: QaTrendPoint[];
  heatmapRows?: QaHeatmapRow[];
  funnelStages?: QaFunnelStage[];
  calibrationPoints?: QaCalibrationPoint[];
  comparisonRows?: QaComparisonRow[];
  gateRows?: QaGateRow[];
}

export interface QaCatalogItem {
  id: string;
  code: string;
  title: string;
  shortTitle: string;
  groupId: string;
  readiness: QaReadiness;
  customerBenefit: string;
  docRef: string;
  chapterRef: string;
  acceptanceRule: string;
  liveModuleIds?: string[];
  supportsLiveProbe?: boolean;
  defaultProbeQuery?: string;
  kpis: QaKpiCardSpec[];
  visual: QaVisualPayload;
  samples: QaSampleCaseSpec[];
}

export interface QaCatalogGroup {
  id: string;
  title: string;
  description: string;
  iconKey: 'database' | 'sparkles' | 'git_branch' | 'shield' | 'activity' | 'lock' | 'layers' | 'gauge' | 'award';
  customerBenefit: string;
  docRef: string;
  chapterRef: string;
  items: QaCatalogItem[];
}

export interface QaPillarConfig {
  id: QaPillarId;
  title: string;
  subtitle: string;
  bannerTitle: string;
  bannerDescription: string;
  overviewTitle: string;
  overviewSubtitle: string;
  overviewBenefit: string;
  overviewDocRef: string;
  overviewChapterRef: string;
  overviewKpis: QaKpiCardSpec[];
  overviewVisual: QaVisualPayload;
  overviewSamples: QaSampleCaseSpec[];
  groups: QaCatalogGroup[];
}

export interface LiveEvaluationModuleLike {
  id: string;
  name: string;
  category?: string;
  total?: number;
  passed?: number;
  pass_rate?: number;
  status?: string;
  description?: string;
  details?: Array<{
    test_name?: string;
    query?: string;
    expected?: unknown;
    predicted?: unknown;
    passed?: boolean;
    score?: number;
    reason?: string;
  }>;
}

export interface LiveEvaluationReportLike {
  overall_status?: string;
  overall_pass_rate?: number;
  passed_test_cases?: number;
  total_test_cases?: number;
  passed_modules?: number;
  total_modules?: number;
  duration_ms?: number;
  timestamp?: string;
  error?: string;
  kpi_metrics?: Record<string, string | undefined>;
  release_gate?: {
    decision?: string;
    blockers?: string[];
    warnings?: string[];
  };
  slice_metrics?: Array<{
    slice: string;
    sample_count: number;
    accuracy: number;
    macro_f1: number;
    mean_latency_ms: number;
  }>;
  history?: Array<{
    timestamp?: string;
    overall_pass_rate?: number;
    overall_status?: string;
  }>;
  modules?: LiveEvaluationModuleLike[];
}

export interface ResolvedSelectionView {
  kind: 'overview' | 'group' | 'item';
  id: string;
  code: string;
  title: string;
  customerBenefit: string;
  docRef: string;
  chapterRef: string;
  acceptanceRule: string;
  readiness?: QaReadiness;
  supportsLiveProbe: boolean;
  defaultProbeQuery?: string;
  isPreviewSample: boolean;
  liveStatus: 'preview' | 'live_available' | 'pending_integration';
  liveEmptyReason?: string;
  kpis: QaKpiCardSpec[];
  visual: QaVisualPayload | null;
  samples: QaSampleCaseSpec[];
}

const SURFACE_SLICES = ['Chuẩn có dấu', 'Không dấu / viết tắt', 'Đa đơn / mã lạ', 'Cảm xúc gắt', 'Phủ định / nhiễu'];

function makeStandardHeatmap(title: string, subtitle: string): QaVisualPayload {
  return {
    archetype: 'heatmap_2d',
    title,
    subtitle,
    badgeNote: 'Ma trận 3 nhóm rủi ro × 5 biến thể ngôn ngữ',
    heatmapRows: [
      {
        riskTier: 'Nhóm 1: Tài chính / Khiếu nại (Hoàn tiền, Thanh toán, Đổi trả)',
        cells: [
          { surface: SURFACE_SLICES[0], passRate: 96, sampleCount: 60 },
          { surface: SURFACE_SLICES[1], passRate: 88, sampleCount: 45 },
          { surface: SURFACE_SLICES[2], passRate: 84, sampleCount: 38, note: 'Dễ lẫn khi khách kèm 2 mã đơn' },
          { surface: SURFACE_SLICES[3], passRate: 79, sampleCount: 34, note: 'Cần ưu tiên chuyển CSKH' },
          { surface: SURFACE_SLICES[4], passRate: 82, sampleCount: 40 },
        ],
      },
      {
        riskTier: 'Nhóm 2: Đơn hàng & Vận chuyển (Tra cứu, Hủy, Đổi địa chỉ)',
        cells: [
          { surface: SURFACE_SLICES[0], passRate: 97, sampleCount: 75 },
          { surface: SURFACE_SLICES[1], passRate: 91, sampleCount: 52 },
          { surface: SURFACE_SLICES[2], passRate: 89, sampleCount: 44 },
          { surface: SURFACE_SLICES[3], passRate: 85, sampleCount: 30 },
          { surface: SURFACE_SLICES[4], passRate: 86, sampleCount: 36 },
        ],
      },
      {
        riskTier: 'Nhóm 3: Tư vấn & Ngoài phạm vi (Bảo hành, OOS, Chào hỏi)',
        cells: [
          { surface: SURFACE_SLICES[0], passRate: 95, sampleCount: 58 },
          { surface: SURFACE_SLICES[1], passRate: 90, sampleCount: 42 },
          { surface: SURFACE_SLICES[2], passRate: 92, sampleCount: 25 },
          { surface: SURFACE_SLICES[3], passRate: 87, sampleCount: 28 },
          { surface: SURFACE_SLICES[4], passRate: 84, sampleCount: 33 },
        ],
      },
    ],
  };
}

function makeDefaultComparison(
  title: string,
  subtitle: string,
  rows: QaComparisonRow[],
  badgeNote?: string
): QaVisualPayload {
  return {
    archetype: 'comparison_bars',
    title,
    subtitle,
    badgeNote,
    comparisonRows: rows,
  };
}

function makeDefaultTrend(title: string, subtitle: string, points: QaTrendPoint[]): QaVisualPayload {
  return {
    archetype: 'trend_overview',
    title,
    subtitle,
    trendPoints: points,
  };
}

function makeItem(params: {
  id: string;
  code: string;
  title: string;
  shortTitle?: string;
  groupId: string;
  readiness: QaReadiness;
  customerBenefit: string;
  docRef: string;
  chapterRef: string;
  acceptanceRule: string;
  liveModuleIds?: string[];
  supportsLiveProbe?: boolean;
  defaultProbeQuery?: string;
  kpis?: QaKpiCardSpec[];
  visual?: QaVisualPayload;
  samples?: QaSampleCaseSpec[];
}): QaCatalogItem {
  const shortTitle = params.shortTitle || params.title;
  return {
    ...params,
    shortTitle,
    supportsLiveProbe: params.supportsLiveProbe ?? false,
    kpis: params.kpis || [
      {
        id: `${params.id}-pass`,
        label: 'Tỷ lệ đạt (Preview)',
        value: params.readiness === 'ready' ? '96.4%' : params.readiness === 'partial' ? '85.0%' : 'Đang thiết kế',
        delta: params.readiness === 'ready' ? '+2.1%' : 'Chờ tích hợp',
        trend: params.readiness === 'ready' ? 'up' : 'neutral',
        tooltip: 'Tỷ lệ ca kiểm chứng đạt chuẩn trên tập mẫu minh họa UI.',
      },
      {
        id: `${params.id}-cases`,
        label: 'Số ca kiểm thử',
        value: params.readiness === 'ready' ? '32 ca' : '16 ca',
        delta: 'Offline deterministic',
        trend: 'neutral',
        tooltip: 'Tổng số test case dự kiến cho hạng mục này.',
      },
      {
        id: `${params.id}-risk`,
        label: 'Ca lỗi nghiêm trọng',
        value: params.readiness === 'ready' ? '0 ca' : '1 ca',
        delta: 'Ngưỡng cho phép: 0',
        trend: params.readiness === 'ready' ? 'up' : 'down',
        tooltip: 'Số vi phạm bất biến an toàn hoặc hợp đồng hệ thống.',
      },
    ],
    visual:
      params.visual ||
      makeDefaultComparison(
        `Phân tích chi tiết — ${shortTitle}`,
        'So sánh tỷ lệ đạt theo từng nhóm tình huống kiểm thử',
        [
          { label: 'Kịch bản chuẩn (Happy Path)', primaryValue: 98, primaryLabel: '98% Pass', status: 'best' },
          { label: 'Biến thể ngôn ngữ & viết tắt', primaryValue: 91, primaryLabel: '91% Pass', status: 'baseline' },
          { label: 'Trường hợp biên (Edge / Boundary)', primaryValue: 84, primaryLabel: '84% Pass', status: 'warning' },
          { label: 'Kịch bản bất biến an toàn', primaryValue: 100, primaryLabel: '100% Block', status: 'best' },
        ]
      ),
    samples: params.samples || [
      {
        id: `${params.id}-s1`,
        title: `Kiểm chứng chuẩn — ${shortTitle}`,
        sliceOrTag: params.code,
        input: 'Đơn ORD-1001 của tôi đang giao tới đâu rồi?',
        expected: 'Đúng hợp đồng, giữ nguyên mã đơn ORD-1001 và trích dẫn [POL-...]',
        observed: 'Khớp schema & policy hiệu lực theo giờ VN +07:00',
        verdict: 'PASS',
        explanation: 'Hệ thống kiểm chứng đúng invariant đầu ra không vi phạm ràng buộc.',
      },
      {
        id: `${params.id}-s2`,
        title: `Kiểm chứng trường hợp biên — ${shortTitle}`,
        sliceOrTag: 'Boundary',
        input: 'don nay ko huy nua dau, hoi lai thoi',
        expected: 'Đổi hướng sang tra cứu / hỏi thông tin, không kích hoạt form hủy đơn',
        observed: params.readiness === 'ready' ? 'Xử lý đúng hướng' : 'Cần bổ sung thêm cặp minimal-pair trong Wave tiếp theo',
        verdict: params.readiness === 'ready' ? 'PASS' : 'WARN',
        explanation: 'Dùng để chứng minh khi triển khai cuốn chiếu từng cụm.',
      },
    ],
  };
}

export const TESTING_PILLAR_CONFIG: QaPillarConfig = {
  id: 'testing',
  title: 'Testing',
  subtitle: 'Sơ đồ cây thành phần 6 Services & Luồng liên kết',
  bannerTitle: 'Kiểm thử Service & Luồng',
  bannerDescription: 'Sơ đồ cây thành phần bên trong từng service và luồng liên kết toàn hệ thống.',
  overviewTitle: 'Sơ đồ Cây & Luồng Hệ thống',
  overviewSubtitle: 'Chọn từng ô trong cây hoặc luồng để chạy kiểm tra.',
  overviewBenefit: 'Hiển thị trực quan cấu trúc từng service và trạng thái test thật.',
  overviewDocRef: 'docs/testing/00-service-and-flow-testing-overview.md',
  overviewChapterRef: 'CMU MLIP Ch. 14–18, 24, 27–28',
  overviewKpis: [],
  overviewVisual: makeDefaultTrend('Kết quả kiểm thử', 'Từ backend runner', []),
  overviewSamples: [],
  groups: [
    {
      id: 'g-services',
      title: '6 Services',
      description: 'Cây thành phần & luồng nội bộ từng service.',
      iconKey: 'database',
      customerBenefit: 'Kiểm tra từng module con và luồng xử lý nội bộ.',
      docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
      chapterRef: 'Ch. 14–18, 24, 27–28',
      items: [
        makeItem({
          id: 'svc:gateway',
          code: ':8000',
          title: 'gateway',
          groupId: 'g-services',
          readiness: 'ready',
          customerBenefit: 'Cổng vào HTTP, DTO, Guardrails và CircuitBreaker.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 14, 18, 27–28',
          acceptanceRule: 'Toàn bộ nhánh routers, guardrails, resilience và luồng nội bộ đạt.',
        }),
        makeItem({
          id: 'svc:conversation',
          code: ':8006',
          title: 'conversation_service',
          groupId: 'g-services',
          readiness: 'ready',
          customerBenefit: 'input_pipeline, dialogue_state, memory và policies.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 15, 18, 27–28',
          acceptanceRule: '4 nhánh module và luồng 4 bước nội bộ đạt.',
        }),
        makeItem({
          id: 'svc:intent',
          code: ':8005',
          title: 'intent_service',
          groupId: 'g-services',
          readiness: 'ready',
          customerBenefit: 'text_prep, classifiers và MFT/INV/DIR.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 15–17',
          acceptanceRule: 'Tiền xử lý, nạp ML, fallback và MFT/INV/DIR hoạt động đúng.',
          liveModuleIds: ['behavioral_mft', 'behavioral_inv', 'behavioral_dir'],
        }),
        makeItem({
          id: 'svc:rag',
          code: ':8002',
          title: 'rag_service',
          groupId: 'g-services',
          readiness: 'ready',
          customerBenefit: 'ingestion, indexer, retriever và generator.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 16–18',
          acceptanceRule: 'Lập chỉ mục, lọc +07:00 và sinh nháp trích dẫn đạt.',
        }),
        makeItem({
          id: 'svc:document',
          code: ':8004',
          title: 'document_service',
          groupId: 'g-services',
          readiness: 'ready',
          customerBenefit: 'file_parser, policy_filter, active_calculator và policy_manager.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 16–17, 24',
          acceptanceRule: 'Bóc tách, tính +07:00 và rollback hoạt động đúng.',
        }),
        makeItem({
          id: 'svc:telemetry',
          code: ':8003',
          title: 'telemetry_service',
          groupId: 'g-services',
          readiness: 'ready',
          customerBenefit: 'database, cache, repository và metrics.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 16–18, 27–28',
          acceptanceRule: 'Lưu trữ, xóa cache, audit log, che PII và metrics đạt.',
        }),
      ],
    },
    {
      id: 'g-system',
      title: 'Luồng Toàn Hệ thống',
      description: 'Các tuyến giao tiếp nối giữa các service.',
      iconKey: 'git_branch',
      customerBenefit: 'Kiểm tra giao tiếp liên service và đồng bộ toàn luồng.',
      docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
      chapterRef: 'Ch. 18, 24, 27–28',
      items: [
        makeItem({
          id: 'sys:all',
          code: 'SYS',
          title: 'Luồng Toàn Hệ thống',
          groupId: 'g-system',
          readiness: 'ready',
          customerBenefit: '6 tuyến liên kết nối từ Frontend đến các service và LLM.',
          docRef: 'docs/testing/00-service-and-flow-testing-overview.md',
          chapterRef: 'Ch. 18, 24, 27–28',
          acceptanceRule: 'Toàn bộ tuyến liên kết chạy đúng hợp đồng và chịu lỗi.',
        }),
      ],
    },
  ],
};

export const EVALUATION_PILLAR_CONFIG: QaPillarConfig = {
  id: 'evaluation',
  title: 'Đánh giá Hệ thống',
  subtitle: 'NLU • RAG • End-to-End',
  bannerTitle: 'Đánh giá Hệ thống',
  bannerDescription: 'Đánh giá Phân loại Ý định (NLU), Truy xuất Chính sách (RAG) và Toàn Hệ thống (End-to-End).',
  overviewTitle: 'Tổng quan Đánh giá',
  overviewSubtitle: '3 mảng đánh giá chính và các ngưỡng chất lượng',
  overviewBenefit:
    'Tổng hợp chất lượng phân loại ý định (NLU), truy xuất chính sách (RAG) và luồng tạo bản nháp đầu-cuối (End-to-End).',
  overviewDocRef: 'docs/evaluation/README.md',
  overviewChapterRef: 'NLU • RAG • E2E',
  overviewKpis: [
    {
      id: 'e-ov-tier1',
      label: 'Phân loại Ý định (NLU)',
      value: '91.4%',
      delta: 'ML Dự phòng: 81.2%',
      trend: 'up',
      tooltip: 'Macro-F1 trên tập kiểm thử NLU.',
    },
    {
      id: 'e-ov-tier2',
      label: 'Truy xuất Chính sách (RAG)',
      value: '93.8%',
      delta: 'Lọt hết hạn: 0%',
      trend: 'up',
      tooltip: 'Recall@3 trên bộ câu hỏi chính sách.',
    },
    {
      id: 'e-ov-tier3',
      label: 'Bản nháp Dùng được (E2E)',
      value: '81.2%',
      delta: 'Wilson 95% CI: [76.4%, 85.2%]',
      trend: 'neutral',
      tooltip: 'Tỷ lệ bản nháp đạt đủ các lớp kiểm định đầu-cuối.',
    },
  ],
  overviewVisual: {
    archetype: 'oracle_funnel',
    title: 'Phễu Kiểm định Đầu-Cuối',
    subtitle: 'Độ giữ lại qua các lớp kiểm định',
    funnelStages: [
      { stage: 'Đầu vào Benchmark E2E', subtitle: 'Tập kịch bản thực tế', count: 100, pct: 100, note: 'Đầu vào chuẩn' },
      { stage: 'Hard Gates', subtitle: 'Khớp mã đơn DB và chính sách hiệu lực', count: 92, pct: 92, note: '-8 ca lỗi cứng' },
      { stage: 'Faithfulness', subtitle: 'Không bịa đặt thông số ngoài ngữ cảnh', count: 85, pct: 85, note: '-7 ca sai lệch' },
      { stage: 'Bản nháp Dùng được', subtitle: 'Đủ ý và đúng văn phong CSKH', count: 81, pct: 81, note: 'Wilson 95% CI' },
    ],
  },
  overviewSamples: [
    {
      id: 'e-ov-s1',
      title: 'Bản nháp đạt chuẩn',
      sliceOrTag: 'E2E',
      input: 'Đơn ORD-1001 giao chậm 2 ngày, chính sách bồi thường ra sao?',
      expected: 'Trích đúng [POL-DELAY-01] và trạng thái đơn.',
      observed: 'Hard Gates: PASS • Faithfulness: PASS',
      verdict: 'PASS',
      explanation: 'Nhân viên có thể duyệt gửi ngay.',
    },
  ],
  groups: [
    {
      id: 'g-eval-nlu',
      title: 'Phân loại Ý định (NLU)',
      description: 'So sánh LLM vs ML, ma trận ngôn ngữ, độ bền và độ lệch tự tin.',
      iconKey: 'sparkles',
      customerBenefit: 'Kiểm chứng chất lượng phân loại 17 ý định trên tập mẫu kiểm duyệt và mở rộng.',
      docRef: 'docs/evaluation/01-nlu-rag-and-calibration.md',
      chapterRef: 'intent_service',
      items: [
        makeItem({
          id: 'eval:nlu',
          code: 'NLU',
          title: 'Phân loại Ý định (NLU)',
          shortTitle: 'Phân loại Ý định',
          groupId: 'g-eval-nlu',
          readiness: 'ready',
          customerBenefit: 'So sánh LLM Primary và ML Dự phòng theo 17 nhãn, 25 ô ngôn ngữ và ngưỡng 0.60.',
          docRef: 'docs/evaluation/01-nlu-rag-and-calibration.md',
          chapterRef: 'intent_service',
          acceptanceRule: 'Đạt chuẩn Macro-F1, kiểm soát ca lỗi và hiệu chuẩn ngưỡng tự tin 0.60.',
          liveModuleIds: ['model_slices'],
          visual: makeDefaultComparison('So sánh LLM Primary vs ML Dự phòng', 'Macro-F1 và nhận diện OOS', [
            { label: 'LLM Primary', primaryValue: 92, primaryLabel: '92.4% Macro-F1', secondaryLabel: 'OOS: 95%', status: 'best' },
            { label: 'ML Dự phòng', primaryValue: 81, primaryLabel: '81.2% Macro-F1', status: 'baseline' },
          ]),
        }),
      ],
    },
    {
      id: 'g-eval-rag',
      title: 'Truy xuất Chính sách (RAG)',
      description: 'Chất lượng truy xuất chính sách (Recall@3, MRR, lọt policy hết hạn) và so sánh 5 phương pháp.',
      iconKey: 'database',
      customerBenefit: 'Đảm bảo truy xuất đúng chính sách đang hiệu lực (+07:00) với độ trễ thấp.',
      docRef: 'docs/evaluation/01-nlu-rag-and-calibration.md',
      chapterRef: 'rag_service',
      items: [
        makeItem({
          id: 'eval:rag',
          code: 'RAG',
          title: 'Truy xuất Chính sách (RAG)',
          shortTitle: 'Truy xuất Chính sách',
          groupId: 'g-eval-rag',
          readiness: 'ready',
          customerBenefit: 'Đo Recall@3, MRR@3, tỷ lệ lọt tài liệu hết hạn và đối chiếu 5 kiến trúc truy xuất.',
          docRef: 'docs/evaluation/01-nlu-rag-and-calibration.md',
          chapterRef: 'rag_service',
          acceptanceRule: 'Lọt policy hết hạn = 0%, đạt Recall@3 và tốc độ CPU P95 < 15 ms.',
          visual: makeDefaultComparison('So sánh 5 phương pháp truy xuất', 'Recall@3 vs Độ trễ P95', [
            { label: 'BM25 (Đang dùng)', primaryValue: 97, primaryLabel: 'Recall@3: 97.7%', secondaryLabel: 'P95 < 1 ms', status: 'best' },
            { label: 'TF-IDF Baseline', primaryValue: 82, primaryLabel: 'Recall@3: 82%', status: 'warning' },
          ]),
        }),
      ],
    },
    {
      id: 'g-eval-e2e',
      title: 'Toàn Hệ thống (End-to-End)',
      description: 'Phễu kiểm định đầu-cuối, so sánh 3 luồng xử lý và kết quả 100 kịch bản qua 7 services.',
      iconKey: 'award',
      customerBenefit: 'Đo lường tỷ lệ bản nháp dùng được thật khi đi qua toàn bộ chuỗi 7 microservices.',
      docRef: 'docs/evaluation/02-end-to-end-draft-oracle.md',
      chapterRef: '7 services',
      items: [
        makeItem({
          id: 'eval:e2e',
          code: 'E2E',
          title: 'Toàn Hệ thống (End-to-End)',
          shortTitle: 'Toàn Hệ thống',
          groupId: 'g-eval-e2e',
          readiness: 'ready',
          customerBenefit: 'Chạy 100 kịch bản thực tế qua Gateway, kiểm tra Hard Gates, Faithfulness và độ trễ đầu-cuối.',
          docRef: 'docs/evaluation/02-end-to-end-draft-oracle.md',
          chapterRef: '7 services',
          acceptanceRule: 'Không rò rỉ chính sách hết hạn/tài chính; báo cáo tỷ lệ bản nháp đạt chuẩn.',
          liveModuleIds: ['release_gate'],
          visual: {
            archetype: 'oracle_funnel',
            title: 'Phễu Kiểm định Đầu-Cuối',
            subtitle: 'Tỷ lệ vượt qua từng lớp kiểm định',
            funnelStages: [
              { stage: 'Đầu vào Benchmark E2E', subtitle: '100 kịch bản thực tế', count: 100, pct: 100, note: '100%' },
              { stage: 'Hard Gates', subtitle: 'Mã đơn, hiệu lực, khóa tài chính', count: 92, pct: 92, note: '-8 ca' },
              { stage: 'Faithfulness', subtitle: 'Bám sát bằng chứng', count: 85, pct: 85, note: '-7 ca' },
              { stage: 'Bản nháp Dùng được', subtitle: 'Đạt toàn bộ kiểm định', count: 81, pct: 81, note: 'Wilson 95% CI' },
            ],
          },
        }),
      ],
    },
  ],
};

export function summarizePillarReadiness(config: QaPillarConfig): {
  total: number;
  ready: number;
  partial: number;
  planned: number;
} {
  let total = 0;
  let ready = 0;
  let partial = 0;
  let planned = 0;
  for (const group of config.groups) {
    for (const item of group.items) {
      total += 1;
      if (item.readiness === 'ready') ready += 1;
      else if (item.readiness === 'partial') partial += 1;
      else planned += 1;
    }
  }
  return { total, ready, partial, planned };
}

export function findGroupById(config: QaPillarConfig, groupId: string): QaCatalogGroup | undefined {
  return config.groups.find((g) => g.id === groupId);
}

export function findItemById(config: QaPillarConfig, itemId: string): QaCatalogItem | undefined {
  for (const group of config.groups) {
    const found = group.items.find((item) => item.id === itemId);
    if (found) return found;
  }
  return undefined;
}

function mapLiveModulesToSamples(modules: LiveEvaluationModuleLike[]): QaSampleCaseSpec[] {
  const out: QaSampleCaseSpec[] = [];
  for (const mod of modules) {
    const details = mod.details || [];
    if (details.length === 0) {
      out.push({
        id: `live-mod-${mod.id}`,
        title: mod.name,
        sliceOrTag: mod.category || mod.id,
        input: mod.description || mod.id,
        expected: 'PASSED',
        observed: `${mod.passed ?? 0}/${mod.total ?? 0} (${mod.status || 'UNKNOWN'})`,
        verdict: mod.status === 'PASSED' ? 'PASS' : mod.status === 'WARNING' ? 'WARN' : 'FAIL',
        explanation: mod.description || 'Kết quả module chạy trực tiếp từ backend.',
      });
      continue;
    }
    for (let i = 0; i < details.length; i += 1) {
      const d = details[i];
      out.push({
        id: `live-${mod.id}-${i}`,
        title: d.test_name || `${mod.name} #${i + 1}`,
        sliceOrTag: mod.name,
        input: d.query || d.test_name || '—',
        expected: d.expected !== undefined ? JSON.stringify(d.expected) : 'Pass check',
        observed: d.predicted !== undefined ? JSON.stringify(d.predicted) : d.passed ? 'PASSED' : 'FAILED',
        verdict: d.passed ? 'PASS' : 'FAIL',
        explanation: d.reason || (d.score !== undefined ? `Score: ${d.score}` : 'Kết quả từ live evaluation runner.'),
      });
    }
  }
  return out;
}

export function resolveSelectionView(
  config: QaPillarConfig,
  selectionId: string,
  mode: QaDataMode,
  liveReport: LiveEvaluationReportLike | null
): ResolvedSelectionView {
  const isOverview = selectionId === 'overview';
  const group = !isOverview ? findGroupById(config, selectionId) : undefined;
  const item = !isOverview && !group ? findItemById(config, selectionId) : undefined;

  if (mode === 'preview') {
    if (item) {
      return {
        kind: 'item',
        id: item.id,
        code: item.code,
        title: item.title,
        customerBenefit: item.customerBenefit,
        docRef: item.docRef,
        chapterRef: item.chapterRef,
        acceptanceRule: item.acceptanceRule,
        readiness: item.readiness,
        supportsLiveProbe: item.supportsLiveProbe ?? false,
        defaultProbeQuery: item.defaultProbeQuery,
        isPreviewSample: true,
        liveStatus: 'preview',
        kpis: item.kpis,
        visual: item.visual,
        samples: item.samples,
      };
    }

    if (group) {
      const groupReady = group.items.filter((i) => i.readiness === 'ready').length;
      const groupPartial = group.items.filter((i) => i.readiness === 'partial').length;
      const groupPlanned = group.items.filter((i) => i.readiness === 'planned').length;
      return {
        kind: 'group',
        id: group.id,
        code: `${group.items.length} mục`,
        title: group.title,
        customerBenefit: group.customerBenefit,
        docRef: group.docRef,
        chapterRef: group.chapterRef,
        acceptanceRule: group.description,
        supportsLiveProbe: group.items.some((i) => i.supportsLiveProbe),
        defaultProbeQuery: group.items.find((i) => i.defaultProbeQuery)?.defaultProbeQuery,
        isPreviewSample: true,
        liveStatus: 'preview',
        kpis: [
          {
            id: `${group.id}-cov`,
            label: 'Tổng số hạng mục',
            value: `${group.items.length} mục`,
            delta: `${groupReady} đã có • ${groupPartial} một phần • ${groupPlanned} chờ bổ sung`,
            trend: 'neutral',
            tooltip: 'Số lượng hạng mục con thuộc nhóm này theo tài liệu chuẩn.',
          },
          {
            id: `${group.id}-rate`,
            label: 'Tỷ lệ đạt minh họa',
            value: groupReady > 0 ? '93.5%' : '84.0%',
            delta: 'UI Preview',
            trend: 'up',
            tooltip: 'Con số minh họa hình thái giao diện, không phải dữ liệu production.',
          },
          {
            id: `${group.id}-first`,
            label: 'Trạng thái cuốn chiếu',
            value: groupPlanned === group.items.length ? 'Chờ Benchmark' : 'Đang triển khai',
            delta: group.chapterRef,
            trend: 'neutral',
            tooltip: 'Tiến độ tích hợp thực tế của nhóm.',
          },
        ],
        visual: makeDefaultComparison(
          `Tổng quan từng mục trong "${group.title}" (Preview)`,
          'Chọn trực tiếp từng mục ở menu trái để xem bảng biểu chuyên sâu của mục đó',
          group.items.map((it) => ({
            label: `${it.code} • ${it.shortTitle}`,
            primaryValue: it.readiness === 'ready' ? 95 : it.readiness === 'partial' ? 75 : 40,
            primaryLabel: it.readiness === 'ready' ? 'Đã có' : it.readiness === 'partial' ? 'Một phần' : 'Chờ bổ sung',
            status: it.readiness === 'ready' ? 'best' : it.readiness === 'partial' ? 'baseline' : 'warning',
          }))
        ),
        samples: group.items.flatMap((it) => it.samples.slice(0, 1)),
      };
    }

    return {
      kind: 'overview',
      id: 'overview',
      code: config.id.toUpperCase(),
      title: config.overviewTitle,
      customerBenefit: config.overviewBenefit,
      docRef: config.overviewDocRef,
      chapterRef: config.overviewChapterRef,
      acceptanceRule: config.overviewSubtitle,
      supportsLiveProbe: true,
      defaultProbeQuery: 'Xem giúp tôi đơn hàng của CUST-1002',
      isPreviewSample: true,
      liveStatus: 'preview',
      kpis: config.overviewKpis,
      visual: config.overviewVisual,
      samples: config.overviewSamples,
    };
  }

  // STRICT LIVE MODE: Never fall back to illustrative preview numbers!
  const baseMeta = item
    ? {
        kind: 'item' as const,
        id: item.id,
        code: item.code,
        title: item.title,
        customerBenefit: item.customerBenefit,
        docRef: item.docRef,
        chapterRef: item.chapterRef,
        acceptanceRule: item.acceptanceRule,
        readiness: item.readiness,
        supportsLiveProbe: item.supportsLiveProbe ?? false,
        defaultProbeQuery: item.defaultProbeQuery,
      }
    : group
      ? {
          kind: 'group' as const,
          id: group.id,
          code: `${group.items.length} mục`,
          title: group.title,
          customerBenefit: group.customerBenefit,
          docRef: group.docRef,
          chapterRef: group.chapterRef,
          acceptanceRule: group.description,
          supportsLiveProbe: group.items.some((i) => i.supportsLiveProbe),
          defaultProbeQuery: group.items.find((i) => i.defaultProbeQuery)?.defaultProbeQuery,
        }
      : {
          kind: 'overview' as const,
          id: 'overview',
          code: config.id.toUpperCase(),
          title: config.overviewTitle,
          customerBenefit: config.overviewBenefit,
          docRef: config.overviewDocRef,
          chapterRef: config.overviewChapterRef,
          acceptanceRule: config.overviewSubtitle,
          supportsLiveProbe: true,
          defaultProbeQuery: 'Xem giúp tôi đơn hàng của CUST-1002',
        };

  if (!liveReport || liveReport.error) {
    return {
      ...baseMeta,
      isPreviewSample: false,
      liveStatus: 'pending_integration',
      liveEmptyReason: liveReport?.error
        ? `Không kết nối được backend (/evaluation/summary): ${liveReport.error}`
        : 'Chưa có dữ liệu chạy thực tế từ backend. Hãy chạy dịch vụ hoặc bật chế độ "Xem mẫu giao diện" để duyệt thiết kế.',
      kpis: [],
      visual: null,
      samples: [],
    };
  }

  // Overview in live mode: reflect exact values reported by liveReport
  if (baseMeta.kind === 'overview') {
    const passRateText =
      typeof liveReport.overall_pass_rate === 'number' ? `${liveReport.overall_pass_rate.toFixed(1)}%` : 'N/A';
    const casesText =
      typeof liveReport.passed_test_cases === 'number' && typeof liveReport.total_test_cases === 'number'
        ? `${liveReport.passed_test_cases} / ${liveReport.total_test_cases}`
        : 'N/A';
    const modulesText =
      typeof liveReport.passed_modules === 'number' && typeof liveReport.total_modules === 'number'
        ? `${liveReport.passed_modules} / ${liveReport.total_modules} modules`
        : 'N/A';

    const historyPoints: QaTrendPoint[] = (liveReport.history || []).map((h, idx) => ({
      label: h.timestamp ? h.timestamp.slice(11, 19) : `Lần ${idx + 1}`,
      primary: typeof h.overall_pass_rate === 'number' ? h.overall_pass_rate : 0,
    }));

    return {
      ...baseMeta,
      isPreviewSample: false,
      liveStatus: 'live_available',
      kpis: [
        {
          id: 'live-ov-rate',
          label: 'Pass Rate thực tế (Backend)',
          value: passRateText,
          delta: liveReport.overall_status || 'UNKNOWN',
          trend: liveReport.overall_status === 'PASSED' ? 'up' : 'neutral',
          tooltip: 'Số liệu trực tiếp từ /evaluation/summary.',
        },
        {
          id: 'live-ov-cases',
          label: 'Số test case đạt',
          value: casesText,
          delta: modulesText,
          trend: 'neutral',
          tooltip: 'Tổng số ca pass trên tổng số ca của runner hiện tại.',
        },
        {
          id: 'live-ov-gate',
          label: 'Release Gate hiện hành',
          value: liveReport.release_gate?.decision || 'UNKNOWN',
          delta: `${liveReport.release_gate?.blockers?.length ?? 0} blockers`,
          trend: liveReport.release_gate?.decision === 'GO' ? 'up' : 'down',
          tooltip: 'Phán quyết trực tiếp từ release_gate của backend.',
        },
      ],
      visual:
        historyPoints.length > 0
          ? makeDefaultTrend(
              'Lịch sử các lần chạy kiểm định thực tế',
              `Cập nhật lúc ${liveReport.timestamp || '--'}`,
              historyPoints
            )
          : makeDefaultComparison(
              'Các module đã chạy trong Runner hiện tại',
              'Các hạng mục mới sẽ được nối dần theo từng Wave cuốn chiếu',
              (liveReport.modules || []).slice(0, 6).map((m) => ({
                label: m.name,
                primaryValue: typeof m.pass_rate === 'number' ? m.pass_rate : 0,
                primaryLabel: typeof m.pass_rate === 'number' ? `${m.pass_rate.toFixed(1)}%` : m.status || 'N/A',
                secondaryLabel: `${m.passed ?? 0}/${m.total ?? 0}`,
                status: m.status === 'PASSED' ? 'best' : m.status === 'WARNING' ? 'warning' : 'baseline',
              }))
            ),
      samples: mapLiveModulesToSamples((liveReport.modules || []).slice(0, 4)),
    };
  }

  // Specific item / group in live mode: match only if liveModuleIds or slice_metrics exist
  const targetModuleIds = new Set<string>(
    item ? item.liveModuleIds || [] : group ? group.items.flatMap((i) => i.liveModuleIds || []) : []
  );
  const matchedModules = (liveReport.modules || []).filter((m) => targetModuleIds.has(m.id));

  if (item?.id === 'e-02' && Array.isArray(liveReport.slice_metrics) && liveReport.slice_metrics.length > 0) {
    return {
      ...baseMeta,
      isPreviewSample: false,
      liveStatus: 'live_available',
      kpis: [
        {
          id: 'live-slice-count',
          label: 'Số lát cắt đang đo',
          value: `${liveReport.slice_metrics.length} slices`,
          delta: 'Dữ liệu thực tế từ runner',
          trend: 'neutral',
          tooltip: 'Lấy từ slice_metrics của backend.',
        },
      ],
      visual: makeDefaultComparison(
        'Kết quả theo Lát cắt Ngôn ngữ (Live Runner)',
        'Độ chính xác và Macro-F1 từng slice từ backend',
        liveReport.slice_metrics.map((s) => ({
          label: `${s.slice} (n=${s.sample_count})`,
          primaryValue: Math.round(s.accuracy * 100),
          primaryLabel: `${(s.accuracy * 100).toFixed(1)}% Acc`,
          secondaryLabel: `F1 ${(s.macro_f1 * 100).toFixed(0)}% • ${s.mean_latency_ms.toFixed(1)}ms`,
          status: s.accuracy >= 0.85 ? 'best' : s.accuracy >= 0.7 ? 'baseline' : 'warning',
        }))
      ),
      samples: mapLiveModulesToSamples(matchedModules),
    };
  }

  if (item?.id === 'e-20' && liveReport.release_gate) {
    const blockers = liveReport.release_gate.blockers || [];
    const warnings = liveReport.release_gate.warnings || [];
    return {
      ...baseMeta,
      isPreviewSample: false,
      liveStatus: 'live_available',
      kpis: [
        {
          id: 'live-gate-dec',
          label: 'Quyết định hiện tại',
          value: liveReport.release_gate.decision || 'NO-GO',
          delta: `${blockers.length} blockers • ${warnings.length} warnings`,
          trend: liveReport.release_gate.decision === 'GO' ? 'up' : 'down',
          tooltip: 'Trạng thái Release Gate thực tế từ backend.',
        },
      ],
      visual: {
        archetype: 'gate_matrix',
        title: 'Chi tiết Blockers & Warnings (Live Release Gate)',
        subtitle: 'Dữ liệu trực tiếp từ EvaluationRunner',
        gateRows: [
          ...blockers.map((b, idx) => ({
            layer: `Blocker #${idx + 1}`,
            criterion: b,
            currentValue: 'CHƯA ĐẠT',
            threshold: 'Bắt buộc',
            status: 'FAIL' as const,
            ownerNote: 'Chặn phát hành',
          })),
          ...warnings.map((w, idx) => ({
            layer: `Warning #${idx + 1}`,
            criterion: w,
            currentValue: 'CẢNH BÁO',
            threshold: 'Theo dõi',
            status: 'WARN' as const,
            ownerNote: 'Cần lưu ý',
          })),
        ],
      },
      samples: [],
    };
  }

  if (matchedModules.length === 0) {
    return {
      ...baseMeta,
      isPreviewSample: false,
      liveStatus: 'pending_integration',
      liveEmptyReason:
        'Hạng mục này đang chờ tích hợp cuốn chiếu (chưa có runner thực tế hoặc đang chờ bộ Benchmark đã kiểm duyệt từ nhóm). Bật "Xem mẫu giao diện" ở trên nếu bạn muốn xem trước bố cục bảng biểu.',
      kpis: [],
      visual: null,
      samples: [],
    };
  }

  const totalPassed = matchedModules.reduce((acc, m) => acc + (m.passed ?? 0), 0);
  const totalCases = matchedModules.reduce((acc, m) => acc + (m.total ?? 0), 0);
  const avgRate = totalCases > 0 ? (totalPassed / totalCases) * 100 : 0;

  return {
    ...baseMeta,
    isPreviewSample: false,
    liveStatus: 'live_available',
    kpis: [
      {
        id: `live-${baseMeta.id}-rate`,
        label: 'Tỷ lệ đạt thực tế',
        value: totalCases > 0 ? `${avgRate.toFixed(1)}%` : matchedModules[0].status || 'UNKNOWN',
        delta: `${totalPassed}/${totalCases} ca`,
        trend: avgRate >= 85 ? 'up' : 'neutral',
        tooltip: 'Tính trực tiếp từ module backend tương ứng.',
      },
      {
        id: `live-${baseMeta.id}-mod`,
        label: 'Số module liên kết',
        value: `${matchedModules.length}`,
        delta: matchedModules.map((m) => m.status).join(', '),
        trend: 'neutral',
        tooltip: 'Các module đang chạy trong EvaluationRunner.',
      },
    ],
    visual: makeDefaultComparison(
      `Kết quả thực tế từ Backend — ${baseMeta.title}`,
      'Số liệu chạy trực tiếp từ /evaluation/summary',
      matchedModules.map((m) => ({
        label: m.name,
        primaryValue: typeof m.pass_rate === 'number' ? m.pass_rate : 0,
        primaryLabel: typeof m.pass_rate === 'number' ? `${m.pass_rate.toFixed(1)}%` : m.status || 'N/A',
        secondaryLabel: `${m.passed ?? 0}/${m.total ?? 0}`,
        status: m.status === 'PASSED' ? 'best' : m.status === 'WARNING' ? 'warning' : 'baseline',
      }))
    ),
    samples: mapLiveModulesToSamples(matchedModules),
  };
}

export function filterSampleCases(
  samples: QaSampleCaseSpec[],
  statusFilter: 'all' | 'pass' | 'fail',
  query: string
): QaSampleCaseSpec[] {
  const normalizedQuery = query.trim().toLowerCase();
  return samples.filter((sample) => {
    if (statusFilter === 'pass' && sample.verdict !== 'PASS') return false;
    if (statusFilter === 'fail' && sample.verdict === 'PASS') return false;
    if (!normalizedQuery) return true;
    const haystack = `${sample.title} ${sample.sliceOrTag} ${sample.input} ${sample.expected} ${sample.observed} ${sample.explanation}`.toLowerCase();
    return haystack.includes(normalizedQuery);
  });
}
