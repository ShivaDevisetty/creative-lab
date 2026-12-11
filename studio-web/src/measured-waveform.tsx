import { useEffect, useRef } from 'react';
import WaveSurfer from 'wavesurfer.js';
import Regions from 'wavesurfer.js/dist/plugins/regions.js';

export function MeasuredWaveform({ start, duration, peaks, onTrim, onSeek }: {
  start: number; duration: number; peaks: number[]; onTrim: (start: number, length: number) => void; onSeek: (at: number) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const actions = useRef({ onTrim, onSeek });
  useEffect(() => { actions.current = { onTrim, onSeek }; }, [onTrim, onSeek]);
  useEffect(() => {
    if (!host.current || !peaks.length) return;
    const colors = getComputedStyle(host.current);
    const regions = Regions.create();
    const wave = WaveSurfer.create({
      container: host.current, peaks: [peaks], duration, height: 92,
      waveColor: colors.getPropertyValue('--accent').trim(), progressColor: colors.getPropertyValue('--primary').trim(),
      normalize: true, hideScrollbar: true, plugins: [regions],
    });
    const unsub = [
      wave.on('ready', () => {
        if (duration >= .1) regions.addRegion({ start: 0, end: duration, minLength: .1, drag: false, resize: true,
          color: colors.getPropertyValue('--selected').trim() + '70' });
      }),
      wave.on('interaction', time => actions.current.onSeek(start + time)),
      regions.on('region-updated', region => actions.current.onTrim(start + region.start, region.end - region.start)),
    ];
    return () => { unsub.forEach(cleanup => cleanup()); wave.destroy(); };
  }, [start, duration, peaks]);
  return <div className="stack compact">
    <div ref={host} role="img" aria-label="Measured audio waveform" className="v9-waveform" />
    <small className="muted">Select a point to seek in the source audio. Drag the region edges or use the start and length fields.</small>
  </div>;
}
