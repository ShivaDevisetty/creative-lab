# V9 performance

## Workspace redesign

Five local Chrome samples on the verification workstation took 225, 156, 127, 118, and 132 ms to reach the redesigned Overview workspace card, with a median of 132 ms. This landmark differs from the original Overview heading below. The initial JavaScript is 317.94 kB (100.83 kB gzip equivalent), while Settings loads on demand as a separate 11.46 kB chunk. The shell uses the supplied 128 px raster logo for small placements.

Median project-list fetch and read was 21.5 ms on the local database used for the benchmark. The redesigned listing reads filesystem timestamps to show recent activity. Catalog, jobs, and engine medians were 2.9, 8.3, and 4.3 ms respectively. These were local development measurements with existing history and no network latency.

## Original V9 measurements

Measured December 10, 2026 with the existing Chrome benchmark, five fresh pages at a 1440 × 960 viewport and consecutive local API fetches. V8.1 figures are from the saved Windows benchmark. Render measurements are worker elapsed time on synthetic assets.

| Measurement | V8.1 | V9 |
| --- | ---: | ---: |
| Initial JavaScript | 295.9 kB | 298.05 kB |
| Initial JavaScript, gzip equivalent | 93.7 kB | 94.22 kB |
| Median time to Overview heading | 145 ms | 140 ms |
| Median catalog fetch and read | 2.3 ms | 2.5 ms |
| Median engine fetch and read | 2.7 ms | 2.6 ms |

The five V9 startup samples were 144, 140, 127, 125 and 146 ms. V9 loads studio code in a separate 30.71 kB chunk on demand. Gzip sizes are calculated locally. The cold engine request took 1.92 s, and returning to a cached result is faster. The benchmark's job response size depends on local history.

| V9 job | Worker time |
| --- | ---: |
| Graphic PNG | 1.05 s |
| Two-second reference analysis | 0.48 s |
| Seeded cue WAV | 0.40 s |
| Selected range of 30 frames | 1.71 s |
| Full vertical reel with captions and audio | 1.51 s |
| Editable delivery ZIP | 0.56 s |

The range renderer builds the shared filtered composition before trimming. This approach preserves timing and has a similar pipeline cost to the full export. Sustained queue load, GPU inference throughput, long-session memory and hardware comparisons were outside this run.

To reproduce, start the local app after a production build and run `node studio-web/benchmark.mjs`. Set `STUDIO_BROWSER=chrome` to use installed Chrome. See [verification](verification.md) and the [V8.1 baseline](../PERFORMANCE-V81.md).
