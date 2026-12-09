import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  useNodesState,
  useEdgesState,
  MarkerType,
} from '@xyflow/react';
import type { Node, Edge, NodeProps } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  addSource,
  askQuestion,
  compareRuns,
  decideEvent,
  exportMarkdown,
  getGraph,
  listEvents,
  proposeExperiment,
  proposeWhatIf,
  savePosition, decideEdge, generateSuggestions } from './api';
import type { ApiCitation, ApiEdge, ApiEvent, ApiNode } from './api';
import './App.css';

type ResearchNodeData = { title: string; type: string; summary: string | null; source_url: string | null; selected?: boolean };
type ResearchFlowNode = Node<ResearchNodeData>;

const TYPE_META: Record<string, { label: string; icon: string; color: string }> = {
  arxiv: { label: 'Research paper', icon: '▤', color: '#65a9ff' },
  paper: { label: 'Research paper', icon: '▤', color: '#65a9ff' },
  question: { label: 'Research question', icon: '?', color: '#b69aff' },
  answer: { label: 'AI answer', icon: '✦', color: '#50d6bd' },
  experiment: { label: 'Experiment', icon: '⌁', color: '#f4b75e' },
  result: { label: 'Experiment result', icon: '▥', color: '#6bd49b' },
  comparison: { label: 'Comparison', icon: '⇄', color: '#e58ac7' },
  note: { label: 'Research note', icon: '≡', color: '#9ca9bc' },
};

function metaFor(type: string) {
  return TYPE_META[type.toLowerCase()] ?? { label: type || 'Research item', icon: '◇', color: '#93a4b8' };
}

function ResearchCard({ data, selected }: NodeProps<ResearchFlowNode>) {
  const meta = metaFor(data.type);
  return (
    <div className={`research-node ${selected ? 'is-selected' : ''}`} style={{ '--node-accent': meta.color } as React.CSSProperties}>
      <Handle type="target" position={Position.Top} />
      <div className="node-card-top">
        <span className="node-icon">{meta.icon}</span>
        <span className="node-type">{meta.label}</span>
      </div>
      <div className="node-title">{data.title}</div>
      {data.summary && <div className="node-summary">{data.summary}</div>}
      <Handle type="source" position={Position.Bottom} />
    </div>
  );
}

const nodeTypes = { research: ResearchCard };

const NODE_WIDTH = 280;
const NODE_HEIGHT = 150;
const COLUMN_GAP = 150;
const ROW_GAP = 64;

function fallbackLayer(type: string): number {
  switch (type.toLowerCase()) {
    case 'paper':
    case 'arxiv': return 0;
    case 'question': return 1;
    case 'answer': return 2;
    case 'experiment': return 3;
    case 'result':
    case 'comparison': return 4;
    default: return 2;
  }
}

/**
 * Layer nodes using the graph's existing directed edges.
 * Cycles and disconnected nodes are placed in sensible fallback layers;
 * this function never creates or changes graph relationships.
 */
function calculateGraphLayout(graphNodes: ApiNode[], graphEdges: ApiEdge[]) {
  const ids = graphNodes.map((node) => node.id);
  const known = new Set(ids);
  const indegree = new Map<string, number>(ids.map((id) => [id, 0]));
  const outgoing = new Map<string, string[]>(ids.map((id) => [id, []]));

  for (const edge of graphEdges) {
    if (!known.has(edge.source_id) || !known.has(edge.target_id)) continue;
    outgoing.get(edge.source_id)!.push(edge.target_id);
    indegree.set(edge.target_id, (indegree.get(edge.target_id) ?? 0) + 1);
  }

  const queue = ids.filter((id) => indegree.get(id) === 0);
  const layers = new Map<string, number>(ids.map((id) => [id, 0]));
  const visited = new Set<string>();

  while (queue.length > 0) {
    const current = queue.shift()!;
    visited.add(current);
    for (const target of outgoing.get(current) ?? []) {
      layers.set(target, Math.max(layers.get(target) ?? 0, (layers.get(current) ?? 0) + 1));
      const remaining = (indegree.get(target) ?? 0) - 1;
      indegree.set(target, remaining);
      if (remaining === 0) queue.push(target);
    }
  }

  for (const node of graphNodes) {
    if (!visited.has(node.id)) {
      layers.set(node.id, fallbackLayer(node.type));
    } else if ((outgoing.get(node.id) ?? []).length === 0 && (layers.get(node.id) ?? 0) === 0) {
      layers.set(node.id, fallbackLayer(node.type));
    }
  }

  const grouped = new Map<number, ApiNode[]>();
  for (const node of graphNodes) {
    const layer = layers.get(node.id) ?? fallbackLayer(node.type);
    if (!grouped.has(layer)) grouped.set(layer, []);
    grouped.get(layer)!.push(node);
  }

  const maxRows = Math.max(1, ...Array.from(grouped.values(), (items) => items.length));
  const positions = new Map<string, { x: number; y: number }>();

  [...grouped.keys()].sort((a, b) => a - b).forEach((layer, columnIndex) => {
    const items = grouped.get(layer)!;
    items.sort((a, b) => {
      const typeOrder = fallbackLayer(a.type) - fallbackLayer(b.type);
      return typeOrder || a.title.localeCompare(b.title);
    });
    const columnHeight = items.length * NODE_HEIGHT + Math.max(0, items.length - 1) * ROW_GAP;
    const totalHeight = maxRows * NODE_HEIGHT + Math.max(0, maxRows - 1) * ROW_GAP;
    const startY = Math.max(48, (totalHeight - columnHeight) / 2 + 48);

    items.forEach((node, rowIndex) => {
      positions.set(node.id, {
        x: 56 + columnIndex * (NODE_WIDTH + COLUMN_GAP),
        y: startY + rowIndex * (NODE_HEIGHT + ROW_GAP),
      });
    });
  });

  return positions;
}

function download(filename: string, content: string) {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = href;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(href);
}

function statusLabel(status: string) {
  return status.replaceAll('_', ' ');
}

function App() {
  const [nodes, setNodes, onNodesChange] = useNodesState<ResearchFlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [apiNodes, setApiNodes] = useState<Record<string, ApiNode>>({});
  const [apiEdges, setApiEdges] = useState<ApiEdge[]>([]);
  const [events, setEvents] = useState<ApiEvent[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [url, setUrl] = useState('');
  const [question, setQuestion] = useState('');
  const [learningRate, setLearningRate] = useState('0.01');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('Workspace connected');
  const [error, setError] = useState<string | null>(null);
  const [activeView, setActiveView] = useState('all');
  const [search, setSearch] = useState('');
  const lastSignature = useRef('');
  const flowInstance = useRef<{ fitView: (options?: { padding?: number; duration?: number; maxZoom?: number }) => unknown } | null>(null);

  const loadGraph = useCallback(async () => {
    const graph = await getGraph();
    const ids = new Set(graph.nodes.map((node) => node.id));
    setApiNodes(Object.fromEntries(graph.nodes.map((node) => [node.id, node])));
    setApiEdges(graph.edges);
    setNodes(graph.nodes.map((node) => ({
      id: node.id,
      type: 'research',
      position: { x: node.x, y: node.y },
      data: { title: node.title, type: node.type, summary: node.summary, source_url: node.source_url },
    })));
    setEdges(graph.edges
      .filter((edge) => edge.status !== 'rejected' && ids.has(edge.source_id) && ids.has(edge.target_id))
      .map((edge) => ({
        id: edge.id,
        source: edge.source_id,
        target: edge.target_id,
        label: edge.status === 'suggested' ? `suggested: ${edge.relation.replaceAll('_', ' ')}` : edge.relation.replaceAll('_', ' '),
        type: 'smoothstep',
        animated: edge.status === 'active',
        data: { status: edge.status },
        markerEnd: { type: MarkerType.ArrowClosed, color: edge.status === 'suggested' ? '#f5b342' : '#53647a' },
        style: edge.status === 'suggested' ? { stroke: '#f5b342', strokeWidth: 1.8, strokeDasharray: '6 4' } : { stroke: '#53647a', strokeWidth: 1.5 },
        labelStyle: { fill: edge.status === 'suggested' ? '#f5b342' : '#9aa9bc', fontSize: 10 },
        labelBgStyle: { fill: '#151e2b', fillOpacity: 0.95 },
      })));
  }, [setNodes, setEdges]);

  const refreshEvents = useCallback(async () => {
    const list = await listEvents();
    setEvents(list);
    return list;
  }, []);

  useEffect(() => {
    Promise.all([loadGraph(), refreshEvents()]).catch((err: unknown) => setError(err instanceof Error ? err.message : 'Unable to connect to backend'));
  }, [loadGraph, refreshEvents]);

  useEffect(() => {
    let stopped = false;
    const tick = async () => {
      try {
        const list = await listEvents();
        if (stopped) return;
        setEvents(list);
        const signature = list.map((event) => `${event.id}:${event.status}`).join('|');
        if (lastSignature.current && signature !== lastSignature.current) await loadGraph();
        lastSignature.current = signature;
      } catch {
        // A temporary backend restart is handled by the next poll.
      }
    };
    const timer = window.setInterval(tick, 4000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [loadGraph]);

  const run = async (label: string, work: () => Promise<void>) => {
    setBusy(true);
    setStatus(label);
    try {
      await work();
    } catch (err) {
      setStatus(`Action failed: ${err instanceof Error ? err.message : 'Unknown error'}`);
    } finally {
      setBusy(false);
    }
  };

  const handleAddPaper = () => run('Importing research paper…', async () => {
    await addSource(url.trim());
    await loadGraph();
    setUrl('');
    setStatus('Research paper added to your workspace');
  });

  const handleSuggestLinks = () => run('Comparing papers to find related sources…', async () => {
    const result = await generateSuggestions();
    await loadGraph();
    await refreshEvents();
    if (result.created.length > 0) {
      setSelectedId(result.created[0].source_id);
      setStatus(`${result.created.length} suggested link(s). Review them in the inspector.`);
    } else if (result.compared_pairs === 0) {
      setStatus('Add at least two papers to get link suggestions.');
    } else if (result.skipped_existing > 0) {
      setStatus('No new links. Your papers already have a link between them.');
    } else {
      setStatus('No papers were similar enough to suggest a link.');
    }
  });

  const handleEdgeDecision = (edgeId: string, decision: 'accepted' | 'rejected') => run(decision === 'accepted' ? 'Accepting link…' : 'Rejecting link…', async () => {
    await decideEdge(edgeId, decision);
    await loadGraph();
    setStatus(decision === 'accepted' ? 'Link accepted and added to the graph' : 'Link rejected and removed');
  });

  const handleAsk = () => run('Question Agent is researching…', async () => {
    const askedText = question.trim();
    await askQuestion(askedText);
    await loadGraph();
    await refreshEvents();

    // The question endpoint may serialize its node objects without fields.
    // Find the newly created answer in the graph response instead.
    const refreshedGraph = await getGraph();
    const answerTitle = `Answer: ${askedText.slice(0, 60)}`;
    const newAnswer = [...refreshedGraph.nodes].reverse().find(
      (node) => node.type.toLowerCase() === 'answer' && node.title === answerTitle
    );

    setQuestion('');
    if (newAnswer) setSelectedId(newAnswer.id);
    setStatus('Answer added to the research graph');
  });

  const handleRunExperiment = () => run('Preparing experiment for approval…', async () => {
    const paper = Object.values(apiNodes).find((node) => node.type === 'arxiv' || node.type === 'paper');
    await proposeExperiment(paper ? paper.id : null);
    await loadGraph();
    await refreshEvents();
    setStatus('Experiment proposed. Review it in Agent activity.');
  });

  const handleDecision = (eventId: string, decision: 'approve' | 'reject') => run(decision === 'approve' ? 'Running approved experiment…' : 'Rejecting experiment…', async () => {
    await decideEvent(eventId, decision);
    await loadGraph();
    await refreshEvents();
    setStatus(decision === 'approve' ? 'Experiment completed' : 'Experiment proposal rejected');
  });

  const handleWhatIf = (nodeId: string) => run('Preparing what-if experiment…', async () => {
    await proposeWhatIf(nodeId, { learning_rate: Number(learningRate) });
    await refreshEvents();
    setStatus('What-if proposal created. Review it in Agent activity.');
  });

  const handleCompare = (nodeId: string) => run('Comparing experiment runs…', async () => {
    const result = await compareRuns(nodeId);
    await loadGraph();
    await refreshEvents();
    setSelectedId(result.note.id);
    setStatus('Comparison added to your research graph');
  });

  const handleExport = () => run('Preparing research export…', async () => {
    const file = await exportMarkdown();
    download(file.filename, file.content);
    setStatus(`Exported ${file.filename}`);
  });

  const handleNodeDragStop = useCallback((_event: MouseEvent | TouchEvent, node: ResearchFlowNode) => {
    savePosition(node.id, node.position.x, node.position.y).catch((err: unknown) => {
      setStatus(`Could not save node position: ${err instanceof Error ? err.message : 'Unknown error'}`);
    });
  }, []);

  const handleArrangeGraph = () => run('Arranging research by its connections…', async () => {
    const graph = await getGraph();
    const positions = calculateGraphLayout(graph.nodes, graph.edges.filter((edge) => edge.status !== 'rejected'));
    const positionedNodes = graph.nodes.map((node) => ({
      ...node,
      ...(positions.get(node.id) ?? { x: node.x, y: node.y }),
    }));

    setApiNodes(Object.fromEntries(positionedNodes.map((node) => [node.id, node])));
    setNodes(positionedNodes.map((node) => ({
      id: node.id,
      type: 'research',
      position: { x: node.x, y: node.y },
      data: { title: node.title, type: node.type, summary: node.summary, source_url: node.source_url },
    })));

    await Promise.all(positionedNodes.map((node) => savePosition(node.id, node.x, node.y)));
    window.setTimeout(() => {
      flowInstance.current?.fitView({ padding: 0.16, duration: 500, maxZoom: 0.95 });
    }, 80);
    setStatus('Graph arranged and node positions saved');
  });

  const handleFitGraph = () => {
    flowInstance.current?.fitView({ padding: 0.16, duration: 450, maxZoom: 0.95 });
  };

  const selected = selectedId ? apiNodes[selectedId] : null;
  const selectedConnections = useMemo(() => {
    if (!selectedId) return [];
    return edges.flatMap((edge) => {
      if (edge.data?.status === 'suggested') return [];
      if (edge.source !== selectedId && edge.target !== selectedId) return [];
      const otherId = edge.source === selectedId ? edge.target : edge.source;
      const other = apiNodes[otherId];
      if (!other) return [];
      return [{ node: other, relation: String(edge.label ?? 'related') }];
    });
  }, [selectedId, edges, apiNodes]);
  const suggestedLinks = useMemo(() => {
    if (!selectedId) return [];
    return apiEdges.flatMap((edge) => {
      if (edge.status !== 'suggested') return [];
      if (edge.source_id !== selectedId && edge.target_id !== selectedId) return [];
      const other = apiNodes[edge.source_id === selectedId ? edge.target_id : edge.source_id];
      return other ? [{ edge, other }] : [];
    });
  }, [selectedId, apiEdges, apiNodes]);
  const visibleNodes = useMemo(() => nodes.filter((node) => {
    const type = node.data.type.toLowerCase();
    const matchesView = activeView === 'all'
      || (activeView === 'papers' && ['paper', 'arxiv'].includes(type))
      || (activeView === 'questions' && ['question', 'answer'].includes(type))
      || (activeView === 'experiments' && ['experiment', 'result', 'comparison'].includes(type));
    const matchesSearch = `${node.data.title} ${node.data.type} ${node.data.summary ?? ''}`.toLowerCase().includes(search.toLowerCase());
    return matchesView && matchesSearch;
  }), [nodes, activeView, search]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map((node) => node.id)), [visibleNodes]);
  const visibleEdges = useMemo(() => edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target)), [edges, visibleIds]);
  const recentEvents = [...events].reverse().slice(0, 10);
  const counts = useMemo(() => ({
    papers: nodes.filter((node) => ['paper', 'arxiv'].includes(node.data.type.toLowerCase())).length,
    questions: nodes.filter((node) => ['question', 'answer'].includes(node.data.type.toLowerCase())).length,
    experiments: nodes.filter((node) => ['experiment', 'result', 'comparison'].includes(node.data.type.toLowerCase())).length,
  }), [nodes]);

  if (error) {
    return <main className="connection-screen"><div className="connection-card"><div className="brand-mark">R</div><h1>ResearchGraph couldn't connect</h1><p>{error}</p><p className="muted">Start the FastAPI backend on port 8000, then retry.</p><button className="primary-button" onClick={() => { setError(null); Promise.all([loadGraph(), refreshEvents()]).catch((err: unknown) => setError(err instanceof Error ? err.message : 'Unable to connect')); }}>Retry connection</button></div></main>;
  }

  return (
    <div className="app-shell">
      <aside className="left-sidebar">
        <div className="brand"><div className="brand-mark">R</div><div><strong>ResearchGraph</strong><span>AI research workspace</span></div></div>
        <div className="workspace-label">WORKSPACE</div>
        <button className={`nav-item ${activeView === 'all' ? 'active' : ''}`} onClick={() => setActiveView('all')}><span>▦</span> Research canvas <small>{nodes.length}</small></button>
        <button className={`nav-item ${activeView === 'papers' ? 'active' : ''}`} onClick={() => setActiveView('papers')}><span>▤</span> Papers <small>{counts.papers}</small></button>
        <button className={`nav-item ${activeView === 'questions' ? 'active' : ''}`} onClick={() => setActiveView('questions')}><span>✦</span> Questions & answers <small>{counts.questions}</small></button>
        <button className={`nav-item ${activeView === 'experiments' ? 'active' : ''}`} onClick={() => setActiveView('experiments')}><span>⌁</span> Experiments <small>{counts.experiments}</small></button>
        <div className="sidebar-bottom"><div className="connection-indicator"><i /> Backend connection<span>Online</span></div><p>ResearchGraph · Prototype</p></div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div><div className="breadcrumb">Workspace <span>/</span> <strong>Research canvas</strong></div><h1>Your research, connected.</h1><p>Explore papers, ask questions and turn findings into experiments.</p></div>
          <div className="topbar-actions"><div className="live-pill"><i /> Live workspace</div><button className="secondary-button" onClick={handleExport} disabled={busy}>↧ <span>Export</span></button></div>
        </header>

        <section className="action-panel">
          <div className="action-heading"><div><span className="eyebrow">GET STARTED</span><h2>Bring your research into the workspace</h2></div><span className="action-hint">Add a source or ask your first question</span></div>
          <div className="action-row">
            <div className="action-input-wrap"><span className="input-icon">↗</span><input value={url} onChange={(event) => setUrl(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && url.trim() && !busy && handleAddPaper()} placeholder="Paste an arXiv URL (e.g. https://arxiv.org/abs/1810.04805)" disabled={busy}/><button className="primary-button" onClick={handleAddPaper} disabled={busy || !url.trim()}>＋ Add paper</button></div>
            <div className="action-input-wrap question-input"><span className="input-icon">✦</span><input value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && question.trim() && !busy && handleAsk()} placeholder="Ask something about the research in this workspace…" disabled={busy}/><button className="secondary-button" onClick={handleAsk} disabled={busy || !question.trim()}>Ask agent ↗</button></div>
          </div>
          <div className="action-footer"><span className="status-dot" />{status}<button className="text-button" onClick={handleSuggestLinks} disabled={busy}>⌁ Suggest links</button><button className="text-button" style={{ marginLeft: 8 }} onClick={handleRunExperiment} disabled={busy}>＋ Propose experiment</button></div>
        </section>

        <section className="canvas-section">
          <div className="canvas-toolbar"><div><h2>Research canvas</h2><span>{visibleNodes.length} items <b>·</b> {visibleEdges.length} connections</span></div><div className="canvas-tools"><div className="search-box"><span>⌕</span><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Find in graph"/></div><button className="graph-action-button" title="Arrange nodes using their existing relationships" onClick={handleArrangeGraph} disabled={busy}>Arrange graph</button><button className="icon-button" title="Fit graph to canvas" onClick={handleFitGraph}>⛶</button><button className="icon-button" title="Show all research" onClick={() => { setActiveView('all'); setSearch(''); }}>↗</button></div></div>
          <div className="graph-legend"><span><i className="legend-dot paper"/> Papers</span><span><i className="legend-dot question"/> Questions & answers</span><span><i className="legend-dot experiment"/> Experiments</span><span><i className="legend-dot result"/> Results</span></div>
          <div className="graph-canvas">
            {visibleNodes.length === 0 ? <div className="empty-canvas"><div className="empty-icon">◇</div><h3>Your research graph starts here</h3><p>Add an arXiv paper or ask a question to create your first connected research nodes.</p></div> : <ReactFlow nodes={visibleNodes.map((node) => ({ ...node, selected: node.id === selectedId }))} edges={visibleEdges} nodeTypes={nodeTypes} onInit={(instance) => { flowInstance.current = instance; }} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange} onNodeClick={(_event, node) => setSelectedId(node.id)} onPaneClick={() => setSelectedId(null)} onNodeDragStop={handleNodeDragStop} fitView fitViewOptions={{ padding: 0.22, maxZoom: 1.15 }} minZoom={0.12} maxZoom={1.8} nodesDraggable nodesConnectable={false} proOptions={{ hideAttribution: true }}>
              <Background color="#263447" gap={24} size={1}/><Controls position="bottom-left" showInteractive={false}/><MiniMap position="bottom-right" pannable zoomable nodeColor={(node) => metaFor((node.data as ResearchNodeData).type).color} maskColor="rgba(7, 12, 20, 0.72)"/>
            </ReactFlow>}
          </div>
          <div className="canvas-caption">Tip: select any node to inspect its details. Drag nodes to organize your research map.</div>
        </section>
      </main>

      <aside className="right-sidebar">
        <section className="inspector-section"><div className="panel-heading"><div><span className="eyebrow">INSPECTOR</span><h2>{selected ? 'Selected item' : 'Research overview'}</h2></div><span className="panel-menu">•••</span></div>
          {selected ? <div className="selected-details"><div className="detail-type" style={{ color: metaFor(selected.type).color }}><span>{metaFor(selected.type).icon}</span>{metaFor(selected.type).label}</div><h3>{selected.title}</h3><p>{selected.summary || 'No additional summary is available for this item yet.'}</p>{selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer">Open source ↗</a>}{selected.type.toLowerCase() === 'answer' && <><div className="detail-divider"/><div className="connected-heading">EVIDENCE &amp; CITATIONS <span>{selected.citations?.length ?? 0}</span></div>{selected.citations && selected.citations.length > 0 ? <div style={{ display: 'grid', gap: 12, marginTop: 12 }}>{selected.citations.map((citation: ApiCitation) => { const sourceNode = apiNodes[citation.source_node_id]; return <article key={`${citation.source_node_id}-${citation.chunk_index}`} style={{ padding: 12, border: '1px solid #2b3a4e', borderRadius: 10, background: '#111b29' }}><div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, marginBottom: 6 }}><strong style={{ color: '#50d6bd' }}>[{citation.reference}] {citation.source_title}</strong><span style={{ color: '#9aa9bc', fontSize: 11, whiteSpace: 'nowrap' }}>Page {citation.page_number ?? 'N/A'}</span></div><div style={{ color: '#9aa9bc', fontSize: 11, marginBottom: 8 }}>Similarity: {(citation.similarity * 100).toFixed(2)}%</div><p style={{ margin: 0, fontSize: 12, lineHeight: 1.6, color: '#d5deea' }}>{citation.text}</p>{sourceNode?.source_url && <a href={sourceNode.source_url} target="_blank" rel="noreferrer" style={{ display: 'inline-block', marginTop: 8, fontSize: 12 }}>Open paper ↗</a>}</article>; })}</div> : <p className="muted">No saved citations are available for this answer.</p>}</>}{selectedConnections.length > 0 && <><div className="detail-divider"/><div className="connected-heading">CONNECTED RESEARCH <span>{selectedConnections.length}</span></div><div className="connected-list">{selectedConnections.map(({ node, relation }) => <button className="connected-item" key={node.id} onClick={() => setSelectedId(node.id)}><span className="connected-dot" style={{ background: metaFor(node.type).color }}/><span className="connected-copy"><strong>{node.title}</strong><small>{relation} · {metaFor(node.type).label}</small></span><span className="connected-arrow">↗</span></button>)}</div></>}{suggestedLinks.length > 0 && <><div className="detail-divider"/><div className="connected-heading">SUGGESTED LINKS <span>{suggestedLinks.length}</span></div><div style={{ display: 'grid', gap: 12, marginTop: 12 }}>{suggestedLinks.map(({ edge, other }) => <article key={edge.id} style={{ padding: 12, border: '1px dashed #f5b342', borderRadius: 10, background: '#111b29' }}><strong style={{ color: '#f5b342', fontSize: 12 }}>{other.title}</strong><div style={{ color: '#9aa9bc', fontSize: 11, margin: '4px 0 8px' }}>{edge.relation.replaceAll('_', ' ')}{edge.confidence != null ? ` · ${(edge.confidence * 100).toFixed(1)}% similar` : ''}</div>{edge.reason && <p style={{ margin: '0 0 10px', fontSize: 11, lineHeight: 1.6, color: '#d5deea' }}>{edge.reason}</p>}<div className="approval-actions"><button className="approve-button" disabled={busy} onClick={() => handleEdgeDecision(edge.id, 'accepted')}>Accept</button><button className="reject-button" disabled={busy} onClick={() => handleEdgeDecision(edge.id, 'rejected')}>Reject</button></div></article>)}</div></>}<div className="detail-divider"/><label htmlFor="learning-rate">What-if learning rate</label><input id="learning-rate" className="dark-input" type="number" min="0.0001" step="0.001" value={learningRate} onChange={(event) => setLearningRate(event.target.value)}/><button className="secondary-button full-button" disabled={busy || selected.type.toLowerCase() !== 'experiment'} onClick={() => handleWhatIf(selected.id)}>＋ Propose what-if run</button><button className="secondary-button full-button" disabled={busy || selected.type.toLowerCase() !== 'experiment'} onClick={() => handleCompare(selected.id)}>⇄ Compare successful runs</button></div> : <div className="overview-content"><p className="muted">A live snapshot of the research in this workspace.</p><div className="overview-stat"><span>Research papers</span><strong>{counts.papers}</strong></div><div className="overview-stat"><span>Questions & answers</span><strong>{counts.questions}</strong></div><div className="overview-stat"><span>Experiments & results</span><strong>{counts.experiments}</strong></div><p className="inspector-tip">Select a node on the canvas to see its summary, source and available actions here.</p></div>}
        </section>
        <section className="activity-section"><div className="panel-heading"><div><span className="eyebrow">AUTOMATION</span><h2>Agent activity</h2></div><span className="activity-count">{events.length} events</span></div><div className="agent-list">{recentEvents.length === 0 ? <div className="no-events">Agent activity will appear here as you work.</div> : recentEvents.map((event) => <article className="agent-event" key={event.id}><div className="event-top"><span className="agent-name">{event.agent_name}</span><span className={`event-status ${event.status}`}>{statusLabel(event.status)}</span></div><h3>{event.task}</h3><p>{event.purpose}</p>{event.evidence && <details><summary>View evidence</summary><p>{event.evidence}</p></details>}{event.status === 'awaiting_approval' && <div className="approval-actions"><button className="approve-button" disabled={busy} onClick={() => handleDecision(event.id, 'approve')}>Approve & run</button><button className="reject-button" disabled={busy} onClick={() => handleDecision(event.id, 'reject')}>Reject</button></div>}</article>)}</div></section>
        <div className="right-footer"><span className="status-dot"/> Agents refresh automatically</div>
      </aside>
    </div>
  );
}

export default App;
