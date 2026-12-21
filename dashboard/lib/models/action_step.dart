bool isClickAction(Map<String, dynamic>? step) {
  final target = step?['target'];
  return const {'tap', 'double_tap'}.contains(step?['kind']) &&
      target is Map &&
      target['x'] is num &&
      target['y'] is num;
}
