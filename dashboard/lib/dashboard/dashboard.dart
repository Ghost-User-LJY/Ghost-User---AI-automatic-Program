import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:url_launcher/url_launcher.dart';

import '../apk_picker.dart';
import '../models/action_step.dart';
import '../theme/ghost_theme.dart';
import '../widgets/ai_click_marker.dart';
import 'api_errors.dart';
import 'metrics.dart';

part 'dashboard_actions.dart';
part 'dashboard_core.dart';
part 'dashboard_dialogs.dart';
part 'dashboard_overview.dart';
part 'dashboard_shell.dart';
part 'dashboard_workspace.dart';

const _clickPreviewDuration = Duration(milliseconds: 1400);

const _scenarios = {
  'custom': '사용자 지정 시나리오',
  'general': '일반 탐색',
  'search': '검색 · 필터',
  'detail': '상품 상세',
  'comparison': '비교 · 제한',
  'search_edge': '검색 경계 입력',
  'form': '폼 · 입력 검증',
  'accessibility': '접근성 · 레이아웃',
  'offline': '오프라인 동작',
};

const _profiles = {
  'normal': '기본 환경',
  'compact': '작은 화면',
  'large_text': '글자 크기 135%',
  'offline': '네트워크 끊김',
};

const _navigation = [
  (Icons.space_dashboard_outlined, '테스트 결과'),
  (Icons.add_circle_outline, '새 테스트'),
  (Icons.history, '테스트 기록'),
  (Icons.bug_report_outlined, '발견된 결함'),
];

class Dashboard extends StatefulWidget {
  const Dashboard({super.key, this.onToggleTheme});

  final void Function(Brightness currentBrightness)? onToggleTheme;

  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard>
    with
        _DashboardCore,
        _DashboardActions,
        _DashboardDialogs,
        _DashboardOverview,
        _DashboardShell,
        _DashboardWorkspace {}
