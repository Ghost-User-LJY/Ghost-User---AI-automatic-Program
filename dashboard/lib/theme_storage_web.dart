// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use

import 'dart:html' as html;

import 'package:flutter/material.dart';

const _storageKey = 'ghost_user_theme_mode';

ThemeMode loadThemeModeImpl() {
  try {
    return switch (html.window.localStorage[_storageKey]) {
      'light' => ThemeMode.light,
      'dark' => ThemeMode.dark,
      _ => ThemeMode.system,
    };
  } catch (_) {
    return ThemeMode.system;
  }
}

void saveThemeModeImpl(ThemeMode mode) {
  try {
    html.window.localStorage[_storageKey] = switch (mode) {
      ThemeMode.light => 'light',
      ThemeMode.dark => 'dark',
      ThemeMode.system => 'system',
    };
  } catch (_) {}
}
