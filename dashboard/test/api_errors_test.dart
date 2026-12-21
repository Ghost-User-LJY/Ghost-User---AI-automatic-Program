import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ghost_user/dashboard/api_errors.dart';
import 'package:http/http.dart' as http;

void main() {
  group('userErrorMessage', () {
    test('removes technical exception prefixes from plain exceptions', () {
      expect(userErrorMessage(Exception('서버 요청 실패')), '서버 요청 실패');
      expect(userErrorMessage(Exception('Exception: 중첩된 오류')), '중첩된 오류');
    });

    test('returns ApiException messages as user-facing text', () {
      const error = ApiException('Gemini API 키가 설정되지 않았습니다.', statusCode: 400);
      expect(userErrorMessage(error), 'Gemini API 키가 설정되지 않았습니다.');
    });

    test('explains connection, timeout, and response problems', () {
      expect(
        userErrorMessage(http.ClientException('XMLHttpRequest error')),
        connectionErrorMessage,
      );
      expect(
        userErrorMessage(Exception('Failed to fetch')),
        connectionErrorMessage,
      );
      expect(userErrorMessage(TimeoutException('slow')), timeoutErrorMessage);
      expect(
        userErrorMessage(const FormatException('invalid json')),
        responseErrorMessage,
      );
    });

    test('never exposes Exception: in the fallback message', () {
      final message = userErrorMessage(Exception(''));
      expect(message, fallbackErrorMessage);
      expect(message, isNot(contains('Exception:')));
    });
  });

  group('apiErrorMessage', () {
    test('keeps specific server error details', () {
      expect(
        apiErrorMessage(400, '최대 행동 수는 1에서 100 사이여야 합니다.'),
        '최대 행동 수는 1에서 100 사이여야 합니다.',
      );
    });

    test('replaces generic HTTP text with actionable guidance', () {
      expect(apiErrorMessage(404, 'Not found'), contains('찾을 수 없습니다'));
      expect(
        apiErrorMessage(500, 'Internal Server Error'),
        contains('HTTP 500'),
      );
      expect(apiErrorMessage(401, 'Unauthorized'), contains('권한'));
      expect(
        apiErrorMessage(404, 'Exception: Not found'),
        isNot(contains('Exception:')),
      );
    });
  });
}
