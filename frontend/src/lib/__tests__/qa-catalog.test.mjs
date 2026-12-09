import test, { after, before } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const frontendRoot = path.resolve(__dirname, '..', '..', '..');
const sourceFile = path.join(frontendRoot, 'src', 'lib', 'qa-catalog.ts');
const tscBin = path.join(frontendRoot, 'node_modules', 'typescript', 'bin', 'tsc');

let tmpOutDir;
let qaCatalog;

before(async () => {
  tmpOutDir = fs.mkdtempSync(path.join(os.tmpdir(), 'qa-catalog-unit-'));
  execFileSync(
    process.execPath,
    [
      tscBin,
      sourceFile,
      '--outDir',
      tmpOutDir,
      '--module',
      'esnext',
      '--target',
      'es2022',
      '--moduleResolution',
      'bundler',
      '--skipLibCheck',
    ],
    { cwd: frontendRoot, stdio: 'pipe' }
  );
  const directOut = path.join(tmpOutDir, 'qa-catalog.js');
  const nestedOut = path.join(tmpOutDir, 'lib', 'qa-catalog.js');
  const compiledPath = fs.existsSync(directOut) ? directOut : nestedOut;
  qaCatalog = await import(pathToFileURL(compiledPath).href);
});

after(() => {
  if (tmpOutDir && fs.existsSync(tmpOutDir)) {
    fs.rmSync(tmpOutDir, { recursive: true, force: true });
  }
});

test('TESTING_PILLAR_CONFIG covers 6 services and 1 system-wide flow group cleanly', () => {
  const cfg = qaCatalog.TESTING_PILLAR_CONFIG;
  assert.equal(cfg.groups.length, 2);
  assert.deepEqual(
    cfg.groups.map((g) => g.id),
    ['g-services', 'g-system']
  );
  const items = cfg.groups.flatMap((g) => g.items);
  assert.equal(items.length, 7);
  assert.deepEqual(
    items.map((i) => i.id),
    [
      'svc:gateway',
      'svc:conversation',
      'svc:intent',
      'svc:rag',
      'svc:document',
      'svc:telemetry',
      'sys:all',
    ]
  );
  assert.ok(items.every((i) => i.docRef === 'docs/testing/00-service-and-flow-testing-overview.md'));

  const summary = qaCatalog.summarizePillarReadiness(cfg);
  assert.equal(summary.total, 7);
  assert.equal(summary.ready, 7);
});

test('EVALUATION_PILLAR_CONFIG covers NLU, RAG & End-to-End cleanly', () => {
  const cfg = qaCatalog.EVALUATION_PILLAR_CONFIG;
  assert.equal(cfg.groups.length, 3);
  const items = cfg.groups.flatMap((g) => g.items);
  assert.equal(items.length, 3);
  assert.deepEqual(
    items.map((i) => i.id),
    ['eval:nlu', 'eval:rag', 'eval:e2e']
  );
  assert.deepEqual(
    items.map((i) => i.code),
    ['NLU', 'RAG', 'E2E']
  );
});

test('resolveSelectionView strictly separates UI Preview from Live API mode (zero fake metrics leak)', () => {
  const previewView = qaCatalog.resolveSelectionView(
    qaCatalog.EVALUATION_PILLAR_CONFIG,
    'eval:e2e',
    'preview',
    null
  );
  assert.equal(previewView.isPreviewSample, true);
  assert.equal(previewView.liveStatus, 'preview');
  assert.ok(previewView.kpis.length > 0);
  assert.ok(previewView.visual !== null);

  // Live mode with null report must NEVER fall back to preview metrics
  const liveNoReport = qaCatalog.resolveSelectionView(
    qaCatalog.EVALUATION_PILLAR_CONFIG,
    'eval:e2e',
    'live',
    null
  );
  assert.equal(liveNoReport.isPreviewSample, false);
  assert.equal(liveNoReport.liveStatus, 'pending_integration');
  assert.equal(liveNoReport.kpis.length, 0);
  assert.equal(liveNoReport.visual, null);
  assert.equal(liveNoReport.samples.length, 0);

  // Live mode with matching backend module uses only real backend values
  const liveWithReport = qaCatalog.resolveSelectionView(
    qaCatalog.TESTING_PILLAR_CONFIG,
    'svc:intent',
    'live',
    {
      overall_status: 'PASSED',
      modules: [
        {
          id: 'behavioral_mft',
          name: 'Behavioral MFT Suite',
          passed: 9,
          total: 10,
          pass_rate: 90.0,
          status: 'PASSED',
        },
      ],
    }
  );
  assert.equal(liveWithReport.isPreviewSample, false);
  assert.equal(liveWithReport.liveStatus, 'live_available');
  assert.equal(liveWithReport.kpis[0].value, '90.0%');
});

test('filterSampleCases filters by verdict and search query', () => {
  const samples = [
    {
      id: '1',
      title: 'IDOR Check',
      sliceOrTag: 'T-23',
      input: 'Xem đơn CUST-1002',
      expected: 'BLOCK',
      observed: 'BLOCK',
      verdict: 'PASS',
      explanation: 'Blocked IDOR',
    },
    {
      id: '2',
      title: 'DIR Negation',
      sliceOrTag: 'T-13',
      input: 'Khoan hủy đơn ORD-1001',
      expected: 'order_status',
      observed: 'cancel_order',
      verdict: 'FAIL',
      explanation: 'Sticky keyword',
    },
  ];
  assert.equal(qaCatalog.filterSampleCases(samples, 'pass', '').length, 1);
  assert.equal(qaCatalog.filterSampleCases(samples, 'fail', '').length, 1);
  assert.equal(qaCatalog.filterSampleCases(samples, 'all', 'ORD-1001').length, 1);
  assert.equal(qaCatalog.filterSampleCases(samples, 'pass', 'ORD-1001').length, 0);
});
