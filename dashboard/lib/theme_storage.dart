import 'package:flutter/material.dart';

import 'theme_storage_stub.dart'
    if (dart.library.html) 'theme_storage_web.dart'
    as impl;

ThemeMode loadThemeMode() => impl.loadThemeModeImpl();
void saveThemeMode(ThemeMode mode) => impl.saveThemeModeImpl(mode);
