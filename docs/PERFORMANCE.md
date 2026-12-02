# Performance Measurement

This document intentionally contains no measured performance claims. Fill values after reproducing the measurements below on the target machine/deployment.

## Chrome Performance tab

1. Open the app in Chrome DevTools.
2. Start a Performance recording before submitting an analysis.
3. Submit an Atlanta-to-Chicago-style trip and stop recording after routes and heatmap settle.
4. Record measured values for route response, heatmap response, and initial route-map rendering.

## React Profiler

1. Open React Developer Tools.
2. Start a Profiler recording.
3. Change the heatmap slider across several hours without submitting a trip.
4. Verify route line and checkpoint components do not commit; the canvas heatmap is the expected update surface.

## Backlog metrics to fill

- Desktop map initial render:
- Mobile map initial render:
- Analyze response p50/p95:
- Heatmap response p50/p95:
- Slider frame update time:
- Route/checkpoint commit count while scrubbing:
- Browser memory growth while scrubbing:
