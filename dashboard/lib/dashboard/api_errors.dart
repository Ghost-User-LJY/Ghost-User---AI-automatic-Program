import 'dart:async';

import 'package:http/http.dart' as http;

/// 서버가 돌려준 오류나 HTTP 상태를 사용자용 문장으로 바꾼다.
class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

const connectionErrorMessage =
    '로컬 서버에 연결할 수 없습니다. Ghost User 앱과 서버가 실행 중인지 확인한 뒤 다시 시도해 주세요.';
const timeoutErrorMessage = '서버가 제한 시간 안에 응답하지 않았습니다. 잠시 후 다시 시도해 주세요.';
const responseErrorMessage = '서버 응답을 해석할 수 없습니다. 앱과 서버 버전이 맞는지 확인해 주세요.';
const fallbackErrorMessage = '요청을 처리하지 못했습니다. 다시 시도해 주세요.';

final _errorPrefix = RegExp(
  r'^(?:[A-Za-z_][A-Za-z0-9_.]*)?(?:Exception|Error):\s*',
  caseSensitive: false,
);
final _connectionErrorText = RegExp(
  r'ClientException|SocketException|Failed host lookup|Connection refused|'
  r'Connection reset|Network is unreachable|Failed to fetch|'
  r'XMLHttpRequest error|Load failed|NetworkError',
  caseSensitive: false,
);
final _genericHttpError = RegExp(
  r'^(?:not found|bad request|internal server error|unauthorized|forbidden|'
  r'service unavailable|gateway timeout|method not allowed|'
  r'payload too large|http \d{3})$',
  caseSensitive: false,
);

/// `Exception: ` 같은 기술 접두사를 반복해서 제거한다.
String cleanErrorMessage(String raw) {
  var text = raw.trim();
  while (_errorPrefix.hasMatch(text)) {
    text = text.replaceFirst(_errorPrefix, '').trim();
  }
  return text;
}

/// HTTP 오류 응답의 본문과 상태 코드를 사용자용 문장으로 바꾼다.
String apiErrorMessage(int statusCode, Object? error) {
  final detail = cleanErrorMessage(error?.toString() ?? '');
  if (detail.isNotEmpty && !_genericHttpError.hasMatch(detail)) {
    return detail;
  }
  if (statusCode == 400) {
    return '요청 내용을 처리할 수 없습니다. 입력값을 확인한 뒤 다시 시도해 주세요.';
  }
  if (statusCode == 401 || statusCode == 403) {
    return '요청 권한이 없습니다. Gemini API 키나 서버 설정을 확인해 주세요.';
  }
  if (statusCode == 404) {
    return '요청한 정보를 서버에서 찾을 수 없습니다. 화면을 새로고침한 뒤 다시 시도해 주세요.';
  }
  if (statusCode == 408 || statusCode == 504) return timeoutErrorMessage;
  if (statusCode >= 500) {
    return '서버 내부 오류가 발생했습니다. (HTTP $statusCode) 잠시 후 다시 시도해 주세요.';
  }
  return '요청을 처리하지 못했습니다. (HTTP $statusCode) 다시 시도해 주세요.';
}

/// 대시보드에서 표시할 사용자용 오류 문장을 만든다.
String userErrorMessage(Object error) {
  if (error is ApiException) {
    final detail = cleanErrorMessage(error.message);
    if (detail.isNotEmpty) return detail;
    return apiErrorMessage(error.statusCode ?? 500, null);
  }
  if (error is TimeoutException) return timeoutErrorMessage;
  if (error is http.ClientException) return connectionErrorMessage;
  if (error is FormatException || error is TypeError) {
    return responseErrorMessage;
  }
  if (error is Error) return fallbackErrorMessage;
  final text = cleanErrorMessage(error.toString());
  if (text.isEmpty) return fallbackErrorMessage;
  if (_connectionErrorText.hasMatch(text)) return connectionErrorMessage;
  if (_genericHttpError.hasMatch(text)) return fallbackErrorMessage;
  return text;
}
