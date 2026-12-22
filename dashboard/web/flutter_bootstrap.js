{{flutter_js}}
{{flutter_build_config}}

_flutter.loader.load({
  config: {
    // WKWebView can stall when presenting CanvasKit's initial WebGL frame.
    canvasKitForceCpuOnly: window.ghostUserNativeDashboard === true,
  },
  serviceWorkerSettings: {
    serviceWorkerVersion: {{flutter_service_worker_version}},
  },
});
