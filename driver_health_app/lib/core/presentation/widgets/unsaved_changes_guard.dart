import 'dart:async';

import 'package:driver_health_app/core/theme/app_colors.dart';
import 'package:flutter/material.dart';

enum _LeaveChoice { save, discard, stay }

/// Keeps an editor's unsaved changes from being lost on the way out. While
/// [dirty], the system Back gesture (predictive Back included) and the
/// screen's own Back button, through [UnsavedChangesGuardState.leave], ask
/// "Save changes / Discard / Keep editing" first.
///
/// [onSave] returns whether the save succeeded; a failed save keeps the
/// editor open. [onLeave] performs the navigation itself.
class UnsavedChangesGuard extends StatefulWidget {
  const new({
    required this.dirty,
    required this.onSave,
    required this.onLeave,
    required this.child,
    super.key,
  });

  final bool dirty;
  final Future<bool> Function() onSave;
  final VoidCallback onLeave;
  final Widget child;

  @override
  State<UnsavedChangesGuard> createState() => UnsavedChangesGuardState();
}

class UnsavedChangesGuardState extends State<UnsavedChangesGuard> {
  bool _leaving = false;
  bool _asking = false;

  /// Leaves at once when nothing changed, otherwise asks first.
  Future<void> leave() async {
    if (!widget.dirty || _leaving) return _go();
    if (_asking) return;
    _asking = true;
    final choice = await _ask();
    _asking = false;
    if (!mounted) return;
    switch (choice) {
      case _LeaveChoice.save:
        if (await widget.onSave() && mounted) _go();
      case _LeaveChoice.discard:
        _go();
      case _LeaveChoice.stay:
        break;
    }
  }

  /// Lets the route pop first, then leaves on the next frame.
  void _go() {
    setState(() => _leaving = true);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.onLeave();
    });
  }

  Future<_LeaveChoice> _ask() async {
    final choice = await showDialog<_LeaveChoice>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: AppColors.navy900,
        title: const Text('Save your changes?'),
        content: const Text(
          'You changed some settings on this screen. They are not saved yet.',
        ),
        actionsOverflowDirection: VerticalDirection.up,
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(_LeaveChoice.stay),
            child: const Text('Keep editing'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(_LeaveChoice.discard),
            child: const Text(
              'Discard',
              style: TextStyle(color: AppColors.coral),
            ),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(_LeaveChoice.save),
            child: const Text(
              'Save changes',
              style: TextStyle(
                color: AppColors.cyan,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
    return choice ?? _LeaveChoice.stay;
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: !widget.dirty || _leaving,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) unawaited(leave());
      },
      child: widget.child,
    );
  }
}
