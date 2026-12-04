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

test('TESTING_PILLAR_CONFIG covers 5 groups and all 18 consolidated testing items', () => {
  const cfg = qaCatalog.TESTING_PILLAR_CONFIG;
  assert.equal(cfg.groups.length, 5);
  const items = cfg.groups.flatMap((g) => g.items);
  assert.equal(items.length, 18);
  assert.equal(items[0].code, 'T-1.1');
  assert.equal(items[2].code, 'T-1.3');
  assert.equal(items[3].code, 'T-2.1');
  assert.equal(items[5].code, 'T-2.3');
  assert.equal(items[6].code, 'T-3.1');
  assert.equal(items[8].code, 'T-3.3');
  assert.equal(items[9].code, 'T-19');
  assert.equal(items[10].code, 'T-20');
  assert.equal(items[15].code, 'T-5.1');
  assert.equal(items[17].code, 'T-5.3');

  const summary = qaCatalog.summarizePillarReadiness(cfg);
  assert.equal(summary.total, 18);
  assert.equal(summary.ready + summary.partial + summary.planned, 18);
});

test('EVALUATION_PILLAR_CONFIG covers Dataset Explorer and all 20 evaluation items', () => {
  const cfg = qaCatalog.EVALUATION_PILLAR_CONFIG;
  assert.equal(cfg.groups.length, 5);
  const items = cfg.groups.flatMap((g) => g.items);
  const evalItems = items.filter((i) => i.code.startsWith('E-'));
  assert.equal(evalItems.length, 20);
  assert.equal(evalItems[0].code, 'E-01');
  assert.equal(evalItems[19].code, 'E-20');

  const benchmarkItems = items.filter((i) => i.code.startsWith('BM-'));
  assert.equal(benchmarkItems.length, 3);
});

test('resolveSelectionView strictly separates UI Preview from Live API mode (zero fake metrics leak)', () => {
  const previewView = qaCatalog.resolveSelectionView(
    qaCatalog.EVALUATION_PILLAR_CONFIG,
    'e-11',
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
    'e-11',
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
    't-19',
    'live',
    {
      overall_status: 'PASSED',
      modules: [
        {
          id: 'dot1_4_guardrails',
          name: 'Guardrail Suite',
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
