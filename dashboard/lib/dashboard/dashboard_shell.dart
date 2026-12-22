part of 'dashboard.dart';

// 1000px 이상은 넓은 레이아웃, 400px 미만은 상태 라벨을 숨기는 좁은 상단 바다.
const _wideBreakpoint = 1000.0;

// 화면 틀: 사이드바, 상단 바, 페이지 구성.
mixin _DashboardShell on _DashboardCore {
  Widget _regressionSummary() {
    final p = GhostPalette.of(context);
    final comparison = _report['regression'] as Map?;
    if (comparison == null) {
      final currentId = _report['regression_current_id'];
      return Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
        child: TextButton.icon(
          icon: const Icon(Icons.arrow_back),
          label: const Text('비교 대상 테스트로 돌아가기'),
          onPressed: () async {
            try {
              final data = await request('/api/state?id=$currentId');
              if (mounted) {
                setState(
                  () => openReport(
                    Map<String, dynamic>.from(data['report'] as Map),
                  ),
                );
              }
            } catch (error) {
              _showErrorSnackBar(error);
            }
          },
        ),
      );
    }
    final counts = comparison['counts'] as Map? ?? {};
    final hasBaseline = comparison['base_id'] != null;
    final warnings = comparison['warnings'] as List? ?? [];
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 9),
      decoration: BoxDecoration(
        color: p.surface,
        border: Border(bottom: BorderSide(color: p.line)),
      ),
      child: Wrap(
        spacing: 12,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          const Text('회귀 비교', style: TextStyle(fontWeight: FontWeight.w700)),
          if (hasBaseline) ...[
            Text(
              '${comparison['base']?['config']?['build_label'] ?? shortId(comparison['base_id'])} → ${config['build_label'] ?? shortId(_report['id'])}',
            ),
            _statusPill(
              '신규 ${counts['new'] ?? 0}',
              (counts['new'] ?? 0) > 0 ? p.suspectedDefect : p.muted,
            ),
            _statusPill('지속 ${counts['repeated'] ?? 0}', p.muted),
            _statusPill('미관찰 ${counts['not_observed'] ?? 0}', p.muted),
            _statusPill(
              '해결 확인 ${counts['resolved_verified'] ?? 0}',
              (counts['resolved_verified'] ?? 0) > 0 ? p.success : p.muted,
            ),
            _statusPill(
              '누락 체크 ${counts['lost_checks'] ?? 0}',
              (counts['lost_checks'] ?? 0) > 0 ? p.suspectedDefect : p.muted,
            ),
            TextButton(onPressed: chooseComparison, child: const Text('상세 비교')),
          ],
          if (warnings.isNotEmpty)
            Text(
              warnings.first.toString(),
              style: TextStyle(fontSize: 12, color: p.muted),
            ),
          TextButton(onPressed: changeBaseline, child: const Text('기준 변경')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final wide = constraints.maxWidth >= _wideBreakpoint;
          return Column(
            children: [
              Expanded(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (wide) navigationSidebar(),
                    Expanded(
                      child: Column(
                        children: [
                          topBar(width: constraints.maxWidth),
                          if (_connectionError != null) connectionBanner(),
                          Expanded(child: pageContent()),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              if (!wide)
                NavigationBar(
                  height: 64,
                  selectedIndex: _page,
                  onDestinationSelected: navigate,
                  destinations: [
                    for (final item in _navigation)
                      NavigationDestination(
                        icon: Icon(item.$1),
                        label: item.$2,
                      ),
                  ],
                ),
            ],
          );
        },
      ),
    ),
  );

  Widget navigationSidebar() {
    final p = GhostPalette.of(context);
    return Material(
      color: p.surface,
      child: Container(
        width: 210,
        decoration: BoxDecoration(
          border: Border(right: BorderSide(color: p.line)),
        ),
        padding: const EdgeInsets.fromLTRB(12, 14, 12, 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
              child: Row(
                children: [
                  _brandMark(size: 28),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'Ghost User',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        letterSpacing: -0.3,
                        color: p.ink,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),
            for (var i = 0; i < _navigation.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: InkWell(
                  borderRadius: BorderRadius.circular(7),
                  onTap: () => navigate(i),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 12,
                    ),
                    decoration: BoxDecoration(
                      color: _page == i
                          ? p.selectedSurface
                          : Colors.transparent,
                      borderRadius: BorderRadius.circular(7),
                    ),
                    child: Row(
                      children: [
                        Icon(
                          _navigation[i].$1,
                          size: 17,
                          color: _page == i ? p.ink : p.muted,
                        ),
                        const SizedBox(width: 9),
                        Text(
                          _navigation[i].$2,
                          style: TextStyle(
                            fontWeight: _page == i
                                ? FontWeight.w600
                                : FontWeight.w500,
                            fontSize: 14,
                            color: _page == i ? p.ink : p.muted,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Divider(),
            ),
            InkWell(
              borderRadius: BorderRadius.circular(7),
              onTap: showDeviceSetupDialog,
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 12,
                ),
                child: Row(
                  children: [
                    Icon(Icons.settings_outlined, size: 17, color: p.muted),
                    const SizedBox(width: 9),
                    Text(
                      '기기·앱 설정',
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w500,
                        color: p.muted,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const Spacer(),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: p.screenSurface,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: p.line),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        width: 7,
                        height: 7,
                        decoration: BoxDecoration(
                          color: _connected
                              ? p.success
                              : _connectionError != null
                              ? p.confirmedDefect
                              : p.muted,
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        _connected ? '엔진 연결됨' : '연결 끊김',
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: p.ink,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '연결된 기기 ${_devices.length}대',
                    style: TextStyle(color: p.muted, fontSize: 12),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget pageContent() => LayoutBuilder(
    builder: (context, bounds) {
      if (_page == 1) {
        return Column(
          children: [
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(18),
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 640),
                    child: settings(),
                  ),
                ),
              ),
            ),
            Container(
              color: GhostPalette.of(context).surface,
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 640),
                  child: settingsActions(),
                ),
              ),
            ),
          ],
        );
      }
      if (_page == 2) {
        return SingleChildScrollView(
          padding: const EdgeInsets.all(18),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 840),
              child: history(),
            ),
          ),
        );
      }
      final twoPanes = bounds.maxWidth >= 920;
      return Column(
        children: [
          metrics(),
          if (_report['regression'] is Map ||
              _report['regression_current_id'] != null)
            _regressionSummary(),
          if (!twoPanes)
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 0),
              child: SegmentedButton<int>(
                segments: const [
                  ButtonSegment(value: 0, label: Text('앱 화면')),
                  ButtonSegment(value: 1, label: Text('탐색 기록')),
                ],
                selected: {_compactPane},
                onSelectionChanged: (value) =>
                    setState(() => _compactPane = value.first),
              ),
            ),
          Expanded(
            child: Padding(
              padding: EdgeInsets.all(twoPanes ? 18 : 12),
              child: LayoutBuilder(
                builder: (context, bodyBounds) {
                  final body = twoPanes
                      ? Row(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Expanded(
                              flex: (_workspaceFraction * 100).round(),
                              child: workspace(),
                            ),
                            MouseRegion(
                              cursor: SystemMouseCursors.resizeColumn,
                              child: GestureDetector(
                                behavior: HitTestBehavior.opaque,
                                onHorizontalDragUpdate: (details) => setState(
                                  () => _workspaceFraction =
                                      (_workspaceFraction +
                                              details.delta.dx /
                                                  bodyBounds.maxWidth)
                                          .clamp(0.48, 0.68),
                                ),
                                child: SizedBox(
                                  width: 16,
                                  child: Center(
                                    child: Icon(
                                      Icons.drag_indicator,
                                      size: 16,
                                      color: GhostPalette.of(context).muted,
                                    ),
                                  ),
                                ),
                              ),
                            ),
                            Expanded(
                              flex: ((1 - _workspaceFraction) * 100).round(),
                              child: inspector(),
                            ),
                          ],
                        )
                      : _compactPane == 0
                      ? workspace()
                      : inspector();
                  if (bodyBounds.maxHeight >= 560) return body;
                  return SingleChildScrollView(
                    child: SizedBox(height: 560, child: body),
                  );
                },
              ),
            ),
          ),
        ],
      );
    },
  );

  Widget connectionBanner() {
    final p = GhostPalette.of(context);
    final message = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(Icons.cloud_off_outlined, size: 18, color: p.confirmedDefect),
            const SizedBox(width: 8),
            Text(
              '서버 연결이 끊겼습니다',
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w700,
                color: p.ink,
              ),
            ),
          ],
        ),
        const SizedBox(height: 3),
        Padding(
          padding: const EdgeInsets.only(left: 26),
          child: Text(
            _connectionError!,
            style: TextStyle(fontSize: 13, color: p.ink),
          ),
        ),
        const SizedBox(height: 2),
        Padding(
          padding: const EdgeInsets.only(left: 26),
          child: Text(
            _retryingConnection ? '다시 연결하는 중…' : '자동으로 다시 연결을 시도합니다.',
            style: TextStyle(fontSize: 12, color: p.muted),
          ),
        ),
      ],
    );
    final retryButton = OutlinedButton.icon(
      style: OutlinedButton.styleFrom(minimumSize: const Size(0, 44)),
      onPressed: _retryingConnection ? null : retryConnection,
      icon: const Icon(Icons.refresh, size: 16),
      label: Text(_retryingConnection ? '연결 중…' : '다시 연결'),
    );
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: p.confirmedDefect.withValues(alpha: 0.08),
        border: Border(
          bottom: BorderSide(color: p.confirmedDefect.withValues(alpha: 0.35)),
        ),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
      child: LayoutBuilder(
        builder: (context, constraints) => constraints.maxWidth < 620
            ? Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [message, const SizedBox(height: 8), retryButton],
              )
            : Row(
                children: [
                  Expanded(child: message),
                  const SizedBox(width: 12),
                  retryButton,
                ],
              ),
      ),
    );
  }

  // 상태별 (전체 라벨, 짧은 라벨, 아이콘, 색상)을 한 곳에서 정한다.
  (String, String, IconData, Color) _engineVisual(GhostPalette p) => _connected
      ? ('엔진 연결됨', '연결됨', Icons.cloud_done_outlined, p.success)
      : _connectionError != null
      ? ('엔진 연결 끊김', '연결 끊김', Icons.cloud_off_outlined, p.confirmedDefect)
      : ('엔진 연결 확인 중', '확인 중', Icons.cloud_outlined, p.muted);

  (String, String, IconData, Color) _geminiVisual(GhostPalette p) {
    if (_gemini['configured'] != true) {
      return ('Gemini 미설정', '미설정', Icons.auto_awesome_outlined, p.muted);
    }
    if (_geminiVerified == true) {
      return ('Gemini 연결됨', '연결됨', Icons.check_circle_outline, p.success);
    }
    if (_geminiVerified == false) {
      return ('Gemini 연결 실패', '연결 실패', Icons.error_outline, p.confirmedDefect);
    }
    return ('Gemini 키 확인 필요', '확인 필요', Icons.key_outlined, p.ink);
  }

  Widget _engineStatusBadge({required bool showLabel}) {
    final p = GhostPalette.of(context);
    final (label, shortLabel, icon, color) = _engineVisual(p);
    final statusIcon = Icon(icon, size: 17, color: color);
    final visual = showLabel
        ? Container(
            height: 44,
            padding: const EdgeInsets.symmetric(horizontal: 4),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                statusIcon,
                const SizedBox(width: 4),
                Text(
                  shortLabel,
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: p.ink,
                  ),
                ),
              ],
            ),
          )
        : SizedBox(width: 32, height: 44, child: Center(child: statusIcon));
    return Semantics(
      label: label,
      excludeSemantics: true,
      child: Tooltip(message: label, child: visual),
    );
  }

  Widget _geminiStatusButton({required bool showLabel}) {
    final p = GhostPalette.of(context);
    final (label, shortLabel, icon, color) = _geminiVisual(p);
    return Semantics(
      button: true,
      label: 'Gemini 상태: $label',
      hint: '설정 열기',
      onTap: showGeminiDialog,
      excludeSemantics: true,
      child: Tooltip(
        message: '$label · 설정 열기',
        child: InkWell(
          borderRadius: BorderRadius.circular(7),
          onTap: showGeminiDialog,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minWidth: 44, minHeight: 44),
            child: Center(
              widthFactor: 1,
              heightFactor: 1,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                decoration: BoxDecoration(
                  color: p.screenSurface,
                  borderRadius: BorderRadius.circular(7),
                  border: Border.all(color: p.line),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(icon, size: 15, color: color),
                    if (showLabel) ...[
                      const SizedBox(width: 4),
                      Text(
                        shortLabel,
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: p.ink,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget topBar({required double width}) {
    final p = GhostPalette.of(context);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final wide = width >= _wideBreakpoint;
    final showStatusLabels = width >= 400;
    final horizontalPadding = switch (width) {
      >= _wideBreakpoint => 18.0,
      < 400 => 10.0,
      _ => 14.0,
    };
    return Container(
      height: 52,
      decoration: BoxDecoration(
        color: p.surface,
        border: Border(bottom: BorderSide(color: p.line)),
      ),
      padding: EdgeInsets.symmetric(horizontal: horizontalPadding),
      child: Row(
        children: [
          Expanded(
            child: _topBarLeading(
              p,
              wide: wide,
              showStatusLabels: showStatusLabels,
            ),
          ),
          _topBarActions(
            p,
            wide: wide,
            isDark: isDark,
            showStatusLabels: showStatusLabels,
          ),
        ],
      ),
    );
  }

  Widget _topBarLeading(
    GhostPalette p, {
    required bool wide,
    required bool showStatusLabels,
  }) {
    if (wide) {
      return Row(
        children: [
          Flexible(
            child: Text(
              _navigation[_page].$2,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.w700,
                color: p.ink,
              ),
            ),
          ),
          if (_report['id'] != null) ...[
            const SizedBox(width: 10),
            _metaTag(shortId(_report['id']), mono: true),
          ],
        ],
      );
    }
    return Row(
      children: [
        _brandMark(size: 26),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            'Ghost User',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              fontSize: 17,
              fontWeight: FontWeight.w800,
              color: p.ink,
            ),
          ),
        ),
        const SizedBox(width: 4),
        _engineStatusBadge(showLabel: showStatusLabels),
      ],
    );
  }

  Widget _topBarActions(
    GhostPalette p, {
    required bool wide,
    required bool isDark,
    required bool showStatusLabels,
  }) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (running) ...[
          if (wide) ...[
            OutlinedButton.icon(
              onPressed: stop,
              icon: const Icon(Icons.stop_circle_outlined, size: 15),
              label: const Text('중지'),
            ),
            const SizedBox(width: 8),
          ] else
            IconButton(
              tooltip: '테스트 중지',
              onPressed: stop,
              icon: Icon(Icons.stop_circle_outlined, size: 20, color: p.ink),
            ),
        ],
        _geminiStatusButton(showLabel: showStatusLabels),
        if (!wide) ...[
          const SizedBox(width: 2),
          IconButton(
            tooltip: '기기·앱 설정',
            onPressed: showDeviceSetupDialog,
            icon: Icon(Icons.settings_outlined, size: 18, color: p.muted),
          ),
        ],
        IconButton(
          tooltip: isDark ? '라이트 모드로 전환' : '다크 모드로 전환',
          onPressed: widget.onToggleTheme == null
              ? null
              : () => widget.onToggleTheme!(Theme.of(context).brightness),
          icon: Icon(
            isDark ? Icons.light_mode_outlined : Icons.dark_mode_outlined,
            size: 18,
            color: p.muted,
          ),
        ),
      ],
    );
  }
}
