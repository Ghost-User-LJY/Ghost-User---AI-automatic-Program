import 'package:flutter/material.dart';

/// 한글은 음절 사이 어디서나 줄이 바뀔 수 있다. 단어 안 음절 사이에
/// U+2060(워드 조이너)를 넣어 줄바꿈이 공백에서만 일어나게 한다.
String keepAll(String text) => text
    .split('\n')
    .map(
      (line) => line
          .split(' ')
          .map((word) => word.runes.map(String.fromCharCode).join('\u2060'))
          .join(' '),
    )
    .join('\n');

class GhostPalette extends ThemeExtension<GhostPalette> {
  const GhostPalette({
    required this.ink,
    required this.accent,
    required this.canvas,
    required this.surface,
    required this.topBar,
    required this.topBarInk,
    required this.topBarMuted,
    required this.line,
    required this.muted,
    required this.selectedSurface,
    required this.screenSurface,
    required this.success,
    required this.suspectedDefect,
    required this.confirmedDefect,
  });

  final Color ink;
  final Color accent;
  final Color canvas;
  final Color surface;
  final Color topBar;
  final Color topBarInk;
  final Color topBarMuted;
  final Color line;
  final Color muted;
  final Color selectedSurface;
  final Color screenSurface;
  final Color success;
  final Color suspectedDefect;
  final Color confirmedDefect;

  static const light = GhostPalette(
    ink: Color(0xff22242a),
    accent: Color(0xff35383e),
    canvas: Color(0xfff4f4f5),
    surface: Color(0xffffffff),
    topBar: Color(0xff22242a),
    topBarInk: Color(0xffffffff),
    topBarMuted: Color(0xffe0e0e2),
    line: Color(0xffe0e0e2),
    muted: Color(0xff5b5e66),
    selectedSurface: Color(0xffe6e7e9),
    screenSurface: Color(0xffededee),
    success: Color(0xff15803d),
    suspectedDefect: Color(0xffc2410c),
    confirmedDefect: Color(0xffb42318),
  );

  static const dark = GhostPalette(
    ink: Color(0xfff1f2f4),
    accent: Color(0xffe4e5e9),
    canvas: Color(0xff121316),
    surface: Color(0xff1a1c21),
    topBar: Color(0xff0d0e11),
    topBarInk: Color(0xfff1f2f4),
    topBarMuted: Color(0xffa4a8b2),
    line: Color(0xff2b2e36),
    muted: Color(0xffa4a8b2),
    selectedSurface: Color(0xff272a32),
    screenSurface: Color(0xff101114),
    success: Color(0xff22c55e),
    suspectedDefect: Color(0xfffb923c),
    confirmedDefect: Color(0xfff87171),
  );

  static GhostPalette of(BuildContext context) =>
      Theme.of(context).extension<GhostPalette>() ?? light;

  @override
  GhostPalette copyWith({
    Color? ink,
    Color? accent,
    Color? canvas,
    Color? surface,
    Color? topBar,
    Color? topBarInk,
    Color? topBarMuted,
    Color? line,
    Color? muted,
    Color? selectedSurface,
    Color? screenSurface,
    Color? success,
    Color? suspectedDefect,
    Color? confirmedDefect,
  }) => GhostPalette(
    ink: ink ?? this.ink,
    accent: accent ?? this.accent,
    canvas: canvas ?? this.canvas,
    surface: surface ?? this.surface,
    topBar: topBar ?? this.topBar,
    topBarInk: topBarInk ?? this.topBarInk,
    topBarMuted: topBarMuted ?? this.topBarMuted,
    line: line ?? this.line,
    muted: muted ?? this.muted,
    selectedSurface: selectedSurface ?? this.selectedSurface,
    screenSurface: screenSurface ?? this.screenSurface,
    success: success ?? this.success,
    suspectedDefect: suspectedDefect ?? this.suspectedDefect,
    confirmedDefect: confirmedDefect ?? this.confirmedDefect,
  );

  @override
  GhostPalette lerp(ThemeExtension<GhostPalette>? other, double t) {
    if (other is! GhostPalette) return this;
    return GhostPalette(
      ink: Color.lerp(ink, other.ink, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
      canvas: Color.lerp(canvas, other.canvas, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      topBar: Color.lerp(topBar, other.topBar, t)!,
      topBarInk: Color.lerp(topBarInk, other.topBarInk, t)!,
      topBarMuted: Color.lerp(topBarMuted, other.topBarMuted, t)!,
      line: Color.lerp(line, other.line, t)!,
      muted: Color.lerp(muted, other.muted, t)!,
      selectedSurface: Color.lerp(selectedSurface, other.selectedSurface, t)!,
      screenSurface: Color.lerp(screenSurface, other.screenSurface, t)!,
      success: Color.lerp(success, other.success, t)!,
      suspectedDefect: Color.lerp(suspectedDefect, other.suspectedDefect, t)!,
      confirmedDefect: Color.lerp(confirmedDefect, other.confirmedDefect, t)!,
    );
  }
}

Color findingColor(
  Object? status, [
  GhostPalette palette = GhostPalette.light,
]) => switch (status) {
  'confirmed' => palette.confirmedDefect,
  'suspected' => palette.suspectedDefect,
  _ => palette.muted,
};
