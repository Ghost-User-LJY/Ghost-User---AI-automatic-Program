// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use

import 'dart:async';
import 'dart:html' as html;
import 'dart:typed_data';

import 'apk_picker.dart';

Future<PickedApk?> pickApkFileImpl({String? accept}) {
  final completer = Completer<PickedApk?>();
  final input = html.FileUploadInputElement()
    ..accept = accept ?? '.apk,application/vnd.android.package-archive';
  input.onChange.listen((_) {
    final file = input.files?.firstOrNull;
    if (file == null) {
      if (!completer.isCompleted) completer.complete(null);
      return;
    }
    final reader = html.FileReader();
    reader.onLoadEnd.listen((_) {
      final result = reader.result;
      if (!completer.isCompleted) {
        if (result is ByteBuffer) {
          completer.complete(
            PickedApk(name: file.name, bytes: Uint8List.view(result)),
          );
        } else if (result is Uint8List) {
          completer.complete(PickedApk(name: file.name, bytes: result));
        } else {
          completer.complete(null);
        }
      }
    });
    reader.onError.listen((_) {
      if (!completer.isCompleted) completer.complete(null);
    });
    reader.readAsArrayBuffer(file);
  });
  input.click();
  return completer.future;
}
