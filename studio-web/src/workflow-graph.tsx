import { Background, Controls, Position, ReactFlow, type Connection, type Node, type Edge } from '@xyflow/react';
import '@xyflow/react/style.css';
import { useState } from 'react';
import { canLink, type WorkflowGraphNode } from './workflow-model';

const labels = { analyze: 'Reference analysis', waveform: 'Audio waveform', text: 'Local text' };
const clamp = (value: number) => Math.min(10000, Math.max(-10000, Math.round(value)));

export function WorkflowGraph({ nodes, change }: { nodes: WorkflowGraphNode[]; change: (value: WorkflowGraphNode[]) => void }) {
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});

  function connect(connection: Connection) {
    if (!connection.source || !connection.target || !canLink(nodes, connection.source, connection.target)) return;
    change(nodes.map(node => node.id === connection.target
      ? { ...node, depends_on: [...new Set([...node.depends_on, connection.source])] }
      : node));
  }

  const chart: Node[] = nodes.map((node, index) => ({
    id: node.id,
    position: positions[node.id] || node.position || { x: (index % 4) * 195, y: Math.floor(index / 4) * 100 },
    data: { label: labels[node.operation] + ' · ' + node.id },
    sourcePosition: Position.Right,
    targetPosition: Position.Left,
    className: 'workflow-node',
  }));
  const edges: Edge[] = nodes.flatMap(node => node.depends_on.map(source => ({
    id: source + ':' + node.id, source, target: node.id, type: 'smoothstep',
  })));
  return <section className="panel stack compact"><h2>Workflow graph</h2>
    <p className="muted">Drag between step handles to set run order, or use the dependency checkboxes below.</p>
    <div className="workflow-graph">
      <ReactFlow nodes={chart} edges={edges} onConnect={connect} nodesFocusable={false} nodesConnectable fitView
        onNodeDrag={(_, node) => setPositions({ [node.id]: node.position })}
        onNodeDragStop={(_, node) => {
          setPositions({});
          change(nodes.map(row => row.id === node.id
            ? { ...row, position: { x: clamp(node.position.x), y: clamp(node.position.y) } }
            : row));
        }}
        isValidConnection={connection => Boolean(connection.source && connection.target && canLink(nodes, connection.source, connection.target))}
        onEdgesDelete={removed => change(nodes.map(node => ({ ...node, depends_on: node.depends_on.filter(source =>
          !removed.some(edge => edge.target === node.id && edge.source === source)) })))}>
        <Background />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  </section>;
}
