part of 'dashboard.dart';

// Gemini 설정·기기 설정 대화상자.
mixin _DashboardDialogs on _DashboardCore {
  @override
  Future<bool> _confirmGemini() async {
    if (_geminiConsent) return true;
    final accepted = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Gemini 데이터 전송 동의'),
        content: const Text(
          '테스트 앱 화면, UI 정보, 행동 기록을 Google Gemini API로 전송합니다. 인식 가능한 민감 정보는 자동으로 가리지만 합성 테스트 데이터를 사용해 주세요.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('동의하고 실행'),
          ),
        ],
      ),
    );
    _geminiConsent = accepted == true;
    return _geminiConsent;
  }

  @override
  Future<void> showGeminiDialog() async {
    final p = GhostPalette.of(context);
    final keyController = TextEditingController();
    final modelController = TextEditingController(
      text: _gemini['model']?.toString() ?? 'gemini-3.5-flash-lite',
    );
    var showForm = _gemini['configured'] != true;
    var saving = false;
    String? localError = _gemini['storage_error'] == null
        ? null
        : userErrorMessage(_gemini['storage_error']!);

    await showDialog<void>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) {
          final configured = _gemini['configured'] == true;
          final model = _gemini['model']?.toString() ?? '';
          final statusTitle = !configured
              ? '키 설정 필요'
              : _geminiVerified == true
              ? '연결됨'
              : _geminiVerified == false
              ? '연결 실패'
              : '키 저장됨 · 연결 미확인';
          final statusColor = _geminiVerified == true
              ? p.success
              : _geminiVerified == false
              ? p.confirmedDefect
              : p.muted;
          return AlertDialog(
            title: Row(
              children: [
                const Expanded(child: Text('Gemini API 설정')),
                IconButton(
                  tooltip: '닫기',
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.close, size: 20),
                ),
              ],
            ),
            content: SizedBox(
              width: 500,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: p.screenSurface,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: p.line),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            _geminiVerified == true
                                ? Icons.check_circle
                                : _geminiVerified == false
                                ? Icons.error_outline
                                : Icons.key_outlined,
                            size: 18,
                            color: statusColor,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  statusTitle,
                                  style: TextStyle(
                                    fontWeight: FontWeight.w600,
                                    color: statusColor,
                                  ),
                                ),
                                if (configured && model.isNotEmpty)
                                  Text(
                                    '모델 · $model',
                                    style: TextStyle(
                                      fontSize: 12,
                                      color: p.muted,
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          OutlinedButton(
                            onPressed: !configured || _geminiTesting
                                ? null
                                : () => _testGeminiConnection(
                                    dialogSetState: setDialogState,
                                    dialogContext: context,
                                  ),
                            child: Text(_geminiTesting ? '확인 중…' : '연결 테스트'),
                          ),
                        ],
                      ),
                    ),
                    if (_geminiStatusMessage != null) ...[
                      const SizedBox(height: 8),
                      Text(
                        _geminiStatusMessage!,
                        style: TextStyle(fontSize: 13, color: statusColor),
                      ),
                    ],
                    if (localError != null) ...[
                      const SizedBox(height: 8),
                      Text(
                        localError!,
                        style: TextStyle(
                          fontSize: 13,
                          color: p.confirmedDefect,
                        ),
                      ),
                    ],
                    const SizedBox(height: 16),
                    Text(
                      'API 키는 macOS Keychain에 저장되며 서버를 재시작해도 복원됩니다.',
                      style: TextStyle(fontSize: 13, color: p.muted),
                    ),
                    const SizedBox(height: 10),
                    if (configured && !showForm)
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          OutlinedButton(
                            onPressed: () =>
                                setDialogState(() => showForm = true),
                            child: const Text('키 변경'),
                          ),
                          OutlinedButton(
                            style: OutlinedButton.styleFrom(
                              foregroundColor: p.confirmedDefect,
                              side: BorderSide(
                                color: p.confirmedDefect.withValues(
                                  alpha: 0.45,
                                ),
                              ),
                            ),
                            onPressed: saving
                                ? null
                                : () async {
                                    setDialogState(() {
                                      saving = true;
                                      localError = null;
                                    });
                                    try {
                                      final data = await request(
                                        '/api/gemini/forget',
                                        body: {},
                                      );
                                      if (!mounted) return;
                                      setState(() {
                                        _gemini = data;
                                        _geminiVerified = null;
                                        _geminiStatusMessage =
                                            '저장된 API 키를 삭제했습니다.';
                                      });
                                      if (!context.mounted) return;
                                      setDialogState(() {
                                        saving = false;
                                        showForm = true;
                                      });
                                    } catch (error) {
                                      if (!context.mounted) return;
                                      setDialogState(() {
                                        saving = false;
                                        localError = userErrorMessage(error);
                                      });
                                    }
                                  },
                            child: const Text('저장된 키 삭제'),
                          ),
                        ],
                      ),
                    if (showForm) ...[
                      TextField(
                        controller: keyController,
                        obscureText: true,
                        decoration: const InputDecoration(
                          labelText: 'Gemini API 키',
                          hintText: 'API 키 붙여넣기',
                        ),
                      ),
                      const SizedBox(height: 16),
                      TextField(
                        controller: modelController,
                        decoration: const InputDecoration(labelText: '모델 ID'),
                      ),
                      const SizedBox(height: 12),
                      FilledButton(
                        onPressed: saving
                            ? null
                            : () async {
                                final key = keyController.text.trim();
                                final model = modelController.text.trim();
                                if (key.isEmpty || model.isEmpty) {
                                  setDialogState(
                                    () =>
                                        localError = 'API 키와 모델 ID를 모두 입력하세요.',
                                  );
                                  return;
                                }
                                setDialogState(() {
                                  saving = true;
                                  localError = null;
                                });
                                try {
                                  final data = await request(
                                    '/api/gemini',
                                    body: {'key': key, 'model': model},
                                  );
                                  if (!mounted) return;
                                  if (context.mounted) keyController.clear();
                                  setState(() {
                                    _gemini = data;
                                    _geminiVerified = null;
                                    _geminiStatusMessage =
                                        'API 키를 저장했습니다. 연결 테스트로 확인하세요.';
                                  });
                                  if (!context.mounted) return;
                                  setDialogState(() {
                                    saving = false;
                                    showForm = false;
                                  });
                                } catch (error) {
                                  if (!context.mounted) return;
                                  setDialogState(() {
                                    saving = false;
                                    localError = userErrorMessage(error);
                                  });
                                }
                              },
                        child: Text(saving ? '저장 중…' : 'API 키 저장'),
                      ),
                    ],
                    const SizedBox(height: 8),
                    Align(
                      alignment: Alignment.centerLeft,
                      child: TextButton.icon(
                        onPressed: () => launchUrl(
                          Uri.parse('https://aistudio.google.com/apikey'),
                          webOnlyWindowName: '_blank',
                        ),
                        icon: const Icon(Icons.open_in_new, size: 16),
                        label: const Text('Google AI Studio에서 API 키 발급'),
                      ),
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
          );
        },
      ),
    );
    keyController.dispose();
    modelController.dispose();
  }

  @override
  Future<void> showDeviceSetupDialog() async {
    final p = GhostPalette.of(context);
    final packageController = TextEditingController(text: _package.text);
    var selectedSerial = _selectedDevices.firstWhere(
      _devices.contains,
      orElse: () => _devices.isNotEmpty ? _devices.first : '',
    );
    var selectedMode = _mode;
    var packageVerified =
        selectedSerial.isNotEmpty &&
        _verifiedPackages[selectedSerial] == packageController.text.trim();
    var busy = false;
    String? deviceStatus;
    var deviceError = false;
    String? appStatus;
    var appError = false;

    await showDialog<void>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) {
          final deviceReady = selectedSerial.isNotEmpty;
          final keyReady =
              selectedMode == 'local' || _gemini['configured'] == true;
          return AlertDialog(
            title: Row(
              children: [
                const Expanded(child: Text('기기·앱 설정')),
                IconButton(
                  tooltip: '닫기',
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.close, size: 20),
                ),
              ],
            ),
            content: SizedBox(
              width: 560,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        Chip(
                          avatar: Icon(
                            deviceReady
                                ? Icons.check_circle
                                : Icons.radio_button_unchecked,
                            size: 16,
                            color: deviceReady ? p.success : p.muted,
                          ),
                          label: const Text('1. 기기 연결'),
                        ),
                        Chip(
                          avatar: Icon(
                            packageVerified
                                ? Icons.check_circle
                                : Icons.radio_button_unchecked,
                            size: 16,
                            color: packageVerified ? p.success : p.muted,
                          ),
                          label: const Text('2. 앱 설치 확인'),
                        ),
                        Chip(
                          avatar: Icon(
                            keyReady
                                ? Icons.check_circle
                                : Icons.radio_button_unchecked,
                            size: 16,
                            color: keyReady ? p.success : p.muted,
                          ),
                          label: const Text('3. 탐색 방식'),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        const Expanded(
                          child: Text(
                            '에뮬레이터 연결',
                            style: TextStyle(fontWeight: FontWeight.w700),
                          ),
                        ),
                        TextButton.icon(
                          onPressed: busy
                              ? null
                              : () async {
                                  final refreshed = await refreshDevices();
                                  if (!mounted || !context.mounted) return;
                                  setDialogState(() {
                                    if (!refreshed) {
                                      deviceError = true;
                                      deviceStatus =
                                          _error ??
                                          '기기 목록을 불러오지 못했습니다. 다시 시도해 주세요.';
                                      return;
                                    }
                                    deviceError = false;
                                    if (!_devices.contains(selectedSerial)) {
                                      selectedSerial = _devices.isNotEmpty
                                          ? _devices.first
                                          : '';
                                    }
                                    deviceStatus = _devices.isEmpty
                                        ? 'Android Studio Device Manager에서 에뮬레이터를 시작하세요.'
                                        : '${_devices.length}개 연결됨';
                                  });
                                },
                          icon: const Icon(Icons.refresh, size: 17),
                          label: const Text('연결 확인'),
                        ),
                      ],
                    ),
                    if (_devices.isNotEmpty && !deviceError)
                      DropdownButtonFormField<String>(
                        key: ValueKey('setup-serial/$selectedSerial'),
                        initialValue: _devices.contains(selectedSerial)
                            ? selectedSerial
                            : null,
                        decoration: const InputDecoration(
                          labelText: '테스트 에뮬레이터',
                        ),
                        items: [
                          for (final d in _devices)
                            DropdownMenuItem(value: d, child: Text(d)),
                        ],
                        onChanged: busy
                            ? null
                            : (v) => setDialogState(() {
                                selectedSerial = v ?? '';
                                packageVerified = false;
                              }),
                      )
                    else
                      Text(
                        deviceStatus ?? '연결된 에뮬레이터가 없습니다.',
                        style: TextStyle(
                          fontSize: 13,
                          color: deviceError ? p.confirmedDefect : p.muted,
                        ),
                      ),
                    const SizedBox(height: 16),
                    const Text(
                      '테스트 앱 설치 및 확인',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 16),
                    TextField(
                      controller: packageController,
                      onChanged: (_) =>
                          setDialogState(() => packageVerified = false),
                      decoration: const InputDecoration(
                        labelText: '설치된 패키지 이름',
                        hintText: 'com.example.app',
                      ),
                    ),
                    const SizedBox(height: 16),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        OutlinedButton.icon(
                          onPressed: busy || selectedSerial.isEmpty
                              ? null
                              : () async {
                                  final pkg = packageController.text.trim();
                                  if (pkg.isEmpty) {
                                    setDialogState(() {
                                      appStatus = '패키지 이름을 입력하세요.';
                                      appError = true;
                                    });
                                    return;
                                  }
                                  setDialogState(() {
                                    busy = true;
                                    appStatus = '설치 확인 중…';
                                    appError = false;
                                  });
                                  try {
                                    final data = await request(
                                      '/api/package?serial=${Uri.encodeQueryComponent(selectedSerial)}&package=${Uri.encodeQueryComponent(pkg)}',
                                    );
                                    if (!mounted || !context.mounted) return;
                                    final installed = data['installed'] == true;
                                    setDialogState(() {
                                      packageVerified = installed;
                                      appStatus = installed
                                          ? '설치된 패키지 확인 완료'
                                          : '선택한 기기에 앱이 설치되어 있지 않습니다.';
                                      appError = !installed;
                                    });
                                    if (installed) {
                                      setState(() {
                                        _package.text = pkg;
                                        _selectedDevices
                                          ..clear()
                                          ..add(selectedSerial);
                                        _verifiedPackages[selectedSerial] = pkg;
                                      });
                                    }
                                  } catch (error) {
                                    if (!context.mounted) return;
                                    setDialogState(() {
                                      appStatus = userErrorMessage(error);
                                      appError = true;
                                    });
                                  } finally {
                                    if (context.mounted) {
                                      setDialogState(() => busy = false);
                                    }
                                  }
                                },
                          icon: const Icon(Icons.verified_outlined, size: 17),
                          label: const Text('설치 확인'),
                        ),
                        FilledButton.icon(
                          onPressed: busy || selectedSerial.isEmpty
                              ? null
                              : () async {
                                  final picked = await pickApkFile();
                                  if (picked == null || !context.mounted) {
                                    return;
                                  }
                                  setDialogState(() {
                                    busy = true;
                                    appStatus = '${picked.name} 설치 중…';
                                    appError = false;
                                  });
                                  try {
                                    final data = await upload(
                                      '/api/apk/install?serial=${Uri.encodeQueryComponent(selectedSerial)}',
                                      bytes: picked.bytes,
                                      contentType: 'application/vnd.android.package-archive',
                                      timeout: const Duration(minutes: 3),
                                    );
                                    final pkg =
                                        data['package']?.toString() ?? '';
                                    if (!mounted || !context.mounted) return;
                                    packageController.text = pkg;
                                    setState(() {
                                      _package.text = pkg;
                                      _selectedDevices
                                        ..clear()
                                        ..add(selectedSerial);
                                      _verifiedPackages[selectedSerial] = pkg;
                                    });
                                    setDialogState(() {
                                      packageVerified = true;
                                      appStatus = '$pkg 설치 및 확인 완료';
                                      appError = false;
                                    });
                                  } catch (error) {
                                    if (!context.mounted) return;
                                    setDialogState(() {
                                      appStatus = userErrorMessage(error);
                                      appError = true;
                                    });
                                  } finally {
                                    if (context.mounted) {
                                      setDialogState(() => busy = false);
                                    }
                                  }
                                },
                          icon: const Icon(
                            Icons.install_mobile_outlined,
                            size: 17,
                          ),
                          label: const Text('APK 선택 및 설치'),
                        ),
                      ],
                    ),
                    if (appStatus != null) ...[
                      const SizedBox(height: 8),
                      Text(
                        appStatus!,
                        style: TextStyle(
                          fontSize: 12,
                          color: appError ? p.confirmedDefect : p.success,
                        ),
                      ),
                    ],
                    const SizedBox(height: 20),
                    const Text(
                      '탐색 방식',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 8),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(
                          value: 'local',
                          label: Text('규칙 기반 탐색'),
                          icon: Icon(Icons.touch_app_outlined, size: 17),
                        ),
                        ButtonSegment(
                          value: 'gemini',
                          label: Text('Gemini AI'),
                          icon: Icon(Icons.auto_awesome_outlined, size: 17),
                        ),
                      ],
                      selected: {selectedMode},
                      onSelectionChanged: busy
                          ? null
                          : (value) => setDialogState(
                              () => selectedMode = value.first,
                            ),
                    ),
                    const SizedBox(height: 8),
                    modeCapability(
                      'local',
                      '규칙 기반 탐색',
                      selected: selectedMode == 'local',
                    ),
                    modeCapability(
                      'gemini',
                      'Gemini AI',
                      selected: selectedMode == 'gemini',
                    ),
                    if (selectedMode == 'gemini' &&
                        _gemini['configured'] != true)
                      Text(
                        'Gemini API 키가 필요합니다. Gemini 설정에서 키를 저장하세요.',
                        style: TextStyle(
                          fontSize: 13,
                          color: p.confirmedDefect,
                        ),
                      ),
                    if (!deviceReady || !packageVerified || !keyReady) ...[
                      const SizedBox(height: 10),
                      Text(
                        !deviceReady
                            ? '에뮬레이터를 연결하고 선택하세요.'
                            : !packageVerified
                            ? '패키지 설치를 확인하면 설정을 적용할 수 있습니다.'
                            : 'Gemini API 키를 설정하거나 규칙 기반 탐색을 선택하세요.',
                        style: TextStyle(fontSize: 13, color: p.muted),
                      ),
                    ],
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () {
                  Navigator.pop(context);
                  showGeminiDialog();
                },
                child: const Text('Gemini 설정'),
              ),
              FilledButton(
                onPressed:
                    busy ||
                        selectedSerial.isEmpty ||
                        !packageVerified ||
                        !keyReady
                    ? null
                    : () {
                        final pkg = packageController.text.trim();
                        setState(() {
                          _package.text = pkg;
                          _mode = selectedMode;
                          _modeChosen = true;
                          _selectedDevices
                            ..clear()
                            ..add(selectedSerial);
                          _verifiedPackages[selectedSerial] = pkg;
                        });
                        Navigator.pop(context);
                      },
                child: const Text('적용하고 닫기'),
              ),
            ],
          );
        },
      ),
    );
    packageController.dispose();
  }
}
