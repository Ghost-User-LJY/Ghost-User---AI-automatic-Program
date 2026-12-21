/// 실행 통계와 화면 수를 계산하는 순수 함수.
int countVisitedScreens(Iterable<Map<String, dynamic>> events) {
  final screens = <String>{};
  for (final event in events) {
    if (event['type'] != 'step' && event['type'] != 'review') continue;
    final screen = event['screen'];
    if (screen is String && screen.isNotEmpty) screens.add(screen);
  }
  return screens.length;
}

int estimateRemainingMs({
  required int elapsedMs,
  required int completedSteps,
  required int actionLimit,
}) {
  final remainingSteps = actionLimit - completedSteps;
  if (elapsedMs <= 0 || completedSteps <= 0 || remainingSteps <= 0) return 0;
  return (elapsedMs / completedSteps * remainingSteps).round();
}

double? timeSavedPercent({required int elapsedMs, double? manualSeconds}) {
  if (elapsedMs <= 0 ||
      manualSeconds == null ||
      !manualSeconds.isFinite ||
      manualSeconds <= 0) {
    return null;
  }
  return (1 - elapsedMs / 1000 / manualSeconds) * 100;
}

double? estimatedCostUsd({
  required int inputTokens,
  required int outputTokens,
  double? inputRate,
  double? outputRate,
}) {
  if (inputRate == null ||
      outputRate == null ||
      !inputRate.isFinite ||
      !outputRate.isFinite ||
      inputRate < 0 ||
      outputRate < 0) {
    return null;
  }
  return (inputTokens * inputRate + outputTokens * outputRate) / 1000000;
}
