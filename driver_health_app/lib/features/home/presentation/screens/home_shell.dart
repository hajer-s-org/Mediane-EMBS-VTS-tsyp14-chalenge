import 'package:driver_health_app/core/theme/app_colors.dart';
import 'package:driver_health_app/features/home/domain/entities/dashboard.dart';
import 'package:driver_health_app/features/home/presentation/controllers/dashboard_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

/// Bottom navigation for signed-in drivers (screen 12): Home, History,
/// Family, Profile. The Family tab carries a badge for waiting join
/// requests.
class HomeShell extends ConsumerWidget {
  const new({required this.shell, super.key});

  final StatefulNavigationShell shell;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dashboard = ref.watch(dashboardProvider).value;
    final family = dashboard?.family;
    final requests = family?.status == FamilyStatus.owner
        ? family!.pendingJoinRequests
        : 0;

    return Scaffold(
      backgroundColor: AppColors.navy950,
      body: shell,
      bottomNavigationBar: _navigation(requests),
    );
  }

  Widget _navigation(int requests) {
    return NavigationBarTheme(
      data: NavigationBarThemeData(
        backgroundColor: AppColors.navy900,
        indicatorColor: AppColors.cobalt.withValues(alpha: 0.35),
        labelTextStyle: WidgetStateProperty.resolveWith(
          (states) => TextStyle(
            color: states.contains(WidgetState.selected)
                ? AppColors.cyan
                : AppColors.slate,
            fontWeight: states.contains(WidgetState.selected)
                ? FontWeight.w700
                : FontWeight.w500,
          ),
        ),
        iconTheme: WidgetStateProperty.resolveWith(
          (states) => IconThemeData(
            color: states.contains(WidgetState.selected)
                ? AppColors.cyan
                : AppColors.slate,
          ),
        ),
      ),
      child: NavigationBar(
        selectedIndex: shell.currentIndex,
        onDestinationSelected: (index) =>
            shell.goBranch(index, initialLocation: index == shell.currentIndex),
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home_rounded),
            label: 'Home',
          ),
          const NavigationDestination(
            icon: Icon(Icons.history_rounded),
            selectedIcon: Icon(Icons.history_toggle_off_rounded),
            label: 'History',
          ),
          NavigationDestination(
            icon: _badged(const Icon(Icons.groups_outlined), requests),
            selectedIcon: _badged(const Icon(Icons.groups_rounded), requests),
            label: 'Family',
            tooltip: requests == 0
                ? null
                : 'Family, $requests '
                      '${requests == 1 ? 'join request' : 'join requests'}',
          ),
          const NavigationDestination(
            icon: Icon(Icons.person_outline_rounded),
            selectedIcon: Icon(Icons.person_rounded),
            label: 'Profile',
          ),
        ],
      ),
    );
  }

  static Widget _badged(Widget icon, int count) => Badge(
    isLabelVisible: count > 0,
    backgroundColor: AppColors.coral,
    label: Text(count > 99 ? '99+' : '$count'),
    child: icon,
  );
}
