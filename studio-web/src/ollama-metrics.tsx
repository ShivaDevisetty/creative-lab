export interface Metrics {
  seconds: number; tokens?: number; prompt_tokens?: number; tokens_per_second?: number | null; load_seconds?: number;
  context?: number; limit?: number; attempts?: number; thinking?: boolean | null; done_reason?: string;
  model_vram_bytes?: number | null; model_size_bytes?: number | null; gpu_free_mib_before?: number | null;
}
export function InferenceMetrics({ data }: { data: Metrics }) {
  const gpu = data.model_vram_bytes != null && !!data.model_size_bytes
    ? Math.round(data.model_vram_bytes / data.model_size_bytes * 100) + '% GPU' : '';
  return <p className="muted inference-metrics">
    {[data.seconds.toFixed(1) + 's elapsed', data.tokens != null ? data.tokens + ' generated tokens' : '',
      data.tokens_per_second != null ? data.tokens_per_second.toFixed(1) + ' tokens/s' : '', gpu,
      data.done_reason && 'Completion: ' + data.done_reason].filter(Boolean).join(' · ')}
  </p>;
}
