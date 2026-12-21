import 'dart:typed_data';

import 'apk_picker_stub.dart'
    if (dart.library.html) 'apk_picker_web.dart'
    as impl;

class PickedApk {
  const PickedApk({required this.name, required this.bytes});

  final String name;
  final Uint8List bytes;
}

Future<PickedApk?> pickApkFile() => impl.pickApkFileImpl();
Future<PickedApk?> pickRunArchive() =>
    impl.pickApkFileImpl(accept: '.zip,application/zip');
