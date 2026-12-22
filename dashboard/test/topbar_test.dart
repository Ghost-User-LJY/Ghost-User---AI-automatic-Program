import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ghost_user/app.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

http.Response jsonResponse(Map<String, dynamic> body, [int status = 200]) =>
    http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

MockClient _client({required bool connected}) => MockClient((request) async {
  switch (request.url.path) {
    case '/api/devices':
      return jsonResponse({
        'devices': ['emulator-5554'],
      });
    case '/api/state':
      if (!connected) {
        return jsonResponse({'error': 'server offline'}, 503);
      }
      return jsonResponse({
        'report': {
          'id': 'run-12345678',
          'status': 'running',
          'events': [],
          'config': {'package': 'com.example.app', 'max_steps': 10},
        },
        'runs': [],
        'gemini': {'configured': true, 'model': 'gemini-3.5-flash-lite'},
      });
    default:
      return jsonResponse({
        'error': 'unexpected ${request.method} ${request.url.path}',
      }, 404);
  }
});

MockClient _completedClient() => MockClient((request) async {
  switch (request.url.path) {
    case '/api/devices':
      return jsonResponse({
        'devices': ['emulator-5554'],
      });
    case '/api/state':
      return jsonResponse({
        'report': {
          'id': 'demo-024',
          'status': 'completed',
          'duration_ms': 102000,
          'config': {'package': 'com.example.app', 'max_steps': 10},
          'events': [
            {
              'type': 'step',
              'number': 1,
              'kind': 'tap',
              'screen': 'notes',
              'target': {
                'id': 1,
                'label': '검색',
                'x': 10,
                'y': 10,
                'kind': 'tap',
              },
              'expected': '검색 화면이 열린다',
            },
            {
              'type': 'review',
              'number': 2,
              'after_step': 1,
              'screen': 'search',
              'outcome': '검색 화면으로 이동함',
              'message': '검색 화면으로 이동함',
              'decision_ms': 1000,
            },
            {
              'type': 'finding',
              'status': 'suspected',
              'title': '버튼과 안내 문구가 겹쳐 보임',
              'message': '겹쳐 보입니다.',
              'step': 1,
            },
          ],
        },
        'runs': [],
        'gemini': {'configured': false, 'model': 'gemini-3.5-flash-lite'},
      });
    default:
      return jsonResponse({
        'error': 'unexpected ${request.method} ${request.url.path}',
      }, 404);
  }
});

Future<void> _pumpAt(
  WidgetTester tester,
  double width,
  http.Client client,
) async {
  tester.view.physicalSize = Size(width, 900);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(GhostUserApp(client: client));
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 50));
}

void main() {
  testWidgets('narrow top bar keeps statuses accessible while running', (
    tester,
  ) async {
    final semantics = tester.ensureSemantics();

    for (final width in [430.0, 360.0, 320.0]) {
      final client = _client(connected: true);
      await _pumpAt(tester, width, client);

      expect(find.text('Ghost User'), findsOneWidget, reason: 'width $width');
      expect(find.byTooltip('엔진 연결됨'), findsOneWidget, reason: 'width $width');
      expect(
        find.bySemanticsLabel('엔진 연결됨'),
        findsOneWidget,
        reason: 'width $width',
      );
      expect(find.byTooltip('테스트 중지'), findsOneWidget, reason: 'width $width');
      expect(find.byTooltip('기기·앱 설정'), findsOneWidget, reason: 'width $width');
      expect(
        find.byTooltip('Gemini 키 확인 필요 · 설정 열기'),
        findsOneWidget,
        reason: 'width $width',
      );
      expect(
        find.bySemanticsLabel('Gemini 상태: Gemini 키 확인 필요'),
        findsOneWidget,
        reason: 'width $width',
      );
      expect(
        find.text('연결됨'),
        width >= 400 ? findsOneWidget : findsNothing,
        reason: 'width $width',
      );
      expect(
        find.text('확인 필요'),
        width >= 400 ? findsOneWidget : findsNothing,
        reason: 'width $width',
      );
      expect(tester.takeException(), isNull, reason: 'width $width');

      await tester.pumpWidget(const SizedBox());
      client.close();
    }
    semantics.dispose();
  });

  testWidgets('narrow top bar labels a lost engine connection', (tester) async {
    final client = _client(connected: false);
    await _pumpAt(tester, 430, client);

    expect(find.byTooltip('엔진 연결 끊김'), findsOneWidget);
    expect(find.bySemanticsLabel('엔진 연결 끊김'), findsOneWidget);
    expect(find.byTooltip('Gemini 미설정 · 설정 열기'), findsOneWidget);
    expect(find.text('연결 끊김'), findsOneWidget);
    expect(tester.takeException(), isNull);

    await tester.pumpWidget(const SizedBox());
    client.close();
  });

  testWidgets('desktop actions share one style and expose one settings entry', (
    tester,
  ) async {
    for (final width in [1440.0, 1200.0]) {
      final client = _completedClient();
      await _pumpAt(tester, width, client);

      expect(find.byType(NavigationBar), findsNothing);
      expect(find.byTooltip('기기·앱 설정'), findsNothing, reason: '$width');
      expect(find.text('기기·앱 설정'), findsOneWidget, reason: '$width');
      for (final label in ['HTML 보고서', '재실행', '결과 ZIP', '빌드 비교']) {
        expect(
          find.ancestor(
            of: find.text(label),
            matching: find.byType(TextButton),
          ),
          findsOneWidget,
          reason: '$label at $width',
        );
      }
      expect(find.byTooltip('기록 필터'), findsOneWidget, reason: '$width');
      expect(find.byType(DropdownButtonFormField<String>), findsNothing);
      expect(tester.takeException(), isNull, reason: '$width');

      await tester.pumpWidget(const SizedBox());
      client.close();
    }
  });

  testWidgets('record filter opens as a compact menu and filters findings', (
    tester,
  ) async {
    final client = _completedClient();
    await _pumpAt(tester, 1440, client);

    await tester.tap(find.byTooltip('기록 필터'));
    await tester.pumpAndSettle();
    for (final label in ['행동', 'AI 판단', '모든 결함', '검토할 결함', '확인된 결함']) {
      expect(find.text(label), findsOneWidget);
    }

    await tester.tap(find.text('모든 결함'));
    await tester.pumpAndSettle();
    expect(find.text('모든 결함'), findsOneWidget);
    expect(find.text('의심'), findsOneWidget);
    expect(find.text('버튼과 안내 문구가 겹쳐 보임'), findsOneWidget);
    expect(tester.takeException(), isNull);

    await tester.pumpWidget(const SizedBox());
    client.close();
  });
}
