export interface ApiCitation {
  reference: number;
  source_node_id: string;
  source_title: string;
  page_number: number | null;
  chunk_index: number;
  similarity: number;
  text: string;
}

export interface ApiNode {
  id: string;
  type: string;
  title: string;
  summary: string | null;
  source_url: string | null;
  citations?: ApiCitation[] | null;
  x: number;
  y: number;
}

export interface ApiEdge {
  id: string;
  source_id: string;
  target_id: string;
  relation: string;
  status: string;
  confidence?: number | null;
  reason?: string | null;
}

export interface SuggestionResult {
  created: ApiEdge[];
  compared_pairs: number;
  skipped_existing: number;
  best_similarity: number | null;
}

export interface Graph {
  nodes: ApiNode[];
  edges: ApiEdge[];
}

export interface ApiEvent {
  id: string;
  agent_name: string;
  task: string;
  purpose: string;
  status: string;
  progress: number;
  evidence: string | null;
  proposed_action: string | null;
}

const BASE_URL = 'https://researchgraph-0hyq.onrender.com';

async function failureMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === 'string') return body.detail;
  } catch {
    // ignore, use the status code below
  }
  return `Backend error ${res.status}`;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await failureMessage(res));
  return res.json();
}

export async function getGraph(): Promise<Graph> {
  const res = await fetch(`${BASE_URL}/graph`);
  if (!res.ok) throw new Error(await failureMessage(res));
  return res.json();
}

export async function listEvents(): Promise<ApiEvent[]> {
  const res = await fetch(`${BASE_URL}/events`);
  if (!res.ok) throw new Error(await failureMessage(res));
  return res.json();
}

export async function savePosition(id: string, x: number, y: number): Promise<void> {
  const res = await fetch(`${BASE_URL}/nodes/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ x, y }),
  });
  if (!res.ok) throw new Error(await failureMessage(res));
}

export function addSource(url: string): Promise<ApiNode> {
  return post('/sources', { url });
}

export function askQuestion(text: string): Promise<{ question: ApiNode; answer: ApiNode }> {
  return post('/questions', { text });
}

export function proposeExperiment(paperNodeId: string | null): Promise<{ node: ApiNode; event: ApiEvent }> {
  return post('/experiments', { config: {}, paper_node_id: paperNodeId });
}

export function decideEvent(eventId: string, decision: 'approve' | 'reject'): Promise<unknown> {
  return post(`/events/${eventId}/decision`, { decision });
}

export function proposeWhatIf(nodeId: string, changes: Record<string, number>): Promise<{ event: ApiEvent }> {
  return post(`/nodes/${nodeId}/whatif`, { changes });
}

export function compareRuns(nodeId: string): Promise<{ note: ApiNode }> {
  return post(`/nodes/${nodeId}/compare`, {});
}

export async function exportMarkdown(): Promise<{ filename: string; content: string }> {
  const res = await fetch(`${BASE_URL}/export?format=md`);
  if (!res.ok) throw new Error(await failureMessage(res));
  return res.json();
}

export function generateSuggestions(): Promise<SuggestionResult> {
  return post('/suggestions/generate', {});
}

export async function decideEdge(edgeId: string, status: 'accepted' | 'rejected'): Promise<ApiEdge> {
  const res = await fetch(`${BASE_URL}/edges/${edgeId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error(await failureMessage(res));
  return res.json();
}
