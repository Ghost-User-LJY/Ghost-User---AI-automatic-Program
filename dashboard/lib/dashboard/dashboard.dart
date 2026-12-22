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
part 'dashboard_privacy.dart';
part 'dashboard_overview.dart';
part 'dashboard_shell.dart';
part 'dashboard_workspace.dart';

const _clickPreviewDuration = Duration(milliseconds: 1400);
const _avdBootTimeout = Duration(minutes: 4);

const _eventFilters = {
  'all': '전체',
  'step': '행동',
  'review': 'AI 판단',
  'findings': '모든 결함',
  'suspected': '검토할 결함',
  'confirmed': '확인된 결함',
};

const _scenarios = {
  'custom': '사용자 지정 시나리오',
  'general': '일반 탐색',
  'search': '검색 · 필터',
  'detail': '상세 화면',
  'comparison': '비교 · 제한',
  'search_edge': '검색 경계 입력',
  'form': '폼 · 입력 검증',
  'accessibility': '접근성 · 레이아웃',
  'offline': '오프라인 동작',
};

const _scenarioInfo = {
  'custom': (
    description: '입력한 테스트 목표를 Gemini가 따라가며 화면을 확인합니다.',
    checkpoints: ['입력한 목표 확인'],
  ),
  'general': (
    description: '정해진 시나리오 없이 새 화면과 레이아웃을 탐색합니다.',
    checkpoints: ['새 화면 이동', '레이아웃 검토'],
  ),
  'search': (
    description: '검색어 입력 반영, 결과·빈 상태, 초기화, 필터 선택을 확인합니다.',
    checkpoints: ['검색어 입력 반영', '검색 결과·빈 상태 확인', '검색 초기화', '필터 선택 상태 확인'],
  ),
  'detail': (
    description: '항목 상세 화면을 열고 스크롤·구성·뒤로가기를 확인합니다.',
    checkpoints: ['상세 열기', '스크롤', '이전 화면 복귀'],
  ),
  'comparison': (
    description: '비교 선택·해제, 최대 선택 제한, 비교 결과를 확인합니다.',
    checkpoints: ['비교 선택', '최대 선택 제한', '비교 결과 확인', '비교 제거'],
  ),
  'search_edge': (
    description: '짧은 검색어, 긴 검색어, 숫자 검색어와 초기화를 확인합니다.',
    checkpoints: ['짧은 검색어 입력', '긴 검색어 입력', '숫자 검색어 입력', '검색 초기화'],
  ),
  'form': (
    description: '필수 입력, 입력 검증, 키보드·레이아웃을 확인합니다.',
    checkpoints: ['폼 화면', '입력 검증', '키보드·레이아웃'],
  ),
  'accessibility': (
    description: '글자 크기, 잘림, 대비, 스크롤, 화면 이동을 확인합니다.',
    checkpoints: ['글자·컨트롤', '스크롤', '화면 이동'],
  ),
  'offline': (
    description: '네트워크가 없을 때의 로딩·캐시·오류·재시도를 확인합니다.',
    checkpoints: ['오프라인 상태', '오류·캐시 피드백', '안전한 이동'],
  ),
};

const _modeCapabilities = {
  'local': 'API 키 없이 탭·스크롤·뒤로가기로 화면을 탐색하고 새 충돌(FATAL EXCEPTION)을 확인합니다. UI·기능 판정과 시나리오 체크포인트는 확인하지 않습니다.',
  'gemini': '화면 비교로 UI 겹침·잘림·기능 불일치 의심 결함을 찾고 시나리오 체크포인트와 사용자 지정 목표를 확인합니다. 검색 입력 반영은 자동으로 점검합니다.',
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
  const Dashboard({super.key, this.onToggleTheme, this.client});

  final void Function(Brightness currentBrightness)? onToggleTheme;
  final http.Client? client;

  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard>
    with
        _DashboardCore,
        _DashboardActions,
        _DashboardDialogs,
        _DashboardPrivacy,
        _DashboardOverview,
        _DashboardShell,
        _DashboardWorkspace {}
