import 'package:flutter/material.dart';

const _centerColor = Color(0xff35383e);

class AiClickMarker extends StatelessWidget {
  const AiClickMarker({super.key, this.animated = false});

  final bool animated;

  @override
  Widget build(BuildContext context) {
    final center = Container(
      width: 16,
      height: 16,
      decoration: BoxDecoration(
        color: _centerColor,
        border: Border.all(color: Colors.white, width: 2),
        shape: BoxShape.circle,
        boxShadow: const [BoxShadow(color: Color(0x66000000), blurRadius: 4)],
      ),
    );
    return IgnorePointer(
      child: SizedBox.square(
        dimension: 56,
        child: animated && !MediaQuery.disableAnimationsOf(context)
            ? TweenAnimationBuilder<double>(
                tween: Tween(begin: 0, end: 1),
                duration: const Duration(milliseconds: 1000),
                child: center,
                builder: (context, progress, child) => Stack(
                  alignment: Alignment.center,
                  children: [
                    Opacity(
                      opacity: 1 - progress,
                      child: Transform.scale(
                        scale:
                            0.3 + 0.7 * Curves.easeOutCubic.transform(progress),
                        child: Container(
                          width: 52,
                          height: 52,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: const Color(0x3335383e),
                            border: Border.all(color: Colors.white, width: 3),
                            boxShadow: const [
                              BoxShadow(
                                color: Color(0x99000000),
                                spreadRadius: 1,
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    child!,
                  ],
                ),
              )
            : Center(child: center),
      ),
    );
  }
}
