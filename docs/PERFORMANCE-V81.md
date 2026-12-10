# V8.1 performance evidence

Measured on the same Windows workstation using local Chrome, loopback Studio and a 1440 × 960 viewport. Startup uses five fresh browser pages and ends when the Overview workspace heading is visible. Each API sample uses 15 sequential requests and reads the whole response. These are development measurements, with no network latency or production load simulation.

| Measurement | V8 baseline | V8.1 |
| --- | ---: | ---: |
| Initial JavaScript | 431.6 kB | 295.9 kB |
| Initial JavaScript, gzip equivalent | 137.0 kB | 93.7 kB |
| Median Overview readiness | 147 ms | 145 ms |
| Catalog response median | 10.9 ms | 2.3 ms |
| Engine endpoint median, warmed samples | 248.6 ms | 2.7 ms |

The initial JavaScript payload is about **31% smaller**. Media and editor code add about 20.5 kB when requested. Gzip figures compare build payloads and do not imply the local HTTP response uses gzip. The startup change is small compared with the variation between five runs.

The engine median benefits from cached checks. A separate V8.1 cold full-machine probe took 1.89 s. The startup and render forms avoid that full probe. The job-history response grew from about 10.6 kB to 41.4 kB between runs as the local verification projects accumulated, so its request timings are not a controlled comparison. SSE no longer rereads SQLite while idle. Asset and job lists bound the number of initially mounted rows to 40 and 25 respectively. Both still read the matching record set.

## Actual render samples

In a local synthetic verification run, the captioned timeline took 1.45 s from worker start to completion. The single-second procedural motion render took 7.64 s with the Windows SVG rasterization fallback. Waiting time across the completed jobs was 3–16 ms under the sequential test load. A running motion render was cancelled and a deliberately invalid audio job was retried. These are observed operation times, with no cross-build encoding speedup claimed. Encoder settings and output fidelity checks are preserved.

## Reproduce

Build the frontend and start Studio. Run `node studio-web/benchmark.mjs`. Set `STUDIO_BROWSER=chrome` to use installed Chrome. For real media verification and screenshots, use the [Playwright workflow](../README.md#verify).

Memory under long sessions, sustained queue load, codec throughput across hardware, and screen-reader behavior were outside this benchmark. Use those measurements before choosing heavier virtualization, parallel encoding or a renderer rewrite.
