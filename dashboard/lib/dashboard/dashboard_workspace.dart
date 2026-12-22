part of 'dashboard.dart';

// 작업 공간: 타임라인, 화면 뷰, 검사 패널.
mixin _DashboardWorkspace on _DashboardCore {
  Future<void> _triageFinding(Map<String, dynamic> event) async {
    final findingIndex = findings.indexOf(event);
    final runId = _report['id'];
    if (findingIndex < 0 || runId == null) return;
    var verdict = event['triage']?['verdict']?.toString() ?? 'unreviewed';
    var severity = event['triage']?['severity']?.toString() ?? 'medium';
    final saved = await showDialog<bool>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('결함 검토'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButton<String>(
                value: verdict,
                isExpanded: true,
                items: const [
                  DropdownMenuItem(value: 'unreviewed', child: Text('미검토')),
                  DropdownMenuItem(value: 'confirmed', child: Text('실제 결함')),
                  DropdownMenuItem(value: 'false_positive', child: Text('오탐')),
                ],
                onChanged: (value) => setDialogState(() => verdict = value!),
              ),
              DropdownButton<String>(
                value: severity,
                isExpanded: true,
                items: const [
                  DropdownMenuItem(value: 'low', child: Text('낮음')),
                  DropdownMenuItem(value: 'medium', child: Text('보통')),
                  DropdownMenuItem(value: 'high', child: Text('높음')),
                  DropdownMenuItem(value: 'critical', child: Text('치명적')),
                ],
                onChanged: (value) => setDialogState(() => severity = value!),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('저장'),
            ),
          ],
        ),
      ),
    );
    if (saved != true || !mounted) return;
    await _saveTriage(
      runId: runId,
      findingIndex: findingIndex,
      verdict: verdict,
      severity: severity,
    );
  }

  Future<void> _saveTriage({
    required Object? runId,
    required int findingIndex,
    required String verdict,
    required String severity,
  }) async {
    try {
      await request(
        '/api/findings/triage',
        body: {
          'run_id': runId,
          'index': findingIndex,
          'verdict': verdict,
          'severity': severity,
        },
      );
      await poll();
    } catch (error) {
      _showErrorSnackBar(
        error,
        retry: () {
          _saveTriage(
            runId: runId,
            findingIndex: findingIndex,
            verdict: verdict,
            severity: severity,
          );
        },
      );
    }
  }

  Future<void> _showAllFindings() async {
    try {
      final data = await request('/api/findings');
      if (!mounted) return;
      final items = List<Map<String, dynamic>>.from(data['findings'] as List);
      final occurrence = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('전체 테스트 결함'),
          content: SizedBox(
            width: 620,
            child: ListView(
              shrinkWrap: true,
              children: [
                if (items.isEmpty) const Text('발견된 결함이 없습니다.'),
                for (final item in items)
                  ListTile(
                    title: Text(item['title'].toString()),
                    subtitle: Text(
                      '${item['package']} · ${item['status'] == 'confirmed' ? '확인' : '의심'} · ${(item['occurrences'] as List).length}회 관찰',
                    ),
                    onTap: () => Navigator.pop(
                      context,
                      Map<String, dynamic>.from(
                        (item['occurrences'] as List).first as Map,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('닫기'),
            ),
          ],
        ),
      );
      if (!mounted || occurrence == null) return;
      final result = await request('/api/state?id=${occurrence['run_id']}');
      if (!mounted) return;
      setState(() {
        openReport(Map<String, dynamic>.from(result['report'] as Map));
        final indexes = [
          for (var i = 0; i < events.length; i++)
            if (events[i]['type'] == 'finding') i,
        ];
        final index = occurrence['finding_index'] as int;
        if (index < indexes.length) _selectedEvent = indexes[index];
      });
    } catch (error) {
      _showErrorSnackBar(
        error,
        retry: () {
          _showAllFindings();
        },
      );
    }
  }

  Map<String, dynamic>? selected() {
    if (_selectedEvent != null && _selectedEvent! < events.length) {
      return events[_selectedEvent!];
    }
    final screens = events.where((e) => e['screenshot'] != null).toList();
    return screens.isEmpty ? null : screens.last;
  }

  Map<String, dynamic>? stepFor(Map<String, dynamic>? event) {
    if (event == null) return null;
    if (event['type'] == 'step') return event;
    final num = event['after_step'] ?? event['step'];
    for (final step in steps) {
      if (step['number'] == num) return step;
    }
    return null;
  }

  @override
  Widget workspace() {
    final p = GhostPalette.of(context);
    final hasReport = _report['id'] != null;
    final wide = MediaQuery.sizeOf(context).width >= 1200;
    final liveClick =
        _selectedEvent == null &&
        !_before &&
        !_split &&
        _clickPreviewRun == _report['id'] &&
        _clickPreviewTimer?.isActive == true &&
        isClickAction(steps.lastOrNull);
    final event = liveClick ? steps.last : selected();
    final step = stepFor(event);
    final review = liveClick
        ? null
        : event?['type'] == 'step'
        ? reviews
              .where((review) => review['after_step'] == event?['number'])
              .firstOrNull
        : event;
    final beforeFile =
        review?['before_screenshot'] ??
        (event != null && event['type'] == 'step' ? event['screenshot'] : null);
    final afterFile = review?['screenshot'] ?? event?['screenshot'];
    final showBefore = liveClick || _before;
    final filename = showBefore && beforeFile != null ? beforeFile : afterFile;
    final stepIndex = steps.indexWhere(
      (item) => item['number'] == step?['number'],
    );
    return panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  running ? '실시간 앱 화면' : '단계별 화면 캡처',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 19,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              if (hasReport && !wide)
                PopupMenuButton<String>(
                  tooltip: '테스트 결과 메뉴',
                  onSelected: (value) {
                    if (value == 'replay' && !running && !_submitting) replay();
                    if (value == 'export' && !running) {
                      launchUrl(
                        uri('/api/export?id=${_report['id']}'),
                        webOnlyWindowName: '_self',
                      );
                    }
                    if (value == 'compare') chooseComparison();
                    if (value == 'html' && !running) {
                      launchUrl(
                        uri('/api/report/html?id=${_report['id']}'),
                        webOnlyWindowName: '_self',
                      );
                    }
                  },
                  itemBuilder: (context) => [
                    PopupMenuItem(
                      value: 'replay',
                      enabled: !running && !_submitting,
                      child: const Text('테스트 다시 실행'),
                    ),
                    PopupMenuItem(
                      value: 'export',
                      enabled: !running,
                      child: const Text('전체 결과 ZIP 저장'),
                    ),
                    const PopupMenuItem(value: 'compare', child: Text('빌드 비교')),
                    PopupMenuItem(
                      value: 'html',
                      enabled: !running,
                      child: const Text('HTML 보고서'),
                    ),
                  ],
                  icon: const Icon(Icons.more_horiz),
                ),
              if (hasReport && wide)
                TextButton.icon(
                  onPressed: running
                      ? null
                      : () => launchUrl(
                          uri('/api/report/html?id=${_report['id']}'),
                          webOnlyWindowName: '_self',
                        ),
                  icon: const Icon(Icons.description_outlined, size: 17),
                  label: const Text('HTML 보고서'),
                ),
              if (hasReport && wide)
                TextButton.icon(
                  onPressed: running || _submitting ? null : () => replay(),
                  icon: const Icon(Icons.replay, size: 17),
                  label: const Text('재실행'),
                ),
              if (hasReport && wide)
                TextButton.icon(
                  onPressed: running
                      ? null
                      : () => launchUrl(
                          uri('/api/export?id=${_report['id']}'),
                          webOnlyWindowName: '_self',
                        ),
                  icon: const Icon(Icons.download_outlined),
                  label: const Text('결과 ZIP'),
                ),
              if (hasReport && wide)
                TextButton.icon(
                  onPressed: chooseComparison,
                  icon: const Icon(Icons.compare_arrows),
                  label: const Text('빌드 비교'),
                ),
            ],
          ),
          const SizedBox(height: 5),
          if (hasReport)
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                if (config['package'] != null)
                  _metaTag(config['package'].toString(), mono: true),
                if (_scenarios[config['scenario']] != null)
                  _metaTag(_scenarios[config['scenario']]!),
                if (config['serial'] != null)
                  _metaTag(config['serial'].toString(), mono: true),
                _metaTag(config['mode'] == 'gemini' ? 'Gemini AI' : '규칙 기반 탐색'),
                if (config['build_label']?.toString().isNotEmpty == true)
                  _metaTag(config['build_label'].toString()),
              ],
            ),
          const SizedBox(height: 10),
          if (running) ...[
            Text(
              liveClick ? 'AI 행동 표시 중' : '탐색 및 결과 검토 중',
              style: TextStyle(color: p.muted, fontSize: 13),
            ),
            const SizedBox(height: 6),
            LinearProgressIndicator(
              value: (steps.length / actionLimit).clamp(0, 1).toDouble(),
              minHeight: 5,
            ),
          ],
          const SizedBox(height: 10),
          if (beforeFile != null)
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'before', label: Text('이전 화면')),
                ButtonSegment(value: 'after', label: Text('현재 화면')),
                ButtonSegment(value: 'both', label: Text('전후 비교')),
              ],
              selected: {
                _split
                    ? 'both'
                    : showBefore
                    ? 'before'
                    : 'after',
              },
              onSelectionChanged: (value) => setState(() {
                _clickPreviewTimer?.cancel();
                _replayMarker = null;
                _zoomController.value = Matrix4.identity();
                _before = value.first == 'before';
                _split = value.first == 'both';
              }),
            ),
          const SizedBox(height: 12),
          Expanded(
            child: Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: GhostPalette.of(context).screenSurface,
                borderRadius: BorderRadius.circular(12),
              ),
              child: filename == null
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.phone_android, size: 56, color: p.muted),
                          const SizedBox(height: 14),
                          const Text('테스트를 시작하면 화면이 표시됩니다.'),
                          const SizedBox(height: 14),
                          FilledButton.icon(
                            onPressed: () => navigate(1),
                            icon: const Icon(Icons.play_arrow),
                            label: const Text('새 테스트 만들기'),
                          ),
                        ],
                      ),
                    )
                  : InteractiveViewer(
                      transformationController: _zoomController,
                      minScale: 1,
                      maxScale: 4,
                      child: _split && beforeFile != null && afterFile != null
                          ? Row(
                              children: [
                                Expanded(
                                  child: Column(
                                    children: [
                                      Text(
                                        '행동 전',
                                        style: TextStyle(
                                          fontSize: 12,
                                          color: p.muted,
                                        ),
                                      ),
                                      const SizedBox(height: 6),
                                      Expanded(
                                        child: screenPane(
                                          beforeFile.toString(),
                                          step,
                                          event,
                                          true,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Column(
                                    children: [
                                      Text(
                                        '행동 후',
                                        style: TextStyle(
                                          fontSize: 12,
                                          color: p.muted,
                                        ),
                                      ),
                                      const SizedBox(height: 6),
                                      Expanded(
                                        child: screenPane(
                                          afterFile.toString(),
                                          step,
                                          event,
                                          false,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            )
                          : screenPane(
                              filename.toString(),
                              step,
                              event,
                              showBefore,
                              animateClick:
                                  liveClick ||
                                  (_replayMarker != null && showBefore),
                            ),
                    ),
            ),
          ),
          if (filename != null) ...[
            const SizedBox(height: 6),
            Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 4,
              children: [
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      tooltip: '이전 행동',
                      color: p.ink,
                      disabledColor: p.muted.withValues(alpha: 0.38),
                      onPressed: stepIndex > 0
                          ? () => selectStep(stepIndex - 1)
                          : null,
                      icon: const Icon(Icons.chevron_left),
                    ),
                    Text(
                      '${stepIndex < 0 ? 0 : stepIndex + 1} / ${steps.length}',
                      style: const TextStyle(fontSize: 13),
                    ),
                    IconButton(
                      tooltip: '다음 행동',
                      color: p.ink,
                      disabledColor: p.muted.withValues(alpha: 0.38),
                      onPressed: stepIndex < steps.length - 1
                          ? () => selectStep(stepIndex + 1)
                          : null,
                      icon: const Icon(Icons.chevron_right),
                    ),
                  ],
                ),
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextButton.icon(
                      onPressed: () => adjustZoom(0.5),
                      icon: const Icon(Icons.zoom_in),
                      label: const Text('확대'),
                    ),
                    TextButton.icon(
                      onPressed: () => showDialog<void>(
                        context: context,
                        builder: (context) => Dialog.fullscreen(
                          child: Scaffold(
                            appBar: AppBar(
                              title: const Text('화면 증거'),
                              leading: IconButton(
                                tooltip: '닫기',
                                onPressed: () => Navigator.pop(context),
                                icon: const Icon(Icons.close),
                              ),
                            ),
                            body: Padding(
                              padding: const EdgeInsets.all(16),
                              child: InteractiveViewer(
                                minScale: 1,
                                maxScale: 5,
                                child: screenPane(
                                  filename.toString(),
                                  step,
                                  event,
                                  showBefore,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                      icon: const Icon(Icons.fullscreen),
                      label: const Text('크게 보기'),
                    ),
                    PopupMenuButton<String>(
                      tooltip: '화면 도구 더보기',
                      onSelected: (value) {
                        if (value == 'zoom_out') adjustZoom(-0.5);
                        if (value == 'reset') {
                          _zoomController.value = Matrix4.identity();
                        }
                        if (value == 'download') {
                          launchUrl(
                            uri('/runs/${_report['id']}/$filename?download=1'),
                            webOnlyWindowName: '_self',
                          );
                        }
                        if (value == 'click' && stepIndex >= 0) {
                          selectStep(stepIndex);
                          setState(() => _replayMarker = Object());
                        }
                      },
                      itemBuilder: (context) => [
                        const PopupMenuItem(
                          value: 'zoom_out',
                          child: Text('축소'),
                        ),
                        const PopupMenuItem(
                          value: 'reset',
                          child: Text('원래 크기'),
                        ),
                        const PopupMenuItem(
                          value: 'download',
                          child: Text('현재 캡처 저장'),
                        ),
                        PopupMenuItem(
                          value: 'click',
                          enabled: isClickAction(step) && stepIndex >= 0,
                          child: const Text('클릭 위치 재생'),
                        ),
                      ],
                      child: const Padding(
                        padding: EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 8,
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.more_horiz),
                            SizedBox(width: 4),
                            Text('더보기'),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ],
          const SizedBox(height: 12),
          if (step != null)
            Text(
              keepAll(actionTitle(step)),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
          if (review?['message'] != null)
            Text(
              keepAll(review!['message'].toString()),
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: p.muted),
            ),
        ],
      ),
    );
  }

  void adjustZoom(double delta) {
    final scale = (_zoomController.value.getMaxScaleOnAxis() + delta).clamp(
      1.0,
      4.0,
    );
    _zoomController.value = Matrix4.diagonal3Values(scale, scale, 1);
  }

  void selectStep(int index) {
    final number = steps[index]['number'];
    final eventIndex = events.indexWhere(
      (event) => event['type'] == 'step' && event['number'] == number,
    );
    selectEvent(eventIndex);
  }

  void selectEvent(int index) {
    if (index < 0 || index >= events.length) return;
    setState(() {
      _selectedEvent = index;
      _replayMarker = null;
      _before = events[index]['type'] == 'step';
      _split = false;
      _zoomController.value = Matrix4.identity();
    });
  }

  Widget screenPane(
    String filename,
    Map<String, dynamic>? step,
    Map<String, dynamic>? event,
    bool before, {
    bool animateClick = false,
  }) {
    final size = before ? step : event;
    final width = ((size?['width'] ?? step?['width']) as num?)?.toDouble();
    final height = ((size?['height'] ?? step?['height']) as num?)?.toDouble();
    final target = step?['target'];
    final bounds = event?['bounds'];
    final p = GhostPalette.of(context);
    final defectColor = findingColor(event?['status'], p);
    return LayoutBuilder(
      builder: (context, constraints) {
        final validSize =
            width != null && height != null && width > 0 && height > 0;
        final scale = validSize
            ? math.min(
                constraints.maxWidth / width,
                constraints.maxHeight / height,
              )
            : 1.0;
        final renderedW = validSize ? width * scale : 0.0;
        final renderedH = validSize ? height * scale : 0.0;
        final left = (constraints.maxWidth - renderedW) / 2;
        final top = (constraints.maxHeight - renderedH) / 2;
        final click =
            validSize &&
            (before || filename == step?['screenshot']) &&
            target is Map &&
            target['x'] is num &&
            target['y'] is num;
        final defect =
            validSize &&
            !before &&
            event?['type'] == 'finding' &&
            bounds is List &&
            bounds.length == 4;
        return Stack(
          fit: StackFit.expand,
          children: [
            Image.network(
              uri('/runs/${_report['id']}/$filename').toString(),
              fit: BoxFit.contain,
              key: ValueKey('${_report['id']}/$filename'),
              frameBuilder: (context, child, frame, _) => Stack(
                fit: StackFit.expand,
                children: [
                  child,
                  if (click && frame != null)
                    Positioned(
                      left: left + (target['x'] as num) * scale - 28,
                      top: top + (target['y'] as num) * scale - 28,
                      child: AiClickMarker(
                        key: ValueKey((
                          _report['id'],
                          step?['number'],
                          _replayMarker,
                        )),
                        animated: animateClick,
                      ),
                    ),
                ],
              ),
              errorBuilder: (_, _, _) =>
                  const Center(child: Text('화면을 불러올 수 없습니다.')),
            ),
            if (defect)
              Positioned(
                left: left + (bounds[0] as num) / 1000 * renderedW,
                top: top + (bounds[1] as num) / 1000 * renderedH,
                width:
                    ((bounds[2] as num) - (bounds[0] as num)) /
                    1000 *
                    renderedW,
                height:
                    ((bounds[3] as num) - (bounds[1] as num)) /
                    1000 *
                    renderedH,
                child: Tooltip(
                  message: event?['status'] == 'confirmed'
                      ? '확인된 결함 영역'
                      : 'AI 의심 결함 영역',
                  child: Container(
                    decoration: BoxDecoration(
                      border: Border.all(color: defectColor, width: 2),
                      color: defectColor.withValues(alpha: 0.12),
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }

  @override
  Widget inspector() {
    final p = GhostPalette.of(context);
    final event = selected();
    final step = stepFor(event);
    final activeIndex = event == null
        ? -1
        : events.indexWhere((item) => identical(item, event));
    final activeKey = event == null
        ? null
        : (event['type'] == 'step'
              ? event['number']
              : event['after_step'] ?? event['step']);
    final filtered = <int>[
      for (var i = events.length - 1; i >= 0; i--)
        if (switch (_eventFilter) {
          'all' => true,
          'findings' => events[i]['type'] == 'finding',
          'suspected' || 'confirmed' =>
            events[i]['type'] == 'finding' &&
                events[i]['status'] == _eventFilter,
          _ => events[i]['type'] == _eventFilter,
        })
          i,
    ];
    final groups = <Object, List<int>>{};
    for (final i in filtered) {
      final e = events[i];
      final number = e['type'] == 'step'
          ? e['number']
          : e['after_step'] ?? e['step'];
      groups.putIfAbsent(number ?? 'event-$i', () => []).add(i);
    }
    return panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  _page == 3 ? '발견된 결함' : '탐색 기록',
                  style: const TextStyle(
                    fontSize: 19,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              if (_selectedEvent != null)
                TextButton(
                  onPressed: () => setState(() {
                    _selectedEvent = null;
                    _before = false;
                    _split = false;
                  }),
                  child: const Text('최신 기록 보기'),
                ),
              if (_page == 3)
                TextButton(
                  onPressed: _showAllFindings,
                  child: const Text('전체 결함'),
                ),
            ],
          ),
          if (checkpoints.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 12,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  '수행 항목',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: p.muted,
                  ),
                ),
                for (final check in checkpoints.entries)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        completed.contains(check.key)
                            ? Icons.check_circle
                            : Icons.radio_button_unchecked,
                        size: 15,
                        color: completed.contains(check.key)
                            ? p.success
                            : p.muted,
                      ),
                      const SizedBox(width: 5),
                      Text(
                        check.value.toString(),
                        style: TextStyle(fontSize: 13, color: p.ink),
                      ),
                    ],
                  ),
              ],
            ),
            const Divider(height: 24),
          ],
          Align(
            alignment: Alignment.centerLeft,
            child: PopupMenuButton<String>(
              tooltip: '기록 필터',
              initialValue: _eventFilter,
              onSelected: (value) => setState(() => _eventFilter = value),
              itemBuilder: (context) => [
                for (final option in _eventFilters.entries)
                  PopupMenuItem(
                    value: option.key,
                    child: Row(
                      children: [
                        SizedBox(
                          width: 18,
                          child: option.key == _eventFilter
                              ? const Icon(Icons.check, size: 16)
                              : null,
                        ),
                        const SizedBox(width: 6),
                        Text(option.value),
                      ],
                    ),
                  ),
              ],
              child: Container(
                constraints: const BoxConstraints(minHeight: 44),
                padding: const EdgeInsets.symmetric(horizontal: 10),
                decoration: BoxDecoration(
                  color: p.screenSurface,
                  borderRadius: BorderRadius.circular(7),
                  border: Border.all(color: p.line),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.filter_list, size: 16, color: p.muted),
                    const SizedBox(width: 6),
                    Text(
                      '필터',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: p.muted,
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(
                      _eventFilters[_eventFilter] ?? '전체',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: p.ink,
                      ),
                    ),
                    const SizedBox(width: 2),
                    Icon(Icons.expand_more, size: 18, color: p.muted),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Expanded(
            child: ListView(
              children: [
                if (event != null &&
                    (_page != 3 || event['type'] == 'finding')) ...[
                  Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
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
                            Text(
                              '현재 단계',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                                color: p.muted,
                              ),
                            ),
                            if (step != null) ...[
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  keepAll(actionTitle(step)),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    fontSize: 13,
                                    fontWeight: FontWeight.w700,
                                    color: p.ink,
                                  ),
                                ),
                              ),
                            ],
                          ],
                        ),
                        const SizedBox(height: 10),
                        if (step?['expected'] != null &&
                            step!['expected'].toString().isNotEmpty)
                          info('기대 결과', step['expected'].toString()),
                        if (event['outcome'] != null ||
                            event['message'] != null)
                          info(
                            '관찰 결과',
                            (event['outcome'] ?? event['message']).toString(),
                          ),
                        if (event['type'] == 'finding')
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Wrap(
                              spacing: 8,
                              runSpacing: 6,
                              children: [
                                OutlinedButton(
                                  style: OutlinedButton.styleFrom(
                                    minimumSize: const Size(44, 44),
                                  ),
                                  onPressed: running
                                      ? null
                                      : () => replay(
                                          findingIndex: findings.indexOf(event),
                                        ),
                                  child: const Text('결함 재현'),
                                ),
                                OutlinedButton(
                                  style: OutlinedButton.styleFrom(
                                    minimumSize: const Size(44, 44),
                                  ),
                                  onPressed: () =>
                                      copyIssue(findings.indexOf(event)),
                                  child: const Text('Issue 초안'),
                                ),
                                OutlinedButton(
                                  onPressed: running
                                      ? null
                                      : () => _triageFinding(event),
                                  child: const Text('판정·심각도'),
                                ),
                              ],
                            ),
                          ),
                        if (!(MediaQuery.sizeOf(context).width >= 1100))
                          TextButton.icon(
                            onPressed: () => setState(() => _compactPane = 0),
                            icon: const Icon(Icons.image_outlined),
                            label: const Text('선택한 화면 보기'),
                          ),
                      ],
                    ),
                  ),
                ],
                if (filtered.isEmpty)
                  _page == 3
                      ? (findings.isEmpty
                            ? emptyState(
                                icon: Icons.bug_report_outlined,
                                title: '아직 발견된 결함이 없습니다.',
                                message: '탐색 기록을 검토해 의심 결함을 확인해 보세요.',
                                actionLabel: '탐색 기록 보기',
                                onAction: () => navigate(0),
                              )
                            : emptyState(
                                icon: Icons.filter_alt_off_outlined,
                                title: '조건에 맞는 결함이 없습니다.',
                                message: '기록 필터를 바꿔 보세요.',
                              ))
                      : emptyState(
                          icon: Icons.fact_check_outlined,
                          title: '선택한 기록이 없습니다.',
                          message: '기록 필터를 바꾸거나 다른 테스트를 선택해 보세요.',
                        ),
                for (final group in groups.entries)
                  if (group.value.length == 1)
                    eventTile(
                      group.value.first,
                      active:
                          group.key == activeKey ||
                          group.value.first == activeIndex,
                    )
                  else
                    timelineGroup(group, activeKey, activeIndex, p),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget timelineGroup(
    MapEntry<Object, List<int>> group,
    Object? activeKey,
    int activeIndex,
    GhostPalette p,
  ) {
    final active = group.key == activeKey;
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(8),
      side: BorderSide(
        color: active ? p.accent.withValues(alpha: 0.45) : Colors.transparent,
      ),
    );
    return ExpansionTile(
      key: PageStorageKey('${_report['id']}/$_eventFilter/${group.key}'),
      tilePadding: const EdgeInsets.symmetric(horizontal: 8),
      childrenPadding: const EdgeInsets.only(left: 14),
      backgroundColor: active ? p.selectedSurface : Colors.transparent,
      collapsedBackgroundColor: active ? p.selectedSurface : Colors.transparent,
      shape: shape,
      collapsedShape: shape,
      title: Text(
        keepAll(groupTitle(group.key, group.value)),
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
      ),
      subtitle: Text(
        keepAll(groupSubtitle(group.value)),
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(color: p.muted, fontSize: 13),
      ),
      children: [
        for (final i in group.value.reversed)
          eventTile(i, active: i == activeIndex),
      ],
    );
  }

  Widget eventTile(int original, {bool active = false}) {
    final p = GhostPalette.of(context);
    final e = events[original];
    final finding = e['type'] == 'finding';
    final review = e['type'] == 'review';
    final action = e['type'] == 'step';
    final comparison = _report['regression'];
    String? regressionLabel;
    if (finding && comparison is Map && comparison['comparable'] == true) {
      final index = findings.indexOf(e);
      for (final entry in {'new': '신규', 'repeated': '지속'}.entries) {
        if ((comparison[entry.key] as List? ?? []).any(
          (item) => item['finding_index'] == index,
        )) {
          regressionLabel = entry.value;
          break;
        }
      }
    }
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      selected: active,
      selectedTileColor: p.selectedSurface,
      leading: Icon(
        finding
            ? Icons.bug_report_outlined
            : review
            ? Icons.fact_check_outlined
            : action
            ? actionIcon(e['kind'])
            : Icons.info_outline,
        color: finding ? findingColor(e['status'], p) : p.accent,
        size: 20,
      ),
      title: finding
          ? Row(
              children: [
                _statusPill(
                  e['status'] == 'confirmed' ? '확인' : '의심',
                  findingColor(e['status'], p),
                ),
                if (regressionLabel != null) ...[
                  const SizedBox(width: 6),
                  _statusPill(
                    regressionLabel,
                    regressionLabel == '신규' ? p.suspectedDefect : p.muted,
                  ),
                ],
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    e['title']?.toString() ?? '결함',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            )
          : Text(
              keepAll(
                action
                    ? actionTitle(e)
                    : review
                    ? 'AI 판단 (${e['after_step'] == 0 ? '시작 화면' : '${e['after_step']}번 행동 후'})'
                    : switch (e['type']) {
                        'privacy_pending' => '화면 전송 승인 대기',
                        'privacy_approved' => '화면 전송 승인 완료',
                        'performance' => '성능 측정',
                        'replay_result' => '재현 결과',
                        'notice' => '안내',
                        'error' => '오류',
                        _ => e['type'].toString(),
                      },
              ),
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
      subtitle: Text(
        keepAll((e['reason'] ?? e['message'] ?? '').toString()),
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
      ),
      trailing: review && e['decision_ms'] is num
          ? Text(
              seconds(e['decision_ms']),
              style: TextStyle(fontSize: 12, color: p.muted),
            )
          : null,
      onTap: () => selectEvent(original),
    );
  }
}
