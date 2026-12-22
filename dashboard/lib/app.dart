import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import 'dashboard/dashboard.dart';
import 'theme/ghost_theme.dart';
import 'theme_storage.dart';

class GhostUserApp extends StatefulWidget {
  const GhostUserApp({super.key, this.client});

  final http.Client? client;

  @override
  State<GhostUserApp> createState() => _GhostUserAppState();
}

class _GhostUserAppState extends State<GhostUserApp> {
  ThemeMode _themeMode = loadThemeMode();

  void _toggleTheme(Brightness currentBrightness) {
    setState(() {
      _themeMode = currentBrightness == Brightness.dark
          ? ThemeMode.light
          : ThemeMode.dark;
      saveThemeMode(_themeMode);
    });
  }

  ThemeData _theme(Brightness brightness, GhostPalette p) => ThemeData(
    useMaterial3: true,
    brightness: brightness,
    fontFamily: 'Noto Sans KR',
    extensions: [p],
    colorScheme: ColorScheme(
      brightness: brightness,
      primary: p.accent,
      onPrimary: brightness == Brightness.dark ? p.canvas : p.surface,
      primaryContainer: p.selectedSurface,
      onPrimaryContainer: p.ink,
      secondary: p.muted,
      onSecondary: brightness == Brightness.dark ? p.canvas : p.surface,
      secondaryContainer: p.screenSurface,
      onSecondaryContainer: p.ink,
      tertiary: p.accent,
      onTertiary: brightness == Brightness.dark ? p.canvas : p.surface,
      surface: p.surface,
      onSurface: p.ink,
      onSurfaceVariant: p.muted,
      surfaceContainerHighest: p.screenSurface,
      outline: brightness == Brightness.dark
          ? const Color(0xff4c505c)
          : const Color(0xff96989d),
      outlineVariant: p.line,
      surfaceTint: Colors.transparent,
      error: p.confirmedDefect,
      onError: brightness == Brightness.dark ? p.canvas : p.surface,
    ),
    scaffoldBackgroundColor: p.canvas,
    dividerColor: p.line,
    dividerTheme: DividerThemeData(color: p.line, thickness: 1, space: 1),
    dialogTheme: DialogThemeData(
      backgroundColor: p.surface,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: p.line),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        minimumSize: const Size(0, 40),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
        minimumSize: const Size(0, 40),
        side: BorderSide(color: p.line),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        minimumSize: const Size(0, 36),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
        textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
      ),
    ),
    iconButtonTheme: IconButtonThemeData(
      style: IconButton.styleFrom(
        minimumSize: const Size(44, 44),
        padding: EdgeInsets.zero,
      ),
    ),
    segmentedButtonTheme: SegmentedButtonThemeData(
      style: ButtonStyle(
        visualDensity: VisualDensity.compact,
        shape: WidgetStatePropertyAll(
          RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
        side: WidgetStatePropertyAll(BorderSide(color: p.line)),
        textStyle: const WidgetStatePropertyAll(
          TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
        ),
      ),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: p.screenSurface,
      selectedColor: p.selectedSurface,
      side: BorderSide(color: p.line),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
      labelStyle: TextStyle(fontSize: 13, color: p.ink),
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
    ),
    inputDecorationTheme: InputDecorationTheme(
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(8),
        borderSide: BorderSide(color: p.line),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(8),
        borderSide: BorderSide(color: p.line),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(8),
        borderSide: BorderSide(color: p.accent, width: 1.5),
      ),
      floatingLabelBehavior: FloatingLabelBehavior.always,
      labelStyle: const TextStyle(fontSize: 12),
      floatingLabelStyle: const TextStyle(fontSize: 12),
      contentPadding: const EdgeInsets.fromLTRB(12, 18, 12, 10),
      filled: true,
      fillColor: p.surface,
      isDense: true,
    ),
  );

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Ghost User',
    debugShowCheckedModeBanner: false,
    themeMode: _themeMode,
    theme: _theme(Brightness.light, GhostPalette.light),
    darkTheme: _theme(Brightness.dark, GhostPalette.dark),
    home: Dashboard(onToggleTheme: _toggleTheme, client: widget.client),
  );
}
