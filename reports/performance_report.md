# Camera pipeline performance report

On 2 December 2026, I recorded **16.61 seconds** of the requested **600-second** benchmark with two H.264 RTSP streams.

I ran on Linux x86-64 with an Intel Core i7-1165G7, 8 logical CPUs, and 23.2 GiB of RAM visible to the system. FFmpeg decoded both streams on CPU. YOLOv8n used a 640-pixel input and CPU batches of up to two. Each camera sampled every fifth frame into a two-frame queue.

## Throughput and Kafka latency

| Camera | RTSP source | Processed FPS | Detection ACKs | Median (ms) | P95 (ms) |
|---|---|---:|---:|---:|---:|
| `camera_001` | 1280 × 720 at 29.97 FPS | 1.32 | 22 | 1,156.7 | 2,387.6 |
| `camera_002` | 1920 × 1080 at 30 FPS | 1.26 | 21 | 1,185.9 | 1,469.9 |
| **Combined** | **2 streams** | **2.59** | **43** | **1,157.1** | **2,317.9** |

Processed FPS includes camera startup. Latency runs from decoded-frame ingress to the successful Kafka delivery callback. Kafka acknowledged one detection message for each processed frame.

## Resource use

| Resource | Mean of two samples |
|---|---:|
| System CPU | 53.95% |
| Pipeline CPU | 161.3% |
| System RAM in use | 6.28 GiB |
| Pipeline RSS | 421.6 MiB |
| Child process RSS | 136.8 MiB |
| GPU utilization and memory | Unavailable in this CPU run |

One sample was taken during startup. For pipeline CPU, 100% represents one fully used logical CPU.

## What limited throughput

Both cameras reported `degraded`, and the pipeline counted 132 of 175 sampled frames as dropped. The drop counter includes queue cleanup. Median batch inference took 444.5 ms, which suggests CPU inference was struggling to keep up with the sampled frames. The full ten-minute run is still needed to measure sustained throughput. [Benchmark summary](../outputs/benchmarks/cpu-2/summary.json) · [Raw event log](../outputs/benchmarks/cpu-2/raw.jsonl)
