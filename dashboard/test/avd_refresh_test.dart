import 'dart:async';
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

void main() {
  testWidgets(
    'AVD boot completion refreshes devices and selects the new emulator',
    (tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final bootGate = Completer<void>();
      var deviceRequests = 0;
      var startRequests = 0;
      var booted = false;
      Map<String, dynamic>? startBody;
      final client = MockClient((request) async {
        switch (request.url.path) {
          case '/api/state':
            return jsonResponse({
              'report': {
                'status': 'idle',
                'events': [],
                'config': {'package': 'com.example.app'},
              },
              'runs': [],
              'gemini': {'configured': false, 'model': 'gemini-3.5-flash-lite'},
            });
          case '/api/devices':
            deviceRequests += 1;
            return jsonResponse({
              'devices': booted
                  ? ['emulator-5554', 'emulator-5556']
                  : <String>[],
            });
          case '/api/avds':
            return jsonResponse({
              'avds': ['Pixel_Test'],
            });
          case '/api/avds/start':
            startRequests += 1;
            startBody = jsonDecode(request.body) as Map<String, dynamic>;
            await bootGate.future;
            booted = true;
            return jsonResponse({
              'started': true,
              'name': 'Pixel_Test',
              'serial': 'emulator-5556',
              'booted': true,
            }, 202);
          default:
            return jsonResponse({
              'error': 'unexpected ${request.method} ${request.url.path}',
            }, 404);
        }
      });

      await tester.pumpWidget(GhostUserApp(client: client));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 20));
      expect(find.text('새 테스트 만들기'), findsOneWidget);
      expect(deviceRequests, 1);

      await tester.tap(find.text('새 테스트 만들기'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('새 테스트 설정'), findsOneWidget);

      await tester.tap(find.text('가상 기기 실행'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('Pixel_Test'), findsOneWidget);

      await tester.tap(find.text('Pixel_Test'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('Pixel_Test 부팅 완료를 기다리는 중…'), findsOneWidget);
      expect(startBody, {'name': 'Pixel_Test'});
      expect(deviceRequests, 1);

      bootGate.complete();
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      await tester.pump(const Duration(milliseconds: 100));

      expect(find.text('Pixel_Test 부팅 완료를 기다리는 중…'), findsNothing);
      expect(deviceRequests, 2);
      expect(find.text('emulator-5554'), findsOneWidget);
      expect(find.text('emulator-5556'), findsOneWidget);
      final oldChip = tester.widget<FilterChip>(
        find.ancestor(
          of: find.text('emulator-5554'),
          matching: find.byType(FilterChip),
        ),
      );
      final newChip = tester.widget<FilterChip>(
        find.ancestor(
          of: find.text('emulator-5556'),
          matching: find.byType(FilterChip),
        ),
      );
      expect(oldChip.selected, isFalse);
      expect(newChip.selected, isTrue);
      expect(find.text('Pixel_Test 부팅 완료 · emulator-5556'), findsOneWidget);
      expect(startRequests, 1);

      await tester.pumpWidget(const SizedBox());
      client.close();
    },
  );
}
