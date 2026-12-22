part of 'dashboard.dart';

// 개요 화면: 지표, 설정, 테스트 기록.
mixin _DashboardOverview on _DashboardCore {
  Future<void> _importReport() async {
    try {
      final file = await pickRunArchive();
      if (file == null || !mounted) return;
      final data = await upload(
        '/api/import',
        bytes: file.bytes,
        contentType: 'application/zip',
        timeout: const Duration(seconds: 60),
      );
      if (mounted) setState(() => openReport(data));
    } catch (error) {
      _showErrorSnackBar(
        error,
        retry: () {
          _importReport();
        },
      );
    }
  }

  void _showStatistics() {
    int total(String field) => reviews.fold(
      0,
      (total, item) => total + ((item[field] as num?)?.toInt() ?? 0),
    );
    final adjudicated = findings
        .where(
          (event) =>
              event['status'] == 'suspected' &&
              const {
                'confirmed',
                'false_positive',
              }.contains(event['triage']?['verdict']),
        )
        .toList();
    final correct = adjudicated
        .where((event) => event['triage']['verdict'] == 'confirmed')
        .length;
    final memory =
        events
                .where((event) => event['type'] == 'performance')
                .lastOrNull?['pss_kb']
            as num?;
    final targets = <String>{};
    for (final review in reviews) {
      for (final target in review['available_targets'] as List? ?? []) {
        if (target is Map) targets.add('${review['screen']}/${target['id']}');
      }
    }
    final attempted = {
      for (final step in steps)
        if (step['target'] is Map) '${step['screen']}/${step['target']['id']}',
    };
    double? manualSeconds, inputRate, outputRate;
    final hasTokenUsage = reviews.any(
      (event) => event.containsKey('input_tokens'),
    );
    final firstVisible =
        reviews
                .where((event) => event['after_step'] == 0)
                .firstOrNull?['visible_after_ms']
            as num?;
    final responses = reviews
        .where((event) => event['after_step'] != 0)
        .map((event) => event['visible_after_ms'])
        .whereType<num>()
        .toList();
    showDialog<void>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, update) => AlertDialog(
          title: const Text('테스트 통계'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('AI 판단 시간 ${seconds(total('decision_ms'))}'),
                Text('캡처 수집 시간 ${seconds(total('capture_ms'))}'),
                if (firstVisible != null)
                  Text('앱 실행부터 첫 화면 수집 ${seconds(firstVisible)}'),
                if (responses.isNotEmpty)
                  Text(
                    '행동부터 다음 화면 수집 평균 ${seconds(responses.reduce((a, b) => a + b) / responses.length)}',
                  ),
                Text(
                  hasTokenUsage
                      ? '입력 토큰 ${total('input_tokens')} · 출력 토큰 ${total('output_tokens')}'
                      : 'API 토큰 기록 없음',
                ),
                Text(
                  reviews.any(
                        (event) => event.containsKey('available_elements'),
                      )
                      ? '검토된 UI 요소(중복 포함) ${total('available_elements')}개'
                      : 'UI 요소 수 기록 없음',
                ),
                Text(
                  targets.isEmpty
                      ? '후보별 탐색 기록 없음'
                      : '발견한 조작 후보 중 시도 ${targets.intersection(attempted).length}/${targets.length} · 미시도 ${targets.difference(attempted).length}',
                ),
                Text(
                  memory == null
                      ? '종료 시점 앱 메모리 기록 없음'
                      : '종료 시점 앱 PSS ${(memory / 1024).toStringAsFixed(1)}MB',
                ),
                Text(
                  adjudicated.isEmpty
                      ? '사람이 검증한 결함 없음'
                      : '사람이 검토한 의심 결함 중 실제 결함 $correct/${adjudicated.length}',
                ),
                const SizedBox(height: 12),
                TextField(
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: '동일 수동 테스트 소요 시간 (초)',
                  ),
                  onChanged: (value) =>
                      update(() => manualSeconds = double.tryParse(value)),
                ),
                if (timeSavedPercent(
                      elapsedMs: elapsedMs,
                      manualSeconds: manualSeconds,
                    )
                    case final double saved)
                  Text('시간 절감률 ${saved.toStringAsFixed(1)}%'),
                const SizedBox(height: 12),
                TextField(
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: '입력 토큰 100만 개당 단가 (USD)',
                  ),
                  onChanged: (value) =>
                      update(() => inputRate = double.tryParse(value)),
                ),
                const SizedBox(height: 8),
                TextField(
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: '출력 토큰 100만 개당 단가 (USD)',
                  ),
                  onChanged: (value) =>
                      update(() => outputRate = double.tryParse(value)),
                ),
                if (hasTokenUsage)
                  if (estimatedCostUsd(
                        inputTokens: total('input_tokens'),
                        outputTokens: total('output_tokens'),
                        inputRate: inputRate,
                        outputRate: outputRate,
                      )
                      case final double cost)
                    Text('기록된 토큰 기준 예상 비용 USD ${cost.toStringAsFixed(6)}'),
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
      ),
    );
  }

  Future<void> _suggestGoal() async {
    final description = TextEditingController(text: _goal.text);
    final value = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('AI 테스트 목표 제안'),
        content: TextField(
          controller: description,
          maxLength: 1000,
          maxLines: 4,
          decoration: const InputDecoration(
            labelText: '앱 기능 설명',
            helperText: '입력한 설명을 Gemini로 전송합니다.',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, description.text.trim()),
            child: const Text('제안 받기'),
          ),
        ],
      ),
    );
    description.dispose();
    if (!mounted || value == null || value.isEmpty) return;
    await _loadSuggestions(value);
  }

  Future<void> _loadSuggestions(String description) async {
    try {
      final data = await request(
        '/api/suggestions',
        body: {'description': description},
      );
      if (!mounted) return;
      _clearActionError();
      final goals = List<String>.from(data['goals'] as List);
      final selected = await showDialog<String>(
        context: context,
        builder: (context) => SimpleDialog(
          title: const Text('테스트 목표 선택'),
          children: [
            for (final goal in goals)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(context, goal),
                child: Text(goal),
              ),
          ],
        ),
      );
      if (mounted && selected != null) {
        setState(() {
          _goal.text = selected;
          _scenario = 'custom';
          _mode = 'gemini';
          _modeChosen = true;
        });
      }
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          _loadSuggestions(description);
        },
      );
    }
  }

  Future<void> _saveProject() async {
    try {
      await request(
        '/api/projects',
        body: {
          'serial': _selectedDevices.firstOrNull ?? 'emulator-0',
          'project': _project.text.trim(),
          'package': _package.text.trim(),
          'mode': _mode,
          'persona': _persona,
          'scenario': _scenario,
          'profile': _profile,
          'quality': _quality,
          'goal': _goal.text.trim(),
          'build_label': _build.text.trim(),
          'max_steps': int.tryParse(_steps.text),
          'mask_regions': _maskRegions,
        },
      );
      if (mounted) {
        _clearActionError();
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('프로젝트 설정을 저장했습니다.')));
      }
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          _saveProject();
        },
      );
    }
  }

  Future<void> _loadProject() async {
    try {
      final data = await request('/api/projects');
      if (!mounted) return;
      _clearActionError();
      final projects = List<Map<String, dynamic>>.from(
        data['projects'] as List,
      );
      final selected = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (context) => SimpleDialog(
          title: const Text('저장된 프로젝트'),
          children: [
            if (projects.isEmpty)
              const Padding(
                padding: EdgeInsets.all(16),
                child: Text('저장된 프로젝트가 없습니다.'),
              ),
            for (final project in projects)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(context, project),
                child: Text(project['project'].toString()),
              ),
          ],
        ),
      );
      if (!mounted || selected == null) return;
      setState(() {
        _project.text = selected['project'];
        _package.text = selected['package'];
        _build.text = selected['build_label'];
        _goal.text = selected['goal'];
        _steps.text = selected['max_steps'].toString();
        _scenario = selected['scenario'];
        _mode = selected['mode'];
        _modeChosen = true;
        _persona = selected['persona'];
        _profile = selected['profile'];
        _quality = selected['quality'];
        _maskRegions = [
          for (final region in selected['mask_regions'] as List? ?? [])
            List<int>.from(region as List),
        ];
      });
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          _loadProject();
        },
      );
    }
  }

  Future<void> _startAvd() async {
    if (_startingAvdName != null) return;
    try {
      final data = await request('/api/avds');
      if (!mounted) return;
      final names = List<String>.from(data['avds'] as List);
      final name = await showDialog<String>(
        context: context,
        builder: (context) => SimpleDialog(
          title: const Text('가상 기기 실행'),
          children: [
            if (names.isEmpty)
              const Padding(
                padding: EdgeInsets.all(16),
                child: Text('Android Studio에서 가상 기기를 생성하세요.'),
              ),
            for (final name in names)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(context, name),
                child: Text(name),
              ),
          ],
        ),
      );
      if (name == null || !mounted) return;
      setState(() => _startingAvdName = name);
      final started = await request(
        '/api/avds/start',
        body: {'name': name},
        timeout: _avdBootTimeout,
      );
      final value = started['serial']?.toString();
      final serial = value == null || value.isEmpty ? null : value;
      if (!mounted) return;
      final refreshed = await refreshDevices();
      if (!mounted || !refreshed) return;
      if (serial != null && _devices.contains(serial)) {
        setState(() {
          _selectedDevices
            ..clear()
            ..add(serial);
        });
      }
      _clearActionError();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            serial == null ? '$name 부팅 완료' : '$name 부팅 완료 · $serial',
          ),
        ),
      );
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          _startAvd();
        },
      );
    } finally {
      if (mounted) setState(() => _startingAvdName = null);
    }
  }

  @override
  Widget metrics() {
    final p = GhostPalette.of(context);
    final confirmedCount = findings
        .where((e) => e['status'] == 'confirmed')
        .length;
    final suspectedCount = findings
        .where((e) => e['status'] == 'suspected')
        .length;
    final statusColor = _report['status'] == 'completed'
        ? p.success
        : _report['status'] == 'failed'
        ? p.confirmedDefect
        : running
        ? p.ink
        : p.muted;
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: p.surface,
        border: Border(bottom: BorderSide(color: p.line)),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
      child: Wrap(
        spacing: 24,
        runSpacing: 12,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('테스트 상태', style: TextStyle(fontSize: 12, color: p.muted)),
              const SizedBox(height: 4),
              _statusPill(statusText(_report['status']), statusColor),
            ],
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('결함 요약', style: TextStyle(fontSize: 12, color: p.muted)),
              const SizedBox(height: 4),
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  _statusPill(
                    '확인 $confirmedCount',
                    confirmedCount > 0 ? p.confirmedDefect : p.muted,
                  ),
                  const SizedBox(width: 6),
                  _statusPill(
                    '의심 $suspectedCount',
                    suspectedCount > 0 ? p.suspectedDefect : p.muted,
                  ),
                ],
              ),
            ],
          ),
          metric('경과 시간', elapsedMs == 0 ? '—' : seconds(elapsedMs)),
          metric('수행한 행동', '${steps.length}/$actionLimit회'),
          metric('방문한 화면', '${countVisitedScreens(events)}개'),
          metric(
            '체크포인트',
            checkpoints.isEmpty
                ? '—'
                : '${completed.length}/${checkpoints.length}',
            color:
                checkpoints.isNotEmpty && completed.length == checkpoints.length
                ? p.success
                : p.ink,
          ),
          if (running && steps.isNotEmpty)
            metric('예상 남은 시간', '~${seconds(remainingEstimate)}'),
          if (_report['id'] != null)
            TextButton.icon(
              onPressed: _showStatistics,
              icon: const Icon(Icons.analytics_outlined),
              label: const Text('상세 통계'),
            ),
        ],
      ),
    );
  }

  @override
  Widget settings() {
    final p = GhostPalette.of(context);
    return panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  '새 테스트 설정',
                  style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold),
                ),
              ),
              TextButton.icon(
                onPressed: showDeviceSetupDialog,
                icon: const Icon(Icons.install_mobile_outlined),
                label: const Text('APK 설치'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              const Expanded(
                child: Text(
                  '에뮬레이터',
                  style: TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
              IconButton(
                tooltip: '기기 새로고침',
                onPressed: refreshDevices,
                icon: const Icon(Icons.refresh, size: 19),
              ),
            ],
          ),
          if (_devices.isEmpty) ...[
            if (_startingAvdName != null)
              Row(
                children: [
                  const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '${_startingAvdName!} 부팅 완료를 기다리는 중…',
                      style: TextStyle(color: p.muted),
                    ),
                  ),
                ],
              )
            else
              Text('연결된 에뮬레이터가 없습니다.', style: TextStyle(color: p.muted)),
            TextButton.icon(
              onPressed: _startingAvdName == null ? _startAvd : null,
              icon: const Icon(Icons.play_arrow),
              label: const Text('가상 기기 실행'),
            ),
          ],
          Wrap(
            spacing: 6,
            children: [
              for (final device in _devices)
                FilterChip(
                  label: Text(device),
                  selected: _selectedDevices.contains(device),
                  onSelected: (selected) => setState(() {
                    if (selected) {
                      _selectedDevices.add(device);
                    } else {
                      _selectedDevices.remove(device);
                    }
                  }),
                ),
            ],
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _project,
            decoration: const InputDecoration(labelText: '프로젝트 이름 (선택)'),
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            children: [
              TextButton(onPressed: _saveProject, child: const Text('설정 저장')),
              TextButton(
                onPressed: _loadProject,
                child: const Text('저장된 프로젝트 열기'),
              ),
            ],
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _package,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(labelText: '앱 패키지'),
          ),
          const SizedBox(height: 6),
          Text(
            _packageName.isEmpty
                ? '테스트할 앱 패키지를 입력하세요.'
                : _packageVerified
                ? '선택한 기기에 앱 설치가 확인되었습니다.'
                : '기기·앱 설정에서 앱 설치를 확인하세요.',
            style: TextStyle(
              fontSize: 12,
              color: _packageVerified ? p.success : p.muted,
            ),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _build,
            decoration: const InputDecoration(
              labelText: '빌드 이름 (선택)',
              hintText: '예: 1.2.0+42',
            ),
          ),
          const SizedBox(height: 12),
          dropdown('시나리오', _scenario, _scenarios, (v) => _scenario = v),
          if (_scenarioInfo[_scenario] case final info?) ...[
            Text(
              info.description,
              style: TextStyle(fontSize: 13, color: p.muted),
            ),
            const SizedBox(height: 4),
            Text(
              '확인 항목 · ${info.checkpoints.join(', ')}',
              style: TextStyle(fontSize: 12, color: p.muted),
            ),
            const SizedBox(height: 12),
          ],
          if (_scenario == 'custom') ...[
            TextField(
              controller: _goal,
              maxLength: 2000,
              minLines: 2,
              maxLines: 5,
              decoration: const InputDecoration(
                labelText: '테스트 목표',
                hintText: '예: 상세 화면을 열고 정보를 확인한 다음 목록으로 돌아오기',
              ),
            ),
            const SizedBox(height: 8),
            TextButton.icon(
              onPressed: _suggestGoal,
              icon: const Icon(Icons.auto_awesome_outlined),
              label: const Text('AI 목표 제안'),
            ),
          ],
          dropdown(
            '탐색 엔진',
            _mode,
            {'gemini': 'Gemini AI', 'local': '규칙 기반 탐색'},
            (v) {
              _mode = v;
              _modeChosen = true;
            },
          ),
          modeCapability('local', '규칙 기반 탐색', selected: _mode == 'local'),
          modeCapability('gemini', 'Gemini AI', selected: _mode == 'gemini'),
          if (_mode == 'gemini') ...[
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _submitting || running ? null : showPrivacyPreview,
              icon: const Icon(Icons.visibility_off_outlined),
              label: Text('화면 미리보기 · 가리기 ${_maskRegions.length}개'),
            ),
            const Text('자동 가리기를 적용해 테스트를 계속 진행합니다.'),
          ],
          const SizedBox(height: 6),
          TextButton.icon(
            onPressed: () => setState(() => _showSettings = !_showSettings),
            iconAlignment: IconAlignment.end,
            icon: Icon(_showSettings ? Icons.expand_less : Icons.expand_more),
            label: const Text('고급 설정'),
          ),
          if (_showSettings) ...[
            dropdown('테스트 환경', _profile, _profiles, (v) => _profile = v),
            dropdown('사용자 유형', _persona, {
              'curious': '탐색형',
              'impatient': '성급한 사용자',
              'beginner': '초보 사용자',
            }, (v) => _persona = v),
            dropdown('화면 분석', _quality, {
              'fast': '빠른 실행',
              'full': '원본 해상도',
            }, (v) => _quality = v),
            TextField(
              controller: _steps,
              keyboardType: TextInputType.number,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              decoration: const InputDecoration(labelText: '최대 행동 수'),
            ),
          ],
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: Text(
                  _mode == 'local'
                      ? '규칙 기반 탐색은 API 키 없이 동작합니다.'
                      : _gemini['configured'] == true
                      ? _geminiLabel
                      : 'Gemini 키 설정 필요',
                  style: TextStyle(
                    fontSize: 12,
                    color: _mode != 'local' && _geminiVerified == true
                        ? p.success
                        : _mode != 'local' && _geminiVerified == false
                        ? p.confirmedDefect
                        : p.muted,
                  ),
                ),
              ),
              TextButton(
                onPressed: showGeminiDialog,
                child: const Text('Gemini 설정'),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            '환경 변경은 실행이 끝나면 복원됩니다.',
            style: TextStyle(fontSize: 12, color: p.muted),
          ),
        ],
      ),
    );
  }

  @override
  Widget settingsActions() {
    final p = GhostPalette.of(context);
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_error != null)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Icon(
                    Icons.error_outline,
                    size: 16,
                    color: p.confirmedDefect,
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    _error!,
                    style: TextStyle(color: p.confirmedDefect, fontSize: 13),
                  ),
                ),
                if (_retryAction != null) ...[
                  const SizedBox(width: 6),
                  TextButton.icon(
                    onPressed: _retryLastAction,
                    icon: const Icon(Icons.refresh, size: 15),
                    label: const Text('재시도'),
                  ),
                ],
              ],
            ),
          ),
        if (!_connected ||
            _selectedDevices.isEmpty ||
            !_packageVerified ||
            (_scenario == 'custom' && _mode == 'local') ||
            (_mode == 'gemini' && _gemini['configured'] != true))
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Text(
              !_connected
                  ? (_connectionError ?? '로컬 서버 연결을 확인하세요.')
                  : _selectedDevices.isEmpty
                  ? '에뮬레이터를 연결하고 선택하세요.'
                  : _packageName.isEmpty
                  ? '테스트할 앱 패키지를 입력하고 설치를 확인하세요.'
                  : !_packageVerified
                  ? '기기·앱 설정에서 앱 설치를 확인하세요.'
                  : _scenario == 'custom' && _mode == 'local'
                  ? '사용자 지정 시나리오는 Gemini AI에서 사용하세요.'
                  : 'Gemini API 키를 설정하세요.',
              style: TextStyle(color: p.muted),
            ),
          ),
        FilledButton.icon(
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          onPressed:
              !_connected ||
                  _submitting ||
                  _selectedDevices.isEmpty ||
                  !_packageVerified ||
                  (_scenario == 'custom' && _mode == 'local') ||
                  (_mode == 'gemini' && _gemini['configured'] != true)
              ? null
              : start,
          icon: const Icon(Icons.play_arrow),
          label: Text(
            _selectedDevices.length > 1
                ? '${_selectedDevices.length}대 테스트 실행'
                : '테스트 실행',
          ),
        ),
        if (running)
          OutlinedButton.icon(
            onPressed: stop,
            icon: const Icon(Icons.stop_circle_outlined),
            label: const Text('테스트 중지'),
          ),
      ],
    );
  }

  @override
  Widget history() {
    final filtered = _runs.where((r) {
      final query = _historySearch.text.toLowerCase();
      final text =
          '${r['id']} ${r['config']?['project']} ${r['config']?['package']} ${r['config']?['scenario']} ${_scenarios[r['config']?['scenario']]} ${r['config']?['build_label']}'
              .toLowerCase();
      return text.contains(query) &&
          (_historyFilter == 'all' || r['status'] == _historyFilter);
    }).toList();
    return panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  '테스트 기록',
                  style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold),
                ),
              ),
              TextButton.icon(
                onPressed: _importReport,
                icon: const Icon(Icons.upload_file),
                label: const Text('결과 가져오기'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          LayoutBuilder(
            builder: (context, constraints) {
              final searchField = TextField(
                controller: _historySearch,
                onChanged: (_) => setState(() {}),
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: '프로젝트 · 앱 · 시나리오 · 빌드',
                ),
              );
              final statusFilter = dropdown(
                '상태',
                _historyFilter,
                {
                  'all': '전체',
                  'running': '테스트 중',
                  'completed': '완료',
                  'failed': '실패',
                  'stopped': '중지',
                  'interrupted': '중단됨',
                  'inconclusive': '재현 불가',
                },
                (v) => _historyFilter = v,
                bottom: 0,
              );
              if (constraints.maxWidth < 560) {
                return Column(
                  children: [
                    searchField,
                    const SizedBox(height: 12),
                    statusFilter,
                  ],
                );
              }
              return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(child: searchField),
                  const SizedBox(width: 12),
                  SizedBox(width: 200, child: statusFilter),
                ],
              );
            },
          ),
          const SizedBox(height: 12),
          if (filtered.isEmpty)
            emptyState(
              icon: Icons.history_toggle_off,
              title: _runs.isEmpty
                  ? '아직 테스트 기록이 없습니다.'
                  : '조건에 맞는 테스트 기록이 없습니다.',
              message: _runs.isEmpty
                  ? '새 테스트를 실행하면 결과가 여기에 쌓입니다.'
                  : '검색어나 상태 필터를 바꿔 보세요.',
              actionLabel: _runs.isEmpty ? '새 테스트 만들기' : null,
              onAction: _runs.isEmpty ? () => navigate(1) : null,
            ),
          for (final run in filtered) historyRow(run),
          if (filtered.isNotEmpty) ...[
            const Divider(),
            const Text(
              '최근 테스트 시간',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            ...durationBars(),
          ],
        ],
      ),
    );
  }

  Widget historyRow(Map<String, dynamic> run) {
    final p = GhostPalette.of(context);
    final status = run['status']?.toString();
    final statusColor = switch (status) {
      'completed' => p.success,
      'failed' => p.confirmedDefect,
      'running' => p.accent,
      _ => p.muted,
    };
    final selected = run['id'] == _report['id'];
    final build = run['config']?['build_label']?.toString() ?? '';
    final title =
        '${_scenarios[run['config']?['scenario']] ?? '테스트'}${build.isNotEmpty ? ' · $build' : ''}';
    return Material(
      color: selected ? p.selectedSurface : Colors.transparent,
      child: InkWell(
        hoverColor: p.selectedSurface.withValues(alpha: 0.55),
        onTap: () {
          setState(() => openReport(run));
          poll();
        },
        child: Container(
          decoration: BoxDecoration(
            border: Border(
              left: BorderSide(
                color: selected ? p.accent : Colors.transparent,
                width: 3,
              ),
              bottom: BorderSide(color: p.line),
            ),
          ),
          padding: const EdgeInsets.fromLTRB(10, 10, 10, 10),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 1),
                child: Icon(
                  status == 'running' ? Icons.autorenew : Icons.history,
                  color: statusColor,
                  size: 18,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.baseline,
                      textBaseline: TextBaseline.alphabetic,
                      children: [
                        Expanded(
                          child: Text(
                            keepAll(title),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: p.ink,
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          seconds(run['duration_ms'] as num?),
                          style: TextStyle(
                            fontSize: 12,
                            color: p.muted,
                            fontFeatures: const [FontFeature.tabularFigures()],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 5),
                    Row(
                      children: [
                        _statusPill(statusText(status), statusColor),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            run['config']?['package']?.toString() ?? '',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(fontSize: 12, color: p.muted),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    if (run['regression']?['base_id'] != null)
                      Text(
                        '회귀 · 신규 ${run['regression']['counts']?['new'] ?? 0} · 지속 ${run['regression']['counts']?['repeated'] ?? 0} · 미관찰 ${run['regression']['counts']?['not_observed'] ?? 0}',
                        style: TextStyle(fontSize: 12, color: p.muted),
                      ),
                    Text(
                      '${run['config']?['serial'] ?? ''} · ${run['started_at']?.toString().split('T').first ?? ''} · ${shortId(run['id'])}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12, color: p.muted),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> durationBars() {
    final completedRuns = _runs
        .where(
          (item) =>
              item['duration_ms'] is num &&
              item['status'] == 'completed' &&
              (config['package'] == null ||
                  item['config']?['package'] == config['package']),
        )
        .take(4)
        .toList();
    if (completedRuns.isEmpty) {
      return [
        Text(
          '완료된 기록이 없습니다.',
          style: TextStyle(color: GhostPalette.of(context).muted, fontSize: 13),
        ),
      ];
    }
    final p = GhostPalette.of(context);
    final largest = completedRuns
        .map((e) => e['duration_ms'] as num)
        .reduce(math.max);
    return [
      for (final r in completedRuns)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      _scenarios[r['config']?['scenario']] ?? '테스트',
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                  Text(
                    seconds(r['duration_ms']),
                    style: const TextStyle(fontSize: 12),
                  ),
                ],
              ),
              const SizedBox(height: 3),
              FractionallySizedBox(
                widthFactor: largest == 0
                    ? 0
                    : ((r['duration_ms'] as num) / largest).toDouble(),
                alignment: Alignment.centerLeft,
                child: Container(
                  height: 5,
                  decoration: BoxDecoration(
                    color: p.accent.withValues(alpha: 0.7),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
              ),
            ],
          ),
        ),
    ];
  }
}
