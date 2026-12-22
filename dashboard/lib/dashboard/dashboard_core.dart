part of 'dashboard.dart';

// 상태 필드, 공통 헬퍼, 공통 UI 조각, 초기화와 정리.
mixin _DashboardCore on State<Dashboard> {
  List<List<int>> _maskRegions = [];
  final _package = TextEditingController();
  final _steps = TextEditingController(text: '10');
  final _build = TextEditingController();
  final _goal = TextEditingController();
  final _project = TextEditingController();
  final _historySearch = TextEditingController();
  final _zoomController = TransformationController();
  late final http.Client _client;
  final Set<String> _selectedDevices = {};
  final Map<String, String> _verifiedPackages = {};
  List<String> _devices = [];
  List<Map<String, dynamic>> _runs = [];
  Map<String, dynamic> _report = {'status': 'idle', 'events': []};
  Map<String, dynamic> _gemini = {};
  Timer? _timer;
  Timer? _clickPreviewTimer;
  Object? _clickPreviewRun;
  String? _runId, _error, _connectionError, _startingAvdName;
  VoidCallback? _retryAction;
  bool _hydrated = false;
  String _mode = 'gemini',
      _persona = 'curious',
      _scenario = 'general',
      _profile = 'normal',
      _quality = 'fast';
  bool _connected = false,
      _polling = false,
      _retryingConnection = false,
      _submitting = false,
      _showSettings = false,
      _promptedOnboarding = false;
  bool? _geminiVerified;
  String? _geminiStatusMessage;
  bool _geminiTesting = false;
  int _page = 0;
  int _compactPane = 0;
  double _workspaceFraction = 0.60;
  String _eventFilter = 'all';
  Object? _replayMarker;
  String _historyFilter = 'all';
  int? _selectedEvent;
  bool _before = false;
  bool _split = false;
  bool _geminiConsent = false;
  bool _modeChosen = false;

  List<Map<String, dynamic>> get events =>
      List<Map<String, dynamic>>.from(_report['events'] as List? ?? []);
  List<Map<String, dynamic>> get steps =>
      events.where((e) => e['type'] == 'step').toList();
  List<Map<String, dynamic>> get reviews =>
      events.where((e) => e['type'] == 'review').toList();
  List<Map<String, dynamic>> get findings =>
      events.where((e) => e['type'] == 'finding').toList();
  bool get running => _report['status'] == 'running';
  String get _packageName => _package.text.trim();
  bool get _packageVerified =>
      _selectedDevices.isNotEmpty &&
      _packageName.isNotEmpty &&
      _selectedDevices.every(
        (serial) => _verifiedPackages[serial] == _packageName,
      );
  Map<String, dynamic> get config =>
      Map<String, dynamic>.from(_report['config'] as Map? ?? {});
  Map<String, dynamic> get checkpoints =>
      Map<String, dynamic>.from(_report['checkpoints'] as Map? ?? {});
  Set<String> get completed => {
    for (final review in reviews)
      ...List<String>.from(review['completed_checks'] as List? ?? []),
  };
  int get elapsedMs {
    final measured = _report['duration_ms'];
    if (measured is num) return measured.round();
    final start = DateTime.tryParse(_report['started_at']?.toString() ?? '');
    return running && start != null
        ? DateTime.now().difference(start).inMilliseconds
        : 0;
  }

  int get actionLimit => (config['max_steps'] as num?)?.toInt() ?? 10;
  int get remainingEstimate => estimateRemainingMs(
    elapsedMs: elapsedMs,
    completedSteps: steps.length,
    actionLimit: actionLimit,
  );
  String seconds(num? ms) =>
      ms == null ? '—' : '${(ms / 1000).toStringAsFixed(1)}초';
  String shortId(Object? id) {
    final value = id?.toString() ?? '—';
    return value.length > 8 ? value.substring(0, 8) : value;
  }

  String statusText(Object? status) => switch (status) {
    'running' => '테스트 중',
    'completed' => '완료',
    'failed' => '실패',
    'stopped' => '중지',
    'inconclusive' => '재현 불가',
    'interrupted' => '중단됨',
    _ => '대기',
  };
  Uri uri(String path) => Uri.base.resolve(path);

  Future<Map<String, dynamic>> request(
    String path, {
    Map<String, dynamic>? body,
    Duration timeout = const Duration(seconds: 40),
  }) async {
    final response =
        await (body == null
                ? _client.get(uri(path))
                : _client.post(
                    uri(path),
                    headers: {'Content-Type': 'application/json'},
                    body: jsonEncode(body),
                  ))
            .timeout(timeout);
    return _decodeResponse(response);
  }

  Future<Map<String, dynamic>> upload(
    String path, {
    required List<int> bytes,
    required String contentType,
    Duration timeout = const Duration(seconds: 60),
  }) async {
    final response = await _client
        .post(uri(path), headers: {'Content-Type': contentType}, body: bytes)
        .timeout(timeout);
    return _decodeResponse(response);
  }

  Map<String, dynamic> _decodeResponse(http.Response response) {
    Object? decoded;
    try {
      decoded = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      if (response.statusCode >= 400) {
        throw ApiException(
          apiErrorMessage(response.statusCode, null),
          statusCode: response.statusCode,
        );
      }
      throw const ApiException(responseErrorMessage);
    }
    if (decoded is! Map) {
      if (response.statusCode >= 400) {
        throw ApiException(
          apiErrorMessage(response.statusCode, null),
          statusCode: response.statusCode,
        );
      }
      throw const ApiException(responseErrorMessage);
    }
    final data = Map<String, dynamic>.from(decoded);
    if (response.statusCode >= 400) {
      throw ApiException(
        apiErrorMessage(response.statusCode, data['error']),
        statusCode: response.statusCode,
      );
    }
    return data;
  }

  void _setActionError(Object error, {VoidCallback? retry}) {
    if (!mounted) return;
    setState(() {
      _error = userErrorMessage(error);
      _retryAction = retry;
    });
  }

  void _clearActionError() {
    if (!mounted || (_error == null && _retryAction == null)) return;
    setState(() {
      _error = null;
      _retryAction = null;
    });
  }

  void _retryLastAction() {
    final action = _retryAction;
    if (action == null) return;
    setState(() {
      _error = null;
      _retryAction = null;
    });
    action();
  }

  void _showErrorSnackBar(Object error, {VoidCallback? retry}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(userErrorMessage(error)),
        action: retry == null
            ? null
            : SnackBarAction(label: '다시 시도', onPressed: retry),
      ),
    );
  }

  @override
  void initState() {
    super.initState();
    _client = widget.client ?? http.Client();
    final setup = Uri.base.queryParameters;
    if (setup['package']?.isNotEmpty == true) {
      _package.text = setup['package']!;
      _hydrated = true;
    }
    if (setup['serial']?.isNotEmpty == true) {
      _selectedDevices.add(setup['serial']!);
    }
    if (setup['mode'] == 'local' || setup['mode'] == 'gemini') {
      _mode = setup['mode']!;
      _modeChosen = true;
    }
    final setupSerial = setup['serial'];
    final setupPackage = setup['package'];
    if (setupSerial?.isNotEmpty == true && setupPackage?.isNotEmpty == true) {
      _verifySetupPackage(setupSerial!, setupPackage!);
    }
    refreshDevices(reportError: false);
    poll();
    _timer = Timer.periodic(const Duration(milliseconds: 500), (timer) {
      if (running || timer.tick % 4 == 0) poll();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _clickPreviewTimer?.cancel();
    _client.close();
    _package.dispose();
    _steps.dispose();
    _build.dispose();
    _goal.dispose();
    _project.dispose();
    _historySearch.dispose();
    _zoomController.dispose();
    super.dispose();
  }

  String actionLabel(Object? kind) => switch (kind) {
    'tap' => '탭',
    'double_tap' => '두 번 탭',
    'scroll' => '아래로 스크롤',
    'scroll_up' => '위로 스크롤',
    'search' => '검색 입력',
    'back' => '뒤로가기',
    'stop' => '중지',
    _ => kind?.toString() ?? '행동',
  };

  String actionTarget(Map<String, dynamic> step) {
    final target = step['target'];
    if (const {'back', 'scroll', 'scroll_up'}.contains(step['kind'])) return '';
    if (target is Map && target['label'] is String) {
      final label = (target['label'] as String).replaceAll('\n', ' ').trim();
      if (label.isNotEmpty && label != 'ScrollView') return label;
    }
    return '';
  }

  String actionTitle(Map<String, dynamic> step) {
    final target = actionTarget(step);
    return '${step['number']}. ${actionLabel(step['kind'])}${target.isEmpty ? '' : ' · $target'}';
  }

  IconData actionIcon(Object? kind) => switch (kind) {
    'scroll' || 'scroll_up' => Icons.swap_vert,
    'search' => Icons.search,
    'back' => Icons.arrow_back,
    'stop' => Icons.stop,
    _ => Icons.touch_app_outlined,
  };

  String groupTitle(Object key, List<int> indices) {
    final step = steps.where((item) => item['number'] == key).firstOrNull;
    if (step != null) return actionTitle(step);
    if (key == 0) return '시작 화면';
    final finding = indices
        .map((index) => events[index])
        .where((item) => item['type'] == 'finding')
        .firstOrNull;
    if (finding != null) return finding['title']?.toString() ?? '발견된 결함';
    return '$key번 행동 후';
  }

  String groupSubtitle(List<int> indices) {
    final review = indices
        .map((index) => events[index])
        .where((item) => item['type'] == 'review')
        .lastOrNull;
    if (review != null) {
      return 'AI 판단 · ${review['outcome'] ?? review['message'] ?? '결과 확인'}';
    }
    return '기록을 열어 자세히 보기';
  }

  void navigate(int page) => setState(() {
    _page = page;
    if (page == 0 || page == 3) {
      _eventFilter = page == 3 ? 'findings' : 'all';
      _compactPane = page == 3 ? 1 : 0;
      if (page == 3) {
        final lastFinding = events.lastIndexWhere(
          (event) => event['type'] == 'finding',
        );
        _selectedEvent = lastFinding >= 0 ? lastFinding : null;
        _before = false;
        _split = false;
        _zoomController.value = Matrix4.identity();
      }
    }
  });

  void openReport(Map<String, dynamic> report) {
    _runId = report['id'] as String;
    _report = report;
    _page = 0;
    _compactPane = 0;
    _eventFilter = 'all';
    _selectedEvent = null;
    _before = false;
    _split = false;
  }

  Widget _brandMark({double size = 28}) {
    final p = GhostPalette.of(context);
    return Image.asset(
      'assets/brand/ghost.png',
      width: size,
      height: size,
      fit: BoxFit.contain,
      color: p.ink,
      colorBlendMode: BlendMode.srcIn,
    );
  }

  Widget _statusPill(String text, Color color, {IconData? icon}) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(6),
      border: Border.all(color: color.withValues(alpha: 0.3)),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (icon != null) ...[
          Icon(icon, size: 12, color: color),
          const SizedBox(width: 4),
        ] else ...[
          Container(
            width: 6,
            height: 6,
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
          const SizedBox(width: 5),
        ],
        Text(
          text,
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w700,
            color: color,
          ),
        ),
      ],
    ),
  );

  Widget _metaTag(String text, {bool mono = false}) {
    final p = GhostPalette.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
      decoration: BoxDecoration(
        color: p.screenSurface,
        borderRadius: BorderRadius.circular(5),
        border: Border.all(color: p.line),
      ),
      child: Text(
        text,
        style: TextStyle(
          fontSize: 12,
          color: p.muted,
          fontFamily: mono ? 'monospace' : null,
        ),
      ),
    );
  }

  Widget metric(String label, String value, {Color? color}) {
    final p = GhostPalette.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 12, color: p.muted)),
        const SizedBox(height: 2),
        Text(
          value,
          style: TextStyle(
            fontSize: 17,
            fontWeight: FontWeight.w700,
            fontFeatures: const [FontFeature.tabularFigures()],
            color: color ?? p.ink,
          ),
        ),
      ],
    );
  }

  Widget panel({required Widget child, Color? color}) {
    final p = GhostPalette.of(context);
    return Material(
      color: color ?? p.surface,
      shape: RoundedRectangleBorder(
        side: BorderSide(color: p.line),
        borderRadius: BorderRadius.circular(12),
      ),
      clipBehavior: Clip.antiAlias,
      child: Padding(padding: const EdgeInsets.all(16), child: child),
    );
  }

  Widget emptyState({
    required IconData icon,
    required String title,
    String? message,
    String? actionLabel,
    VoidCallback? onAction,
  }) {
    final p = GhostPalette.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 28, horizontal: 12),
      child: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 28, color: p.muted),
            const SizedBox(height: 10),
            Text(
              keepAll(title),
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w600,
                color: p.ink,
              ),
            ),
            if (message != null) ...[
              const SizedBox(height: 4),
              Text(
                keepAll(message),
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 13, color: p.muted),
              ),
            ],
            if (actionLabel != null && onAction != null) ...[
              const SizedBox(height: 12),
              OutlinedButton(onPressed: onAction, child: Text(actionLabel)),
            ],
          ],
        ),
      ),
    );
  }

  Widget dropdown(
    String title,
    String value,
    Map<String, String> options,
    ValueChanged<String> set, {
    double bottom = 16,
  }) => Padding(
    padding: EdgeInsets.only(bottom: bottom),
    child: DropdownButtonFormField<String>(
      key: ValueKey('$title/$value'),
      initialValue: value,
      isExpanded: true,
      decoration: InputDecoration(labelText: title),
      items: options.entries
          .map(
            (e) => DropdownMenuItem(
              value: e.key,
              child: Text(e.value, overflow: TextOverflow.ellipsis),
            ),
          )
          .toList(),
      onChanged: _submitting
          ? null
          : (value) {
              if (value != null) setState(() => set(value));
            },
    ),
  );

  Widget modeCapability(String mode, String title, {required bool selected}) {
    final p = GhostPalette.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Text.rich(
        TextSpan(
          children: [
            TextSpan(
              text: '$title · ',
              style: TextStyle(
                fontWeight: FontWeight.w700,
                color: selected ? p.ink : p.muted,
              ),
            ),
            TextSpan(
              text: _modeCapabilities[mode],
              style: TextStyle(color: selected ? p.ink : p.muted),
            ),
          ],
        ),
        style: const TextStyle(fontSize: 13, height: 1.45),
      ),
    );
  }

  Widget info(String label, String value) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(
            color: GhostPalette.of(context).muted,
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
        const SizedBox(height: 3),
        Text(keepAll(value), maxLines: 4, overflow: TextOverflow.ellipsis),
      ],
    ),
  );

  // 다른 part의 mixin이 구현하는 메서드.
  Future<bool> refreshDevices({bool reportError = true});
  Future<void> _verifySetupPackage(String serial, String package);
  Future<void> poll();
  Future<void> retryConnection();
  Future<void> start();
  Future<void> stop();
  Future<void> replay({int? findingIndex});
  Future<void> copyIssue(int index);
  Future<void> chooseComparison();
  Future<void> changeBaseline();
  String get _geminiLabel;
  Future<bool> _testGeminiConnection({
    void Function(void Function())? dialogSetState,
    BuildContext? dialogContext,
  });
  Future<bool> _confirmGemini();
  Future<void> showGeminiDialog();
  Future<void> showDeviceSetupDialog();
  Future<void> showPrivacyPreview();
  Widget metrics();
  Widget settings();
  Widget settingsActions();
  Widget history();
  Widget workspace();
  Widget inspector();
}
