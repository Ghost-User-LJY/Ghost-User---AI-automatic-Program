import 'package:flutter_test/flutter_test.dart';
import 'package:ghost_user/dashboard/metrics.dart';

void main() {
  group('countVisitedScreens', () {
    test('counts unique screens from local step events without reviews', () {
      final events = [
        {'type': 'step', 'screen': 'home'},
        {'type': 'step', 'screen': 'detail'},
        {'type': 'step', 'screen': 'detail'},
        {'type': 'performance', 'screen': 'ignored'},
        {'type': 'step', 'screen': ''},
        {'type': 'step', 'screen': null},
      ];
      expect(countVisitedScreens(events), 2);
    });

    test('combines review and step screens into one count', () {
      final events = [
        {'type': 'review', 'screen': 'home'},
        {'type': 'step', 'screen': 'detail'},
        {'type': 'review', 'screen': 'detail'},
        {'type': 'finding', 'screen': 'detail'},
        {'type': 'review', 'screen': 'checkout'},
      ];
      expect(countVisitedScreens(events), 3);
    });

    test('returns zero for empty events', () {
      expect(countVisitedScreens(const []), 0);
    });
  });

  group('estimateRemainingMs', () {
    test('extrapolates remaining steps from elapsed pace', () {
      expect(
        estimateRemainingMs(
          elapsedMs: 27500,
          completedSteps: 4,
          actionLimit: 10,
        ),
        41250,
      );
    });

    test('returns zero before the first step or when finished', () {
      expect(
        estimateRemainingMs(
          elapsedMs: 5000,
          completedSteps: 0,
          actionLimit: 10,
        ),
        0,
      );
      expect(
        estimateRemainingMs(
          elapsedMs: 60000,
          completedSteps: 10,
          actionLimit: 10,
        ),
        0,
      );
      expect(
        estimateRemainingMs(
          elapsedMs: 60000,
          completedSteps: 12,
          actionLimit: 10,
        ),
        0,
      );
    });

    test('returns zero when elapsed time is not positive', () {
      expect(
        estimateRemainingMs(elapsedMs: 0, completedSteps: 2, actionLimit: 10),
        0,
      );
    });
  });

  group('timeSavedPercent', () {
    test('computes reduction against manual test duration', () {
      expect(
        timeSavedPercent(elapsedMs: 37674, manualSeconds: 120),
        closeTo(68.605, 0.001),
      );
    });

    test('returns null for missing or invalid manual time', () {
      expect(timeSavedPercent(elapsedMs: 37674), isNull);
      expect(timeSavedPercent(elapsedMs: 37674, manualSeconds: 0), isNull);
      expect(timeSavedPercent(elapsedMs: 37674, manualSeconds: -10), isNull);
      expect(timeSavedPercent(elapsedMs: 0, manualSeconds: 120), isNull);
      expect(
        timeSavedPercent(elapsedMs: 37674, manualSeconds: double.nan),
        isNull,
      );
    });
  });

  group('estimatedCostUsd', () {
    test('computes cost from recorded input and output tokens', () {
      expect(
        estimatedCostUsd(
          inputTokens: 18463,
          outputTokens: 672,
          inputRate: 0.3,
          outputRate: 2.5,
        ),
        closeTo(0.0072189, 1e-12),
      );
    });

    test('returns zero for zero rates', () {
      expect(
        estimatedCostUsd(
          inputTokens: 1000,
          outputTokens: 500,
          inputRate: 0,
          outputRate: 0,
        ),
        0,
      );
    });

    test('returns null for missing or invalid rates', () {
      expect(estimatedCostUsd(inputTokens: 100, outputTokens: 10), isNull);
      expect(
        estimatedCostUsd(
          inputTokens: 100,
          outputTokens: 10,
          inputRate: -0.3,
          outputRate: 2.5,
        ),
        isNull,
      );
      expect(
        estimatedCostUsd(
          inputTokens: 100,
          outputTokens: 10,
          inputRate: 0.3,
          outputRate: double.infinity,
        ),
        isNull,
      );
    });
  });
}
