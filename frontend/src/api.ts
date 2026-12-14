import { signOutWeb, webConfig, webToken } from './web-session';

export interface Summary {
  caseCount: number;
  eventCount: number;
  meanObservedDurationSeconds: number | null;
  reworkCaseCount: number;
  reworkCaseProportion: number;
}
export interface ProcessMap {
  nodes: {id: string; occurrences: number; caseCount: number}[];
  edges: {source: string; target: string; frequency: number; medianIntervalSeconds: number}[];
}
export interface Variant {
  activities: string[];
  frequency: number;
  proportion: number;
  meanDurationSeconds: number;
}
export interface Insight {id: string; value: number; denominator: number; caseIds: string[]}
export interface CaseDetail {
  caseId: string;
  observedDurationSeconds: number;
  events: {activity: string; timestamp: string; sourceOrder: number}[];
}
interface Run {
  status: 'queued' | 'running' | 'failed' | 'succeeded';
  summary?: Summary;
  quality?: {invalidRows: number; errors: {row: number; error: string}[]};
  error?: {message: string};
}
export interface Results {
  id: string;
  summary: Summary;
  graph: ProcessMap;
  variants: Variant[];
  insights: Insight[];
  quality?: Run['quality'];
}
type Mapping = Record<'case_id' | 'activity' | 'timestamp', string>;

export class RequestError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const hosted = webConfig();
  const headers = new Headers(init?.headers);
  if (hosted) {
    const token = webToken();
    if (token) headers.set('Authorization', 'Bearer ' + token);
  }
  const response = await fetch((hosted ? hosted.apiUrl + '/web' : '/api') + path, {...init, headers});
  if (hosted && response.status === 401) {
    signOutWeb();
    window.dispatchEvent(new Event('processminer:session-expired'));
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new RequestError(response.status, error?.message || `La API respondió con error (${response.status}).`);
  }
  return response.json() as Promise<T>;
}

function post<T>(path: string, data: object) {
  return request<T>(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
}

export async function analyzeFile(file: File, mapping: Mapping, sourceTimezone: string): Promise<Results> {
  const {projectId} = await post<{projectId: string}>('/projects', {name: file.name});
  const project = '/projects/' + projectId;
  const ticket = await post<{datasetId: string; datasetVersion: string; uploadUrl: string; headers: Record<string, string>}>(
    project + '/datasets/upload-url', {fileName: file.name, contentType: 'text/csv', sizeBytes: file.size},
  );
  const upload = {method: 'PUT', headers: ticket.headers, body: file};
  if (webConfig()) {
    const response = await fetch(ticket.uploadUrl, {...upload, redirect: 'error'});
    if (!response.ok) throw new Error('S3 rechazó la carga del CSV.');
  } else {
    await request(new URL(ticket.uploadUrl).pathname, upload);
  }
  const config = await post<object>('/datasets/' + ticket.datasetId + '/mapping', {
    datasetVersion: ticket.datasetVersion, mapping, sourceTimezone: sourceTimezone || undefined,
  });
  const {analysisId} = await post<{analysisId: string}>(project + '/analyses', config);
  const path = '/analyses/' + analysisId;
  let run = await request<Run>(path);
  for (let attempt = 0; attempt < 30 && ['queued', 'running'].includes(run.status); attempt++) {
    await new Promise(resolve => setTimeout(resolve, 500));
    run = await request<Run>(path);
  }
  if (run.status !== 'succeeded' || !run.summary) {
    throw new Error(run.error?.message || 'El análisis no terminó a tiempo.');
  }
  return readResults(analysisId, run);
}

export async function restoreAnalysis(analysisId: string): Promise<Results> {
  const signal = AbortSignal.timeout(10000);
  const run = await request<Run>('/analyses/' + analysisId, {signal});
  if (run.status !== 'succeeded' || !run.summary) {
    throw new RequestError(409, 'El análisis anterior ya no está disponible.');
  }
  return readResults(analysisId, run, signal);
}

async function readResults(analysisId: string, run: Run, signal?: AbortSignal): Promise<Results> {
  const summary = run.summary;
  if (!summary) throw new Error('El análisis no tiene un resumen disponible.');
  const path = '/analyses/' + analysisId;
  const [graph, variants, insightPage] = await Promise.all([
    request<ProcessMap>(path + '/process-map', {signal}),
    request<Variant[]>(path + '/variants', {signal}),
    request<{items: Insight[]}>(path + '/insights', {signal}),
  ]);
  return {id: analysisId, summary, graph, variants, insights: insightPage.items, quality: run.quality};
}

export function readCase(analysisId: string, caseId: string) {
  return request<CaseDetail>(`/analyses/${analysisId}/cases/${encodeURIComponent(caseId)}`);
}

export interface CopilotReply {
  answer: string;
  analysisId: string;
  evidence: ({kind: 'case'; label: string; caseId: string; sourceOrder?: number} |
             {kind: 'section'; label: string; section: string})[];
}

export async function copilotAvailable() {
  if (webConfig()) return true;
  const result = await request<{copilot: boolean}>('/capabilities').catch(() => null);
  return result?.copilot === true;
}

export function askCopilot(analysisId: string, question: string) {
  return post<CopilotReply>('/analyses/' + analysisId + '/copilot', {
    question, evaluationId: conformanceEvaluation(analysisId) ?? undefined,
  });
}

export type BottleneckSort = 'median' | 'total';
export interface Bottleneck {
  source: string;
  target: string;
  frequency: number;
  caseCount: number;
  medianIntervalSeconds: number;
  totalIntervalSeconds: number;
  cases: {caseId: string; occurrences: number; totalIntervalSeconds: number}[];
}

export function readBottlenecks(id: string, sort: BottleneckSort) {
  return request<{analysisId: string; items: Bottleneck[]}>('/analyses/' + id + '/bottlenecks?sort=' + sort);
}

export type ConformanceRule =
  | {type: 'required'; activity: string}
  | {type: 'precedes'; activity: string; before: string};

export interface ConformanceViolation {
  caseId: string;
  reason: 'missingActivity' | 'missingPredecessor';
  activity: string;
  before?: string;
  sourceOrder?: number;
  timestamp?: string;
}

export interface RuleResult {
  passed: number;
  failed: number;
  notApplicable: number;
  totalCases: number;
  applicableCases: number;
  violations: ConformanceViolation[];
}

export interface ConformanceReport {
  analysisId: string;
  evaluationId?: string;
  results: RuleResult[];
}

export function conformanceEvaluation(id: string, update?: string | null): string | null {
  const key = 'processminer:conformance:' + id;
  try {
    if (update === null) sessionStorage.removeItem(key);
    else if (update !== undefined) sessionStorage.setItem(key, update);
    const value = sessionStorage.getItem(key);
    return value && /^[a-f0-9]{64}$/.test(value) ? value : null;
  } catch { return null; }
}

export function readConformance(id: string, evaluationId: string) {
  return request<ConformanceReport>('/analyses/' + id + '/conformance/' + evaluationId);
}

export function evaluateConformance(id: string, rules: ConformanceRule[]) {
  return post<ConformanceReport>('/analyses/' + id + '/conformance', {rules});
}

export interface SimulationReport {
  analysisId: string;
  caseCount: number;
  sourceIndex: number;
  targetIndex: number;
  transferredCases: number;
  baselineMeanSeconds: number;
  scenarioMeanSeconds: number;
  deltaSeconds: number;
  deltaPercent: number | null;
  variants: {
    variantIndex: number;
    activities: string[];
    observedCases: number;
    simulatedCases: number;
    meanDurationSeconds: number;
  }[];
}

export function runSimulation(id: string, sourceIndex: number, targetIndex: number, caseCount: number) {
  return post<SimulationReport>('/analyses/' + id + '/simulations', {sourceIndex, targetIndex, caseCount});
}
