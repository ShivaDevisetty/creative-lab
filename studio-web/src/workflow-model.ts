export interface WorkflowGraphNode {
  id: string;
  operation: 'analyze' | 'waveform' | 'text';
  depends_on: string[];
  config: Record<string, string>;
  position?: { x: number; y: number } | null;
}

export function canLink(nodes: WorkflowGraphNode[], source: string, target: string) {
  const seen = new Set<string>();
  function reachesTarget(id: string): boolean {
    if (id === target) return true;
    if (seen.has(id)) return false;
    seen.add(id);
    return nodes.find(node => node.id === id)?.depends_on.some(reachesTarget) ?? false;
  }
  return !reachesTarget(source);
}
