import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

void main() => runApp(const DemoApp());

class DemoApp extends StatelessWidget {
  const DemoApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Ghost Shop',
      theme: ThemeData(colorSchemeSeed: const Color(0xff256d60)),
      home: const DemoHome(),
    );
  }
}

class DemoHome extends StatelessWidget {
  const DemoHome({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Ghost Shop · Test App')),
      body: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Your basket', style: TextStyle(fontSize: 28)),
            const SizedBox(height: 16),
            const Text('Sample product · ₩0'),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: () => Navigator.of(context)
                  .push(MaterialPageRoute(builder: (_) => const Checkout())),
              child: const Text('Checkout'),
            ),
            OutlinedButton(
              onPressed: () => showAboutDialog(
                context: context,
                applicationName: 'Ghost Shop',
                applicationVersion: '1.0 (demo)',
              ),
              child: const Text('About'),
            ),
          ],
        ),
      ),
    );
  }
}

class Checkout extends StatelessWidget {
  const Checkout({super.key});

  static const _channel = MethodChannel('dev.ghostuser/demo');

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Checkout')),
      body: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Test checkout', style: TextStyle(fontSize: 28)),
            const SizedBox(height: 16),
            const Text('No actual orders or payments are processed.'),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: () async => _channel.invokeMethod<void>('crash'),
              child: const Text('Confirm test order'),
            ),
          ],
        ),
      ),
    );
  }
}
