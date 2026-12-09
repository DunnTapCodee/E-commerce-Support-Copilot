export interface TreeLeafSpec {
  id: string;
  name: string;
  shortLabel: string;
  summary: string;
  filePath: string;
}

export interface TreeBranchSpec {
  id: string;
  name: string;
  shortLabel: string;
  summary: string;
  children: TreeLeafSpec[];
}

export interface ServiceFlowStepSpec {
  id: string;
  name: string;
  shortLabel: string;
}

export interface ServiceTreeSpec {
  id: string;
  name: string;
  port: string;
  shortLabel: string;
  summary: string;
  branches: TreeBranchSpec[];
  flowId: string;
  flowTitle: string;
  flowSteps: ServiceFlowStepSpec[];
}

export interface SystemLinkSpec {
  id: string;
  fromLabel: string;
  toLabel: string;
  shortLabel: string;
  summary: string;
}

export const SERVICE_TREES: ServiceTreeSpec[] = [
  {
    id: 'svc:gateway',
    name: 'gateway',
    port: ':8000',
    shortLabel: 'Cổng vào HTTP & Điều hướng',
    summary: 'Tiếp nhận request từ giao diện, kiểm tra quyền/an toàn và chuyển tiếp xuống các service.',
    branches: [
      {
        id: 'gw.routers',
        name: 'routers & schemas',
        shortLabel: 'Khuôn dữ liệu & Phân quyền',
        summary: 'Kiểm tra khuôn JSON đầu vào/ra và quyền truy cập theo nhân viên, khách hàng.',
        children: [
          {
            id: 'gw.routers.dto_contracts',
            name: 'dto_contracts',
            shortLabel: 'Khuôn dữ liệu DTO',
            summary: 'Kiểm tra schema JSON giữa Gateway và giao diện React.',
            filePath: 'contracts/schemas.py',
          },
          {
            id: 'gw.routers.rbac_hitl',
            name: 'rbac_router & /action',
            shortLabel: 'Phân quyền & Duyệt nháp',
            summary: 'Lọc khách hàng theo nhân viên phụ trách và kiểm tra dữ liệu khi duyệt phản hồi.',
            filePath: 'services/gateway/src/routers/rbac_router.py',
          },
        ],
      },
      {
        id: 'gw.guardrails',
        name: 'guardrails',
        shortLabel: 'Kiểm duyệt đầu vào/ra',
        summary: 'Áp dụng các quy tắc kiểm tra độ tin cậy, hoàn tiền và an toàn câu trả lời.',
        children: [
          {
            id: 'gw.guardrails.intent_confidence',
            name: 'intent_guard',
            shortLabel: 'Ngưỡng tin cậy 0.60',
            summary: 'Chuyển nhân viên nếu độ tin cậy dự đoán dưới 0.60 hoặc ngoài phạm vi.',
            filePath: 'services/gateway/src/guardrails.py',
          },
          {
            id: 'gw.guardrails.financial_policy',
            name: 'financial & policy_guard',
            shortLabel: 'Hoàn tiền & Hạn chính sách',
            summary: 'Điều hướng yêu cầu hoàn tiền sang biểu mẫu riêng và bỏ qua chính sách hết hạn.',
            filePath: 'services/gateway/src/guardrails.py',
          },
          {
            id: 'gw.guardrails.safety_envelope',
            name: 'safety_envelope',
            shortLabel: 'Hậu kiểm câu trả lời',
            summary: 'Kiểm tra nội dung bản nháp trước khi gửi ra ngoài.',
            filePath: 'contracts/safety.py',
          },
        ],
      },
      {
        id: 'gw.resilience',
        name: 'clients & circuit_breaker',
        shortLabel: 'Kết nối & Ngắt mạch',
        summary: 'Quản lý kết nối HTTP sang các service con và tự ngắt mạch khi gặp lỗi.',
        children: [
          {
            id: 'gw.resilience.circuit_breaker',
            name: 'circuit_breaker',
            shortLabel: 'Ngắt mạch tự phục hồi',
            summary: 'Chuyển trạng thái CLOSED → OPEN → HALF_OPEN khi service phía dưới lỗi.',
            filePath: 'services/gateway/src/circuit_breaker.py',
          },
          {
            id: 'gw.resilience.clients_static',
            name: 'clients & static_check',
            shortLabel: 'HTTP client & Cú pháp',
            summary: 'Gọi API nội bộ đúng chuẩn và kiểm tra an toàn mã nguồn Gateway.',
            filePath: 'services/gateway/src/clients.py',
          },
        ],
      },
    ],
    flowId: 'gw.flow',
    flowTitle: 'Luồng xử lý trong Gateway',
    flowSteps: [
      { id: 'gw-s1', name: '1. Nhận Request', shortLabel: 'Kiểm tra đầu vào' },
      { id: 'gw-s2', name: '2. CircuitBreaker', shortLabel: 'Kiểm tra kết nối' },
      { id: 'gw-s3', name: '3. Guardrails', shortLabel: 'Áp dụng quy tắc' },
      { id: 'gw-s4', name: '4. GatewayResponse', shortLabel: 'Trả kết quả JSON' },
    ],
  },
  {
    id: 'svc:conversation',
    name: 'conversation_service',
    port: ':8006',
    shortLabel: 'Điều phối hội thoại đa lượt',
    summary: 'Quản lý trí nhớ hội thoại, bối cảnh đơn hàng và soạn câu trả lời cho từng phiên chat.',
    branches: [
      {
        id: 'conv.input_pipeline',
        name: 'input_pipeline',
        shortLabel: 'Xử lý câu hỏi đầu vào',
        summary: 'Phân loại kiểu câu nói, tách mã đơn/SĐT và đối khớp đơn hàng.',
        children: [
          {
            id: 'conv.input_pipeline.input_classifier',
            name: 'input_classifier',
            shortLabel: 'Phân loại kiểu câu',
            summary: 'Phân biệt câu hỏi mới, bổ sung thông tin, đổi ý hay chào hỏi.',
            filePath: 'services/conversation_service/src/input_pipeline/input_classifier.py',
          },
          {
            id: 'conv.input_pipeline.fact_extractor',
            name: 'fact_extractor',
            shortLabel: 'Tách mã đơn / SĐT',
            summary: 'Trích xuất mã đơn ORD-*, số điện thoại và mã vận đơn từ câu chat.',
            filePath: 'services/conversation_service/src/input_pipeline/fact_extractor.py',
          },
          {
            id: 'conv.input_pipeline.order_matcher',
            name: 'order_matcher',
            shortLabel: 'Tìm khớp đơn hàng',
            summary: 'Đối chiếu câu hỏi với danh sách đơn hàng thuộc về khách hàng.',
            filePath: 'services/conversation_service/src/input_pipeline/order_matcher.py',
          },
        ],
      },
      {
        id: 'conv.dialogue_state',
        name: 'dialogue_state',
        shortLabel: 'Trạng thái & Ngữ cảnh',
        summary: 'Lưu phiên chat SQLite, theo dõi ý định, giải ngữ cảnh đơn và viết lại câu.',
        children: [
          {
            id: 'conv.dialogue_state.sqlite_state_store',
            name: 'sqlite_state_store',
            shortLabel: 'Lưu trữ phiên SQLite',
            summary: 'Lưu lịch sử hội thoại và hàng đợi bản nháp FIFO trong SQLite.',
            filePath: 'services/conversation_service/src/dialogue_state/sqlite_state_store.py',
          },
          {
            id: 'conv.dialogue_state.tracker',
            name: 'tracker',
            shortLabel: 'Theo dõi chuyển ý định',
            summary: 'Quyết định giữ nguyên ý định cũ hay chuyển sang ý định mới ở lượt tiếp theo.',
            filePath: 'services/conversation_service/src/dialogue_state/tracker.py',
          },
          {
            id: 'conv.dialogue_state.order_context_resolver',
            name: 'order_context_resolver',
            shortLabel: 'Giải ngữ cảnh đơn',
            summary: 'Xác định đúng đơn đang hỏi, chặn đơn khách khác và hỏi lại khi có nhiều đơn.',
            filePath: 'services/conversation_service/src/dialogue_state/order_context_resolver.py',
          },
          {
            id: 'conv.dialogue_state.query_rewriter',
            name: 'query_rewriter',
            shortLabel: 'Viết lại câu đa lượt',
            summary: 'Thay thế đại từ như "đơn đó" bằng mã đơn khách đang hỏi ở lượt trước.',
            filePath: 'services/conversation_service/src/dialogue_state/query_rewriter.py',
          },
        ],
      },
      {
        id: 'conv.memory',
        name: 'memory',
        shortLabel: 'Bộ nhớ ngắn & dài hạn',
        summary: 'Giữ các lượt hội thoại gần đây và tạo tóm tắt bối cảnh chạy nền.',
        children: [
          {
            id: 'conv.memory.turn_buffer',
            name: 'turn_buffer',
            shortLabel: 'Đệm lượt chat gần nhất',
            summary: 'Giữ lại N lượt hỏi-đáp mới nhất làm ngữ cảnh cho bước soạn thảo.',
            filePath: 'services/conversation_service/src/memory/turn_buffer.py',
          },
          {
            id: 'conv.memory.context_summary',
            name: 'context_summary',
            shortLabel: 'Tóm tắt bối cảnh phiên',
            summary: 'Gom mã khách, đơn hàng và ý định hiện tại thành dòng tóm tắt ngắn.',
            filePath: 'services/conversation_service/src/memory/context_summary.py',
          },
          {
            id: 'conv.memory.async_worker',
            name: 'async_worker',
            shortLabel: 'Lưu bộ nhớ chạy nền',
            summary: 'Cập nhật lịch sử lượt chat và tóm tắt phiên vào SQLite bất đồng bộ.',
            filePath: 'services/conversation_service/src/memory/async_worker.py',
          },
        ],
      },
      {
        id: 'conv.policies',
        name: 'policies',
        shortLabel: 'Phản hồi & Hậu kiểm',
        summary: 'Tạo câu đệm nhanh, điều phối quy tắc, soạn bản nháp và hậu kiểm đầu ra.',
        children: [
          {
            id: 'conv.policies.acknowledgement',
            name: 'acknowledgement',
            shortLabel: 'Trả lời đệm tức thì',
            summary: 'Sinh câu phản hồi nhanh cho khách hàng trong lúc chờ soạn bản nháp.',
            filePath: 'services/conversation_service/src/policies/acknowledgement.py',
          },
          {
            id: 'conv.policies.response_dispatcher',
            name: 'response_dispatcher',
            shortLabel: 'Điều phối quy tắc',
            summary: 'Quyết định cho AI trả lời hay chuyển nhân viên dựa trên ngưỡng và quy tắc.',
            filePath: 'services/conversation_service/src/policies/response_dispatcher.py',
          },
          {
            id: 'conv.policies.copilot_draft_engine',
            name: 'copilot_draft_engine',
            shortLabel: 'Soạn bản nháp trả lời',
            summary: 'Tổng hợp ngữ cảnh đơn hàng, chính sách và lịch sử chat thành bản nháp gợi ý.',
            filePath: 'services/conversation_service/src/policies/copilot_draft_engine.py',
          },
          {
            id: 'conv.policies.turn_finalizer',
            name: 'turn_finalizer',
            shortLabel: 'Hậu kiểm & Ghi nhãn',
            summary: 'Kiểm tra an toàn bản nháp cuối và gắn nhãn thành phần đã thực thi.',
            filePath: 'services/conversation_service/src/policies/turn_finalizer.py',
          },
        ],
      },
    ],
    flowId: 'conv.flow',
    flowTitle: 'Luồng xử lý trong Conversation Service',
    flowSteps: [
      { id: 'conv-s1', name: '1. input_pipeline', shortLabel: 'Phân loại & tách đơn' },
      { id: 'conv-s2', name: '2. dialogue_state', shortLabel: 'Viết lại câu theo ngữ cảnh' },
      { id: 'conv-s3', name: '3. policies', shortLabel: 'Điều phối & soạn nháp' },
      { id: 'conv-s4', name: '4. memory', shortLabel: 'Lưu lượt & tóm tắt' },
    ],
  },
  {
    id: 'svc:intent',
    name: 'intent_service',
    port: ':8005',
    shortLabel: 'Phân loại ý định (16+1 nhãn)',
    summary: 'Tiền xử lý câu tiếng Việt/Anh và phân loại vào 16 ý định nghiệp vụ hoặc ngoài phạm vi.',
    branches: [
      {
        id: 'int.text_prep',
        name: 'text_prep',
        shortLabel: 'Chuẩn hóa văn bản',
        summary: 'Làm sạch khoảng trắng, Unicode và khôi phục dấu tiếng Việt.',
        children: [
          {
            id: 'int.text_prep.preprocessing',
            name: 'preprocessing',
            shortLabel: 'Chuẩn hóa NFC & chữ thường',
            summary: 'Chuẩn hóa khoảng trắng và ký tự Unicode trước khi phân loại.',
            filePath: 'services/intent_service/src/preprocessing.py',
          },
          {
            id: 'int.text_prep.normalizer',
            name: 'normalizer',
            shortLabel: 'Khôi phục dấu tiếng Việt',
            summary: 'Khôi phục dấu cho câu gõ không dấu và giữ nguyên câu đã có dấu.',
            filePath: 'services/intent_service/src/normalizer.py',
          },
        ],
      },
      {
        id: 'int.classifiers',
        name: 'classifiers',
        shortLabel: 'Bộ phân loại (LLM → ML)',
        summary: 'Chuỗi phân loại ưu tiên LLM, dự phòng về model ML nội bộ và fallback offline.',
        children: [
          {
            id: 'int.classifiers.llm_classifier',
            name: 'llm_classifier',
            shortLabel: 'Phân loại bằng LLM',
            summary: 'Định nghĩa đủ 17 nhãn chuẩn và gọi LLM khi được phép kết nối ngoài.',
            filePath: 'services/intent_service/src/llm_classifier.py',
          },
          {
            id: 'int.classifiers.predictor',
            name: 'predictor',
            shortLabel: 'Model ML & Dự phòng',
            summary: 'Nạp model ML 17 nhãn thật và trả unknown_query khi mất artifact.',
            filePath: 'services/intent_service/src/predictor.py',
          },
          {
            id: 'int.classifiers.offline_fallback',
            name: 'offline_fallback',
            shortLabel: 'Bộ luật offline',
            summary: 'Phân loại dự phòng bằng quy tắc tất định khi chạy offline hoàn toàn.',
            filePath: 'services/intent_service/src/offline_fallback.py',
          },
        ],
      },
      {
        id: 'int.behavioral',
        name: 'behavioral_checks',
        shortLabel: 'MFT / INV / DIR',
        summary: 'Kiểm tra hành vi phân loại trên câu cơ bản, biến thể giữ ý và cặp đổi ý.',
        children: [
          {
            id: 'int.behavioral.dataset_mft',
            name: 'dataset & MFT',
            shortLabel: 'Độ phủ 17 nhãn & Câu cơ bản',
            summary: 'Kiểm tra độ phủ 17 nhóm ý định trên 5 kiểu viết và tập câu MFT.',
            filePath: 'benchmark/nlu_benchmark_template.csv',
          },
          {
            id: 'int.behavioral.inv_dir',
            name: 'INV & DIR',
            shortLabel: 'Giữ ý (INV) & Đổi ý (DIR)',
            summary: 'Kiểm tra tính ổn định khi đổi cách nói và khả năng nhận ra câu đổi ý.',
            filePath: 'services/intent_service/src/predictor.py',
          },
        ],
      },
    ],
    flowId: 'int.flow',
    flowTitle: 'Luồng xử lý trong Intent Service',
    flowSteps: [
      { id: 'int-s1', name: '1. preprocessing', shortLabel: 'Làm sạch chuỗi' },
      { id: 'int-s2', name: '2. normalizer', shortLabel: 'Khôi phục dấu TV' },
      { id: 'int-s3', name: '3. predictor', shortLabel: 'Trả nhãn & độ tin cậy' },
    ],
  },
  {
    id: 'svc:rag',
    name: 'rag_service',
    port: ':8002',
    shortLabel: 'Tìm kiếm chính sách & Sinh nháp',
    summary: 'Đọc kho chính sách, lập chỉ mục tìm kiếm, lọc văn bản còn hiệu lực và sinh câu trả lời.',
    branches: [
      {
        id: 'rag.kb_index',
        name: 'ingestion & indexer',
        shortLabel: 'Nạp & Lập chỉ mục',
        summary: 'Đọc file chính sách JSON và xây dựng file chỉ mục tìm kiếm.',
        children: [
          {
            id: 'rag.kb_index.ingestion',
            name: 'ingestion',
            shortLabel: 'Đọc kho chính sách',
            summary: 'Đọc và kiểm tra cấu trúc danh sách tài liệu từ policies.json.',
            filePath: 'services/rag_service/src/ingestion.py',
          },
          {
            id: 'rag.kb_index.indexer',
            name: 'indexer',
            shortLabel: 'Xây & Nạp chỉ mục',
            summary: 'Tạo, lưu và nạp file policy_index.pkl cho bộ tìm kiếm.',
            filePath: 'services/rag_service/src/indexer.py',
          },
        ],
      },
      {
        id: 'rag.search_gen',
        name: 'retriever & generator',
        shortLabel: 'Truy xuất & Sinh văn bản',
        summary: 'Tìm tài liệu phù hợp còn hiệu lực và tạo bản nháp có trích dẫn mã chính sách.',
        children: [
          {
            id: 'rag.search_gen.retriever',
            name: 'retriever',
            shortLabel: 'Tìm kiếm & Lọc +07:00',
            summary: 'Truy xuất BM25 và loại bỏ chính sách đã hết hạn hoặc bị thay thế.',
            filePath: 'services/rag_service/src/retriever.py',
          },
          {
            id: 'rag.search_gen.generator',
            name: 'generator',
            shortLabel: 'Sinh nháp có trích dẫn',
            summary: 'Soạn bản nháp bám theo mã tài liệu [POL-...] được truy xuất.',
            filePath: 'services/rag_service/src/generator.py',
          },
        ],
      },
    ],
    flowId: 'rag.flow',
    flowTitle: 'Luồng xử lý trong RAG Service',
    flowSteps: [
      { id: 'rag-s1', name: '1. ingestion', shortLabel: 'Đọc tài liệu' },
      { id: 'rag-s2', name: '2. indexer', shortLabel: 'Lập chỉ mục' },
      { id: 'rag-s3', name: '3. retriever', shortLabel: 'Tìm & lọc hiệu lực' },
      { id: 'rag-s4', name: '4. generator', shortLabel: 'Sinh nháp [POL-...]' },
    ],
  },
  {
    id: 'svc:document',
    name: 'document_service',
    port: ':8004',
    shortLabel: 'Quản lý vòng đời chính sách',
    summary: 'Bóc tách tài liệu chính sách, tính hiệu lực theo giờ VN (+07:00) và lưu lịch sử hoàn tác.',
    branches: [
      {
        id: 'doc.extraction',
        name: 'extraction',
        shortLabel: 'Đọc file & Bóc tách',
        summary: 'Đọc nội dung file tải lên và chuyển văn bản thô thành cấu trúc chính sách.',
        children: [
          {
            id: 'doc.extraction.file_parser',
            name: 'file_parser',
            shortLabel: 'Đọc .txt / .docx',
            summary: 'Trích xuất văn bản thuần từ file tải lên.',
            filePath: 'services/document_service/src/policy_filter.py',
          },
          {
            id: 'doc.extraction.policy_filter',
            name: 'policy_filter',
            shortLabel: 'Chuẩn hóa chính sách',
            summary: 'Bóc tách tiêu đề, loại chính sách, ngày hiệu lực và danh mục.',
            filePath: 'services/document_service/src/policy_filter.py',
          },
        ],
      },
      {
        id: 'doc.lifecycle',
        name: 'lifecycle & router',
        shortLabel: 'Hiệu lực, Lưu trữ & API',
        summary: 'Tính trạng thái hiệu lực +07:00, ghi audit log, hoàn tác và mở API quản lý.',
        children: [
          {
            id: 'doc.lifecycle.active_calculator',
            name: 'active_calculator',
            shortLabel: 'Tính hiệu lực +07:00',
            summary: 'Xác định chính sách còn hiệu lực hay đã hết hạn theo giờ Việt Nam.',
            filePath: 'services/document_service/src/policy_manager.py',
          },
          {
            id: 'doc.lifecycle.policy_manager',
            name: 'policy_manager',
            shortLabel: 'CRUD, Audit & Rollback',
            summary: 'Thêm, sửa, ghi nhật ký thay đổi và khôi phục phiên bản chính sách cũ.',
            filePath: 'services/document_service/src/policy_manager.py',
          },
          {
            id: 'doc.lifecycle.document_router',
            name: 'document_router',
            shortLabel: 'API /policies',
            summary: 'Cung cấp các endpoint quản lý danh sách, lịch sử và hoàn tác chính sách.',
            filePath: 'services/document_service/src/routers/document_router.py',
          },
        ],
      },
    ],
    flowId: 'doc.flow',
    flowTitle: 'Luồng xử lý trong Document Service',
    flowSteps: [
      { id: 'doc-s1', name: '1. policy_filter', shortLabel: 'Bóc tách văn bản' },
      { id: 'doc-s2', name: '2. policy_manager', shortLabel: 'Lưu & tính +07:00' },
      { id: 'doc-s3', name: '3. update & rollback', shortLabel: 'Sửa & khôi phục' },
    ],
  },
  {
    id: 'svc:telemetry',
    name: 'telemetry_service',
    port: ':8003',
    shortLabel: 'Đơn hàng, Cache & Nhật ký vận hành',
    summary: 'Lưu dữ liệu đơn hàng SQLite, quản lý LRU cache, audit log và tính các chỉ số theo dõi.',
    branches: [
      {
        id: 'tel.storage',
        name: 'database & cache',
        shortLabel: 'Lưu trữ & Bộ nhớ đệm',
        summary: 'Khởi tạo bảng SQLite từ mock_orders.json và tăng tốc tra cứu bằng LRU cache.',
        children: [
          {
            id: 'tel.storage.database',
            name: 'database',
            shortLabel: 'SQLite & mock_orders',
            summary: 'Kiểm tra tính hợp lệ dữ liệu đơn và khởi tạo cơ sở dữ liệu SQLite.',
            filePath: 'services/telemetry_service/src/database.py',
          },
          {
            id: 'tel.storage.cache',
            name: 'OrderLRUCache',
            shortLabel: 'Cache tra cứu đơn',
            summary: 'Lưu đệm đơn theo mã đơn, SĐT và xóa đệm khi đơn hàng thay đổi.',
            filePath: 'services/telemetry_service/src/cache.py',
          },
        ],
      },
      {
        id: 'tel.operations',
        name: 'repository & metrics',
        shortLabel: 'Nghiệp vụ, Audit & Chỉ số',
        summary: 'Xử lý thao tác đơn, ghi log kiểm toán ẩn danh PII và tính toán chỉ số giám sát.',
        children: [
          {
            id: 'tel.operations.repository_orders',
            name: 'repository (Orders & Delay)',
            shortLabel: 'Duyệt đơn & Quét đơn trễ',
            summary: 'Thực thi duyệt thao tác đơn, cập nhật cache và quét đơn giao chậm.',
            filePath: 'services/telemetry_service/src/repository.py',
          },
          {
            id: 'tel.operations.repository_audit',
            name: 'repository (Audit & PII)',
            shortLabel: 'Audit log & Che PII CSV',
            summary: 'Ghi nhật ký model đã chạy và ẩn danh SĐT/Email khi xuất dữ liệu học.',
            filePath: 'services/telemetry_service/src/repository.py',
          },
          {
            id: 'tel.operations.metrics',
            name: 'metrics',
            shortLabel: 'NED, Drift & Shadow',
            summary: 'Tính khoảng cách chỉnh sửa NED, phát hiện duyệt vội và theo dõi drift.',
            filePath: 'services/telemetry_service/src/metrics.py',
          },
        ],
      },
    ],
    flowId: 'tel.flow',
    flowTitle: 'Luồng xử lý trong Telemetry Service',
    flowSteps: [
      { id: 'tel-s1', name: '1. database & cache', shortLabel: 'Nạp & đọc đơn' },
      { id: 'tel-s2', name: '2. repository', shortLabel: 'Duyệt hủy & xóa cache' },
      { id: 'tel-s3', name: '3. metrics', shortLabel: 'Tính chỉ số theo dõi' },
    ],
  },
];

export const SYSTEM_FLOW_LINKS: SystemLinkSpec[] = [
  {
    id: 'sys.fe_gateway',
    fromLabel: 'Frontend (:5173)',
    toLabel: 'Gateway (:8000)',
    shortLabel: 'REST /query & SSE /query_stream',
    summary: 'Kiểm tra phản hồi đồng nhất giữa kênh thường, kênh stream và xử lý ngắt kết nối.',
  },
  {
    id: 'sys.gateway_conv',
    fromLabel: 'Gateway (:8000)',
    toLabel: 'Conversation (:8006)',
    shortLabel: 'Health 6/6 & CircuitBreaker',
    summary: 'Kiểm tra đầu khám /health các service và ngắt mạch khi Conversation gặp lỗi.',
  },
  {
    id: 'sys.conv_ai_rag',
    fromLabel: 'Conv / Gateway',
    toLabel: 'Intent (:8005) & RAG (:8002)',
    shortLabel: 'Dự phòng ADR-002 & Fallback',
    summary: 'Kiểm tra chuỗi lùi LLM → ML → chuyển nhân viên và nhánh dự phòng Gateway.',
  },
  {
    id: 'sys.doc_rag_sync',
    fromLabel: 'Document (:8004)',
    toLabel: 'RAG (:8002)',
    shortLabel: 'Đồng bộ chỉ mục /sync-kb',
    summary: 'Kiểm tra tạo mới, hết hạn và hoàn tác chính sách tự đồng bộ sang bộ tìm kiếm RAG.',
  },
  {
    id: 'sys.wal_e2e',
    fromLabel: 'Backend Services',
    toLabel: 'Telemetry (:8003)',
    shortLabel: '30 luồng WAL & E2E Khách ↔ NV',
    summary: 'Kiểm tra chạy đồng thời 30 luồng SQLite WAL và quy trình từ khách hỏi tới nhân viên duyệt.',
  },
  {
    id: 'sys.llm_tls',
    fromLabel: 'Backend Services',
    toLabel: 'External LLM (HTTPS)',
    shortLabel: 'Khóa Offline & TLS ADR-004',
    summary: 'Kiểm tra không phát sinh gọi mạng ngoài khi offline và bắt buộc xác thực chứng chỉ TLS.',
  },
];
