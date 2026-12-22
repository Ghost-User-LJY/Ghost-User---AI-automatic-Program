part of 'dashboard.dart';

// 서버 요청과 테스트 실행·재현 동작.
mixin _DashboardActions on _DashboardCore {
  @override
  Future<bool> refreshDevices({bool reportError = true}) async {
    try {
      final response = await request('/api/devices');
      if (!mounted) return true;
      setState(() {
        _devices = List<String>.from(response['devices'] as List);
        _selectedDevices.removeWhere((id) => !_devices.contains(id));
        _verifiedPackages.removeWhere(
          (serial, _) => !_devices.contains(serial),
        );
        if (_selectedDevices.isEmpty && _devices.isNotEmpty) {
          _selectedDevices.add(_devices.first);
        }
      });
      return true;
    } catch (error) {
      if (reportError) {
        _setActionError(
          error,
          retry: () {
            refreshDevices();
          },
        );
      }
      return false;
    }
  }

  @override
  Future<void> _verifySetupPackage(String serial, String package) async {
    try {
      final data = await request(
        '/api/package?serial=${Uri.encodeQueryComponent(serial)}&package=${Uri.encodeQueryComponent(package)}',
      );
      if (!mounted || data['installed'] != true) return;
      setState(() {
        if (_packageName == package && _selectedDevices.contains(serial)) {
          _verifiedPackages[serial] = package;
        }
      });
    } catch (_) {
      // The setup dialog checks the package again before the test starts.
    }
  }

  @override
  Future<void> poll() async {
    if (_polling) return;
    _polling = true;
    try {
      final wanted = _runId;
      final data = await request(
        wanted == null ? '/api/state' : '/api/state?id=$wanted',
      );
      if (!mounted || wanted != _runId) return;
      setState(() {
        final current = Map<String, dynamic>.from(data['report'] as Map);
        final wasRunning = running && current['id'] == _report['id'];
        final previousStep = current['id'] == _report['id']
            ? (steps.lastOrNull?['number'])
            : null;
        if (current['id'] != _report['id']) {
          _clickPreviewTimer?.cancel();
          _selectedEvent = null;
          _before = false;
          _split = false;
        }
        if (!_hydrated && current['config'] is Map) {
          final saved = Map<String, dynamic>.from(current['config'] as Map);
          if (_package.text.trim().isEmpty) {
            _package.text = saved['package']?.toString() ?? '';
          }
          _hydrated = true;
        }
        _report = current;
        final latestStep = steps.lastOrNull;
        if ((wasRunning || running) &&
            latestStep?['number'] != previousStep &&
            isClickAction(latestStep)) {
          _clickPreviewRun = _report['id'];
          _clickPreviewTimer?.cancel();
          _clickPreviewTimer = Timer(_clickPreviewDuration, () {
            if (mounted) setState(() => _clickPreviewRun = null);
          });
        }
        _runs = List<Map<String, dynamic>>.from(data['runs'] as List);
        final nextGemini = Map<String, dynamic>.from(data['gemini'] as Map);
        if (nextGemini['configured'] != true ||
            nextGemini['model'] != _gemini['model']) {
          _geminiVerified = null;
          _geminiStatusMessage = null;
        }
        if (!_modeChosen &&
            nextGemini['configured'] != true &&
            _mode == 'gemini') {
          _mode = 'local';
        }
        _gemini = nextGemini;
        _connected = true;
        _connectionError = null;
        if (!_promptedOnboarding &&
            _runs.isEmpty &&
            _package.text.trim().isEmpty) {
          _promptedOnboarding = true;
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted) showDeviceSetupDialog();
          });
        }
      });
    } catch (error) {
      if (mounted) {
        setState(() {
          _connected = false;
          _connectionError = userErrorMessage(error);
        });
      }
    } finally {
      _polling = false;
    }
  }

  @override
  Future<void> retryConnection() async {
    if (!mounted || _retryingConnection) return;
    setState(() => _retryingConnection = true);
    try {
      await poll();
      if (mounted && _connected) await refreshDevices();
    } finally {
      if (mounted) setState(() => _retryingConnection = false);
    }
  }

  @override
  Future<void> start() async {
    final max = int.tryParse(_steps.text);
    final package = _packageName;
    if (_selectedDevices.isEmpty || max == null || max < 1 || max > 100) {
      setState(() {
        _error = '에뮬레이터와 행동 횟수를 확인하세요.';
        _retryAction = null;
      });
      return;
    }
    if (package.isEmpty) {
      setState(() {
        _error = '테스트할 앱 패키지를 입력하세요.';
        _retryAction = null;
      });
      return;
    }
    if (!_packageVerified) {
      setState(() {
        _error = '기기·앱 설정에서 앱 설치를 확인한 뒤 테스트를 실행하세요.';
        _retryAction = null;
      });
      return;
    }
    if (_mode == 'gemini' && !await _confirmGemini()) return;
    if (!mounted) return;
    setState(() {
      _submitting = true;
      _error = null;
      _retryAction = null;
    });
    try {
      for (final serial in _selectedDevices) {
        final check = await request(
          '/api/package?serial=${Uri.encodeQueryComponent(serial)}&package=${Uri.encodeQueryComponent(package)}',
        );
        if (check['installed'] != true) {
          if (mounted) {
            setState(() => _verifiedPackages.remove(serial));
          }
          throw const ApiException('선택한 기기에 앱이 설치되어 있지 않습니다.');
        }
      }
      final configs = [
        for (final serial in _selectedDevices)
          {
            'serial': serial,
            'package': package,
            'mode': _mode,
            'persona': _persona,
            'scenario': _scenario,
            'profile': _profile,
            'quality': _quality,
            'max_steps': max,
            'build_label': _build.text.trim(),
            'goal': _goal.text.trim(),
            'project': _project.text.trim(),
            'mask_regions': _maskRegions,
          },
      ];
      final data = configs.length == 1
          ? await request('/api/start', body: configs.first)
          : await request('/api/batch', body: {'configs': configs});
      final report = configs.length == 1
          ? data
          : Map<String, dynamic>.from((data['runs'] as List).first as Map);
      if (!mounted) return;
      setState(() => openReport(report));
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          start();
        },
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Future<void> stop() async {
    try {
      await request('/api/stop', body: {'id': _report['id']});
      await poll();
      _clearActionError();
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          stop();
        },
      );
    }
  }

  @override
  Future<void> replay({int? findingIndex}) async {
    if (_report['id'] == null || running) return;
    if (config['mode'] == 'gemini' && !await _confirmGemini()) return;
    if (!mounted) return;
    final serial = _selectedDevices.isNotEmpty
        ? _selectedDevices.first
        : config['serial'];
    setState(() {
      _submitting = true;
      _error = null;
      _retryAction = null;
    });
    try {
      final report = await request(
        '/api/replay',
        body: {
          'run_id': _report['id'],
          'serial': serial,
          'profile': _profile,
          'finding_index': ?findingIndex,
        },
      );
      if (mounted) {
        setState(() => openReport(report));
      }
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          replay(findingIndex: findingIndex);
        },
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Future<void> copyIssue(int index) async {
    try {
      final data = await request(
        '/api/issue?run=${_report['id']}&finding=$index',
      );
      await Clipboard.setData(ClipboardData(text: data['markdown'].toString()));
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('GitHub Issue 초안을 복사했습니다.')),
        );
      }
    } catch (error) {
      _setActionError(
        error,
        retry: () {
          copyIssue(index);
        },
      );
    }
  }

  @override
  Future<void> changeBaseline() async {
    final currentId = _report['id'];
    final candidates = _runs
        .where(
          (row) =>
              row['id'] != currentId &&
              row['status'] == 'completed' &&
              row['config']?['package'] == config['package'],
        )
        .toList();
    final selected = await showDialog<String>(
      context: context,
      builder: (context) => SimpleDialog(
        title: const Text('기준 테스트 변경'),
        children: [
          if (candidates.isEmpty)
            const Padding(
              padding: EdgeInsets.all(16),
              child: Text('같은 앱의 완료된 테스트가 없습니다.'),
            ),
          for (final row in candidates)
            SimpleDialogOption(
              onPressed: () => Navigator.pop(context, row['id']),
              child: Text(
                '${row['config']?['build_label'] ?? ''} · ${_scenarios[row['config']?['scenario']] ?? '테스트'} · ${shortId(row['id'])}',
              ),
            ),
        ],
      ),
    );
    if (!mounted || selected == null || _report['id'] != currentId) return;
    try {
      final result = await request(
        '/api/regression/baseline',
        body: {'run_id': currentId, 'base_id': selected},
      );
      await poll();
      if (mounted) await _showComparison(result);
    } catch (error) {
      _showErrorSnackBar(error);
    }
  }

  @override
  Future<void> chooseComparison() async {
    final baseId = _report['regression']?['base_id'];
    if (baseId == null) {
      await changeBaseline();
      return;
    }
    try {
      final result = await request(
        '/api/compare?base=$baseId&current=${_report['id']}',
      );
      if (mounted) await _showComparison(result);
    } catch (error) {
      _showErrorSnackBar(error);
    }
  }

  Future<void> _showComparison(Map<String, dynamic> result) async {
    final currentId = result['current']['id'];
    final reduction = result['duration_reduction_percent'] as num?;
    final verified = (result['resolved_verified'] as List? ?? [])
        .map((e) => e['key'])
        .toSet();
    final selection = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('빌드 회귀 비교'),
        content: SizedBox(
          width: 620,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${result['base']['config']?['build_label'] ?? shortId(result['base']['id'])} → ${result['current']['config']?['build_label'] ?? shortId(currentId)}',
                ),
                Text(result['comparable'] == true ? '동일 조건 비교' : '비교 조건 불일치'),
                for (final warning in result['warnings'] as List? ?? [])
                  Text(warning.toString()),
                const SizedBox(height: 12),
                Text(
                  '기준 ${seconds(result['base']['duration_ms'] as num?)} → 현재 ${seconds(result['current']['duration_ms'] as num?)}',
                ),
                if (reduction != null)
                  Text(
                    reduction < 0
                        ? '테스트 시간 ${reduction.abs()}% 증가'
                        : '테스트 시간 $reduction% 절감',
                  ),
                const SizedBox(height: 12),
                Text(
                  '체크포인트 누락: ${(result['checkpoint_changes']?['lost'] as List? ?? []).join(', ')}',
                ),
                Text(
                  '새로 확인: ${(result['checkpoint_changes']?['gained'] as List? ?? []).join(', ')}',
                ),
                for (final entry in {
                  'new': '신규 결함',
                  'repeated': '지속 결함',
                  'not_observed': '이번에 관찰되지 않음',
                  'resolved_verified': '재현 후 해결 확인',
                }.entries) ...[
                  const SizedBox(height: 12),
                  Text(
                    '${entry.value} · ${(result[entry.key] as List? ?? []).length}',
                    style: const TextStyle(fontWeight: FontWeight.bold),
                  ),
                  for (final item in result[entry.key] as List? ?? [])
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(item['title']?.toString() ?? '결함'),
                      subtitle: Text(
                        '${item['category'] ?? ''} · ${item['status'] ?? ''}${item['triage']?['severity'] != null ? ' · ${item['triage']['severity']}' : ''}',
                      ),
                      onTap: () => Navigator.pop(context, {
                        'action': 'view',
                        'item': item,
                      }),
                      trailing:
                          entry.key == 'not_observed' &&
                              !verified.contains(item['key']) &&
                              result['comparable'] == true
                          ? TextButton(
                              onPressed: () => Navigator.pop(context, {
                                'action': 'replay',
                                'item': item,
                              }),
                              child: const Text('재현 확인'),
                            )
                          : const Icon(Icons.chevron_right),
                    ),
                ],
                if ((result['triage_changes'] as List? ?? []).isNotEmpty)
                  Text(
                    '판정·심각도 변경 ${(result['triage_changes'] as List).length}건',
                  ),
              ],
            ),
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
    if (!mounted || selection == null) return;
    final item = Map<String, dynamic>.from(selection['item'] as Map);
    try {
      if (selection['action'] == 'replay') {
        if (result['current']['config']?['mode'] == 'gemini' &&
            !await _confirmGemini()) {
          return;
        }
        final report = await request(
          '/api/replay',
          body: {
            'run_id': item['run_id'],
            'finding_index': item['finding_index'],
            'regression_current_id': currentId,
          },
        );
        if (mounted) setState(() => openReport(report));
      } else {
        final data = await request('/api/state?id=${item['run_id']}');
        if (mounted) {
          setState(() {
            openReport(Map<String, dynamic>.from(data['report'] as Map));
            final indexes = [
              for (var i = 0; i < events.length; i++)
                if (events[i]['type'] == 'finding') i,
            ];
            final index = item['finding_index'] as int;
            if (index >= 0 && index < indexes.length) {
              _selectedEvent = indexes[index];
            }
          });
        }
      }
    } catch (error) {
      _showErrorSnackBar(error);
    }
  }

  @override
  String get _geminiLabel {
    if (_gemini['configured'] != true) return 'Gemini 설정';
    final model = _gemini['model']?.toString() ?? '';
    if (_geminiVerified == true) {
      return model.isEmpty ? 'Gemini 연결됨' : model;
    }
    if (_geminiVerified == false) return 'Gemini 연결 실패';
    return 'Gemini 키 확인 필요';
  }

  @override
  Future<bool> _testGeminiConnection({
    void Function(void Function())? dialogSetState,
    BuildContext? dialogContext,
  }) async {
    void update(VoidCallback fn) {
      if (mounted) setState(fn);
      if (dialogContext?.mounted == true) dialogSetState?.call(fn);
    }

    update(() {
      _geminiTesting = true;
      _geminiStatusMessage = '연결 확인 중…';
    });
    try {
      final data = await request('/api/gemini/test', body: {});
      final model = data['model']?.toString() ?? '';
      update(() {
        _geminiVerified = true;
        _geminiStatusMessage = '$model 연결 성공';
      });
      return true;
    } catch (error) {
      update(() {
        _geminiVerified = false;
        _geminiStatusMessage = userErrorMessage(error);
      });
      return false;
    } finally {
      update(() => _geminiTesting = false);
    }
  }
}
