package dev.ghostuser.ghost_user

import android.content.pm.ApplicationInfo
import android.os.Handler
import android.os.Looper
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "dev.ghostuser/demo")
            .setMethodCallHandler { call, result ->
                if (call.method == "crash" && (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
                    result.success(null)
                    Handler(Looper.getMainLooper()).post {
                        throw IllegalStateException("Ghost User demo: intentional checkout crash")
                    }
                } else {
                    result.notImplemented()
                }
            }
    }
}
