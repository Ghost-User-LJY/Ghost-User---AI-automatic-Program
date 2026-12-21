import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ghost_user/app.dart';
import 'package:ghost_user/widgets/ai_click_marker.dart';

void main() {
  testWidgets('AI click pulse fades and keeps its center visible', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(home: Center(child: AiClickMarker(animated: true))),
    );
    final pulse = find.descendant(
      of: find.byType(AiClickMarker),
      matching: find.byType(Opacity),
    );
    expect(tester.widget<Opacity>(pulse).opacity, 1);
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.widget<Opacity>(pulse).opacity, closeTo(0.5, 0.01));
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.widget<Opacity>(pulse).opacity, 0);
    expect(find.byType(AiClickMarker), findsOneWidget);
  });

  testWidgets('dashboard shows exploration controls at narrow width', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(430, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const GhostUserApp());
    expect(find.text('Ghost User'), findsOneWidget);
    expect(find.text('새 테스트 만들기'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('새 테스트 만들기'));
    await tester.pump();
    expect(find.text('새 테스트 설정'), findsOneWidget);
    expect(find.text('고급 설정'), findsOneWidget);
    expect(find.text('사용자 유형'), findsNothing);
    await tester.ensureVisible(find.text('고급 설정'));
    await tester.tap(find.text('고급 설정'));
    await tester.pump();
    expect(find.text('사용자 유형'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('desktop workspace is responsive', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const GhostUserApp());
    expect(find.text('단계별 화면 캡처'), findsOneWidget);
    expect(find.text('탐색 기록'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('integrated dialogs and theme toggle work', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const GhostUserApp());

    await tester.tap(find.byTooltip('다크 모드로 전환'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('라이트 모드로 전환'), findsOneWidget);

    await tester.tap(find.text('Gemini 설정'));
    await tester.pumpAndSettle();
    expect(find.text('Gemini API 설정'), findsOneWidget);
    await tester.tap(find.text('닫기'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('기기·앱 설정'));
    await tester.pumpAndSettle();
    expect(
      find.descendant(
        of: find.byType(AlertDialog),
        matching: find.text('기기·앱 설정'),
      ),
      findsOneWidget,
    );
    await tester.tap(find.text('적용하고 닫기'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });
}
