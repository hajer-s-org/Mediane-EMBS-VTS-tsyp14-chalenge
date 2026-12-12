import 'package:flutter/widgets.dart';
import 'package:go_router/go_router.dart';

/// One rule for every Back control: return to the previous screen when
/// there is one, otherwise go to the screen's logical parent (a screen
/// opened from a link or a notification has nothing under it).
extension BackNavigation on BuildContext {
  void popOrGo(String parent) => canPop() ? pop() : go(parent);
}
