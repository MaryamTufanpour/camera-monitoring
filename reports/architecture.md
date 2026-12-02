# Architecture and decisions

## Data flow
```mermaid
flowchart LR
  MP4[Local sample clips] --> FF[FFmpeg loop publishers]
  FF --> MTX[MediaMTX RTSP]
  MTX --> R[Per-camera FFprobe and FFmpeg]
  R --> S[Decode and sample]
  S --> Q[Bounded queues]
  Q --> B[Fair batch scheduler]
  B --> Y[Shared YOLOv8n]
  Y --> T[Per-camera IoU tracking]
  T --> F[Meaningful JPEG decision]
  F --> FS[Local frames]
  F --> J[JSON metadata]
  FS --> J
  J --> K[Kafka detections]
  R --> H[Kafka camera-status]
```

## Sequence of one frame
```mermaid
sequenceDiagram
  participant C as Camera reader
  participant Q as Queue
  participant P as Pipeline
  participant D as Detector
  participant T as Tracker
  participant S as Storage
  participant K as Kafka
  C->>Q: Sampled BGR frame, ingress timestamp
  P->>Q: Poll fairly, with batch deadline
  P->>D: List of frames
  D-->>P: Ordered detections in original coordinates
  P->>T: Filtered detections for one camera
  T-->>P: Tracking IDs
  opt Meaningful frame
    P->>S: Save JPEG
    S-->>P: Logical frame reference
  end
  P->>K: JSON keyed by camera ID
  K-->>P: Delivery callback and ACK latency
```

## Camera status
```mermaid
stateDiagram-v2
  [*] --> offline
  offline --> online: First valid decoded frame
  online --> degraded: Queue overflow
  degraded --> online: No recent queue overflow
  online --> offline: Read or connection failure
  degraded --> offline: Read or connection failure
  offline --> offline: Retry after delay
  online --> offline: Stop
  degraded --> offline: Stop
```

## Meaningful frame selection
```mermaid
flowchart TD
  A[Inference output] --> B[Per-camera class and confidence filter]
  B --> C[Update per-camera tracker]
  C --> D{At least one detection?}
  D -->|No| E[frame_ref null]
  D -->|Yes| F[Write JPEG atomically]
  F --> G{Write success?}
  G -->|Yes| H[frame_ref local logical key]
  G -->|No| I[frame_ref null and storage_error]
  E --> J[Publish JSON]
  H --> J
  I --> J
```

## Multi-camera batching and tracking
```mermaid
flowchart LR
  Q1[Camera 1 queue] --> B[Round-robin deadline batch]
  Q2[Camera 2 queue] --> B
  Q3[Camera 3 queue] --> B
  Q4[Camera 4 queue] --> B
  B --> M[One model instance]
  M --> D[Zip results to input frames]
  D --> T1[Tracker camera 1]
  D --> T2[Tracker camera 2]
  D --> T3[Tracker camera 3]
  D --> T4[Tracker camera 4]
```

## Data/storage model (not a database)
```mermaid
flowchart TD
  C[Camera ID] --> D[Detection JSON: frame ID, model, results, status]
  C --> H[Status JSON: timestamp, state, reason]
  D --> R[Optional logical frame_ref]
  R --> F[Filesystem: frames/camera/date/frame.jpg]
  D --> K[Kafka detections retention 30 days]
  H --> L[Kafka camera-status retention 30 days]
```
