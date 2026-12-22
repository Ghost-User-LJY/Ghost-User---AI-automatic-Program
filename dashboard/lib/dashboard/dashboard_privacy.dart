part of 'dashboard.dart';

mixin _DashboardPrivacy on _DashboardCore {
  @override
  Future<void> showPrivacyPreview() async {
    if (_selectedDevices.length != 1 || _packageName.isEmpty) {
      _setActionError(const ApiException('미리보기에는 기기 한 대와 앱 패키지를 선택하세요.'));
      return;
    }
    setState(() => _submitting = true);
    try {
      final preview = await request(
        '/api/privacy/preview',
        body: {
          'serial': _selectedDevices.single,
          'package': _packageName,
          'profile': _profile,
        },
      );
      if (!mounted) return;
      final regions = await _editPrivacy(preview, _maskRegions);
      if (mounted && regions != null) setState(() => _maskRegions = regions);
    } catch (error) {
      _setActionError(error);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<List<List<int>>?> _editPrivacy(
    Map<String, dynamic> preview,
    List<List<int>> regions,
  ) => showDialog<List<List<int>>>(
    context: context,
    builder: (context) => PrivacyEditor(
      image: uri(preview['url'].toString()).toString(),
      width: (preview['width'] as num).toDouble(),
      height: (preview['height'] as num).toDouble(),
      initial: regions,
    ),
  );
}

class PrivacyEditor extends StatefulWidget {
  const PrivacyEditor({
    super.key,
    required this.image,
    required this.width,
    required this.height,
    required this.initial,
  });

  final String image;
  final double width, height;
  final List<List<int>> initial;

  @override
  State<PrivacyEditor> createState() => _PrivacyEditorState();
}

class _PrivacyEditorState extends State<PrivacyEditor> {
  late final List<List<int>> regions = widget.initial
      .map((region) => List<int>.from(region))
      .toList();
  Offset? start, end, anchor;
  int? activePointer;
  bool loaded = false;

  Offset normalized(Offset point, Size size) => Offset(
    (point.dx / size.width * 1000).clamp(0, 1000).toDouble(),
    (point.dy / size.height * 1000).clamp(0, 1000).toDouble(),
  );

  List<int>? get draft {
    if (start == null || end == null) return null;
    final rect = Rect.fromPoints(start!, end!);
    final values = [
      rect.left.floor(),
      rect.top.floor(),
      rect.right.ceil(),
      rect.bottom.ceil(),
    ];
    return values[2] - values[0] >= 4 && values[3] - values[1] >= 4
        ? values
        : null;
  }

  @override
  Widget build(BuildContext context) {
    final ratio = widget.width / widget.height;
    return AlertDialog(
      title: const Text('화면 미리보기 및 가리기'),
      content: SizedBox(
        width: 520,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('가릴 영역을 드래그하거나 두 모서리를 클릭하세요. 모든 캡처에 적용됩니다.'),
              const SizedBox(height: 12),
              LayoutBuilder(
                builder: (context, constraints) {
                  final w = math.min(constraints.maxWidth, 420 * ratio);
                  final size = Size(w, w / ratio);
                  return Center(
                    child: SizedBox(
                      width: size.width,
                      height: size.height,
                      child: Listener(
                        key: const ValueKey('privacy-mask-canvas'),
                        behavior: HitTestBehavior.opaque,
                        onPointerDown: (details) => setState(() {
                          activePointer = details.pointer;
                          start = normalized(details.localPosition, size);
                          end = start;
                        }),
                        onPointerMove: (details) {
                          if (details.pointer == activePointer) {
                            setState(
                              () =>
                                  end = normalized(details.localPosition, size),
                            );
                          }
                        },
                        onPointerCancel: (_) => setState(() {
                          activePointer = null;
                          start = null;
                          end = null;
                        }),
                        onPointerUp: (details) => setState(() {
                          if (details.pointer != activePointer) return;
                          end = normalized(details.localPosition, size);
                          var rect = draft;
                          if (rect == null && anchor != null) {
                            start = anchor;
                            rect = draft;
                          }
                          if (rect != null && regions.length < 32) {
                            regions.add(rect);
                            anchor = null;
                          } else if (regions.length < 32) {
                            anchor = end;
                          }
                          start = null;
                          end = null;
                          activePointer = null;
                        }),
                        child: Stack(
                          fit: StackFit.expand,
                          children: [
                            Image.network(
                              widget.image,
                              fit: BoxFit.fill,
                              frameBuilder: (context, child, frame, sync) {
                                if ((frame != null || sync) && !loaded) {
                                  WidgetsBinding.instance.addPostFrameCallback((
                                    _,
                                  ) {
                                    if (mounted && !loaded) {
                                      setState(() => loaded = true);
                                    }
                                  });
                                }
                                return child;
                              },
                              errorBuilder: (context, error, stack) =>
                                  const Center(
                                    child: Text('미리보기를 가져올 수 없습니다.'),
                                  ),
                            ),
                            if (anchor != null)
                              Positioned(
                                left: anchor!.dx * size.width / 1000 - 5,
                                top: anchor!.dy * size.height / 1000 - 5,
                                child: IgnorePointer(
                                  child: Container(
                                    width: 10,
                                    height: 10,
                                    decoration: BoxDecoration(
                                      color: const Color(0xff35383e),
                                      shape: BoxShape.circle,
                                      border: Border.all(color: Colors.white),
                                    ),
                                  ),
                                ),
                              ),
                            for (final region in [...regions, ?draft])
                              Positioned(
                                left: region[0] * size.width / 1000,
                                top: region[1] * size.height / 1000,
                                width:
                                    (region[2] - region[0]) * size.width / 1000,
                                height:
                                    (region[3] - region[1]) *
                                    size.height /
                                    1000,
                                child: IgnorePointer(
                                  child: Container(
                                    color: const Color(0xff35383e),
                                    child: const Icon(
                                      Icons.visibility_off_outlined,
                                      color: Colors.white,
                                      size: 14,
                                    ),
                                  ),
                                ),
                              ),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
              const SizedBox(height: 8),
              if (anchor != null) const Text('반대쪽 모서리를 클릭하세요.'),
              Wrap(
                spacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text('${regions.length}개 영역'),
                  TextButton(
                    onPressed: regions.isEmpty
                        ? null
                        : () => setState(() => regions.removeLast()),
                    child: const Text('되돌리기'),
                  ),
                  TextButton(
                    onPressed: regions.isEmpty
                        ? null
                        : () => setState(regions.clear),
                    child: const Text('추가 가림 초기화'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('취소'),
        ),
        FilledButton(
          onPressed: loaded ? () => Navigator.pop(context, regions) : null,
          child: const Text('영역 적용'),
        ),
      ],
    );
  }
}
