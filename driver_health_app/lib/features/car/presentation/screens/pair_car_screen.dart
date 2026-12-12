import 'dart:async';

import 'package:driver_health_app/app/router/app_routes.dart';
import 'package:driver_health_app/core/navigation/back_navigation.dart';
import 'package:driver_health_app/core/presentation/motion/motion.dart';
import 'package:driver_health_app/core/presentation/motion/state_switcher.dart';
import 'package:driver_health_app/core/presentation/widgets/content_page.dart';
import 'package:driver_health_app/core/presentation/widgets/gradient_button.dart';
import 'package:driver_health_app/core/presentation/widgets/inline_message.dart';
import 'package:driver_health_app/core/presentation/widgets/surface_card.dart';
import 'package:driver_health_app/core/theme/app_colors.dart';
import 'package:driver_health_app/core/theme/app_typography.dart';
import 'package:driver_health_app/features/car/application/car_controller.dart';
import 'package:driver_health_app/features/car/application/remote_car_provider.dart';
import 'package:driver_health_app/features/car/data/car_ble_client.dart';
import 'package:driver_health_app/features/car/domain/car_models.dart';
import 'package:driver_health_app/features/car/presentation/widgets/car_stage.dart';
import 'package:driver_health_app/features/car/presentation/widgets/pairing_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

/// Finds robot cars nearby over Bluetooth and pairs with one (PIN on the
/// robot), then goes on to the car's network: step 1 and 2 of 3.
class PairCarScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<PairCarScreen> createState() => _PairCarScreenState();
}

class _PairCarScreenState extends ConsumerState<PairCarScreen> {
  StreamSubscription<List<ScanResult>>? _scan;
  StreamSubscription<bool>? _scanning;
  List<ScanResult> _results = const [];
  bool _isScanning = false;
  String? _error;
  String? _pairingId;

  CarBleClient get _client => ref.read(carBleClientProvider);

  @override
  void initState() {
    super.initState();
    _scanning = _client.isScanning.listen((s) {
      if (mounted) setState(() => _isScanning = s);
    });
    unawaited(_startScan());
  }

  @override
  void dispose() {
    unawaited(_scan?.cancel());
    unawaited(_scanning?.cancel());
    unawaited(_client.stopScan());
    super.dispose();
  }

  Future<void> _startScan() async {
    await _scan?.cancel();
    setState(() {
      _error = null;
      _results = const [];
    });
    _scan = _client.scan().listen(
      (results) {
        if (mounted) setState(() => _results = results);
      },
      onError: (Object e) {
        if (mounted) {
          setState(
            () => _error = e is CarBleException
                ? e.message
                : 'Bluetooth search failed. Check that Bluetooth is on.',
          );
        }
      },
    );
  }

  Future<void> _pair(ScanResult result) async {
    await _client.stopScan();
    final id = result.device.remoteId.str;
    setState(() {
      _pairingId = id;
      _error = null;
    });
    final controller = ref.read(carControllerProvider.notifier);
    String? expected;
    try {
      expected = (await ref.read(remoteCarProvider.future)).unitSerial;
    } on Object {
      expected = null;
    }
    if (!mounted) return;
    if (expected == null) {
      setState(() {
        _pairingId = null;
        _error =
            'Mediane could not confirm which unit is yours. Check your '
            'connection and try again.';
      });
      return;
    }
    final ok = await controller.connect(
      id,
      name: _name(result),
      expectedSerial: expected,
    );
    if (!mounted) return;
    if (ok) {
      // Straight to the network settings: the next thing to do after pairing.
      context.pushReplacement('${AppRoutes.carNetwork}?setup=1');
    } else {
      setState(() {
        _pairingId = null;
        _error = ref.read(carControllerProvider).error;
      });
    }
  }

  static String _name(ScanResult r) {
    final name = r.advertisementData.advName;
    return name.isNotEmpty
        ? name
        : r.device.platformName.isNotEmpty
        ? r.device.platformName
        : 'Mediane car';
  }

  static String _distance(int rssi) => rssi > -60
      ? 'Right next to you'
      : rssi > -75
      ? 'Nearby'
      : 'Far: move closer';

  /// 0 at the radar's edge, 1 next to the phone.
  static double _closeness(int rssi) => ((rssi + 95) / 50).clamp(0, 1);

  String get _radarText {
    if (_pairingId != null) return 'Pairing...';
    if (_results.isNotEmpty) {
      final n = _results.length;
      return n == 1 ? '1 car found' : '$n cars found';
    }
    return _isScanning ? 'Looking for cars nearby' : 'No car found';
  }

  String get _radarHint {
    if (_pairingId != null) return 'Enter the PIN when Android asks.';
    if (_results.isNotEmpty) return 'Tap your car to pair with it.';
    return _isScanning
        ? 'This takes up to 15 seconds.'
        : 'Check the list below, then search again.';
  }

  @override
  Widget build(BuildContext context) {
    final empty = _results.isEmpty;
    final remote = ref.watch(remoteCarProvider).value;
    if (remote != null && remote.setup == CarSetup.unassigned) {
      return ContentPage(
        title: 'Pair my car',
        subtitle: 'Your administrator assigns the unit first.',
        onBack: () => context.popOrGo(AppRoutes.car),
        children: const [
          InlineMessage(
            tone: InlineMessageTone.info,
            icon: Icons.hourglass_top_rounded,
            message:
                'No cabin unit is assigned to you yet. You will be told in '
                'the app as soon as one is, then you can connect its car.',
          ),
        ],
      );
    }
    return ContentPage(
      title: 'Pair my car',
      subtitle: 'Keep the phone next to the car while it searches.',
      onBack: () => context.popOrGo(AppRoutes.car),
      children: [
        SetupSteps(current: _pairingId == null ? 0 : 1),
        const SizedBox(height: 16),
        if (remote?.unitSerial case final serial?) ...[
          _AssignedUnit(serial: serial, label: remote?.unitLabel),
          const SizedBox(height: 12),
        ],
        SurfaceCard(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 18),
          child: Column(
            children: [
              BluetoothRadar(
                scanning: _isScanning,
                blips: [
                  for (final r in _results)
                    RadarBlip(
                      id: r.device.remoteId.str,
                      closeness: _closeness(r.rssi),
                      selected: _pairingId == r.device.remoteId.str,
                    ),
                ],
              ),
              StateSwitcher(
                child: Column(
                  key: ValueKey(_radarText),
                  children: [
                    Text(
                      _radarText,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      _radarHint,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: AppColors.slate,
                        fontSize: 14,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        if (_error != null) ...[
          InlineMessage(message: _error!),
          const SizedBox(height: 12),
        ],
        if (!empty) ...[
          const Padding(
            padding: EdgeInsets.only(left: 4, bottom: 10),
            child: Eyebrow('Cars nearby'),
          ),
          for (final (i, r) in _results.indexed) ...[
            _ResultCard(
              key: ValueKey(r.device.remoteId.str),
              name: _name(r),
              distance: _distance(r.rssi),
              rssi: r.rssi,
              index: i,
              pairing: _pairingId == r.device.remoteId.str,
              onTap: _pairingId == null ? () => unawaited(_pair(r)) : null,
            ),
            const SizedBox(height: 10),
          ],
        ] else
          const _Checklist(),
        if (!_isScanning && _pairingId == null) ...[
          const SizedBox(height: 16),
          if (empty)
            GradientButton(
              label: 'Search again',
              onPressed: () => unawaited(_startScan()),
            )
          else
            Center(
              child: TextButton.icon(
                onPressed: () => unawaited(_startScan()),
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('Search again'),
              ),
            ),
        ],
      ],
    );
  }
}

class _ResultCard extends StatelessWidget {
  const new({
    required this.name,
    required this.distance,
    required this.rssi,
    required this.index,
    required this.pairing,
    required this.onTap,
    super.key,
  });

  final String name;
  final String distance;
  final int rssi;
  final int index;
  final bool pairing;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final card = SurfaceCard(
      onTap: onTap,
      highlighted: pairing,
      child: AnimatedSize(
        duration: Motion.medium,
        curve: Motion.emphasized,
        alignment: Alignment.topCenter,
        child: Column(
          children: [
            Row(
              children: [
                Container(
                  width: 46,
                  height: 46,
                  decoration: BoxDecoration(
                    color: AppColors.cyan.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: const Icon(
                    Icons.directions_car_filled_rounded,
                    color: AppColors.cyan,
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        name,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 17,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Row(
                        children: [
                          SignalBars(rssi: rssi),
                          const SizedBox(width: 8),
                          Flexible(
                            child: Text(
                              distance,
                              style: const TextStyle(color: AppColors.slate),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                if (pairing)
                  const SizedBox.square(
                    dimension: 22,
                    child: CircularProgressIndicator(
                      strokeWidth: 2.5,
                      color: AppColors.cyan,
                    ),
                  )
                else
                  const Icon(
                    Icons.chevron_right_rounded,
                    color: AppColors.slate,
                  ),
              ],
            ),
            if (pairing) ...[
              const SizedBox(height: 14),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: AppColors.cyan.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: const Padding(
                  padding: EdgeInsets.all(12),
                  child: Row(
                    children: [
                      Icon(Icons.pin_outlined, color: AppColors.cyan),
                      SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'Enter the 6-digit PIN when Android asks. '
                          "It is on the robot's label.",
                          style: TextStyle(color: AppColors.ice, height: 1.35),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
    if (Motion.reduced(context)) return card;
    return card
        .animate(delay: Motion.stagger * index)
        .fadeIn(duration: Motion.medium)
        .slideY(begin: 0.15, end: 0, curve: Motion.emphasized);
  }
}

/// What to check while nothing is found.
class _Checklist extends StatelessWidget {
  const new();

  static const List<(IconData, String)> _items = [
    (Icons.power_settings_new_rounded, 'The car is switched on'),
    (Icons.bluetooth_rounded, "This phone's Bluetooth is on"),
    (Icons.pin_outlined, "The 6-digit PIN is on the robot's label"),
  ];

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Eyebrow('Before you start'),
        const SizedBox(height: 12),
        for (final (icon, text) in _items)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Row(
              children: [
                Icon(icon, size: 20, color: AppColors.cyan),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    text,
                    style: const TextStyle(color: AppColors.ice, fontSize: 15),
                  ),
                ),
              ],
            ),
          ),
      ],
    ),
  );
}

/// The unit the driver must find: the car checks it over Bluetooth.
class _AssignedUnit extends StatelessWidget {
  const new({required this.serial, this.label});

  final String serial;
  final String? label;

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    label: 'Your unit is $serial. Only this car can be set up.',
    excludeSemantics: true,
    child: SurfaceCard(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(
        children: [
          const Icon(Icons.verified_rounded, color: AppColors.mint),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label == null || label!.isEmpty ? 'Your unit' : label!,
                  style: const TextStyle(color: AppColors.slate, fontSize: 13),
                ),
                Text(
                  serial,
                  style: const TextStyle(
                    color: Colors.white,
                    fontFamily: AppFonts.mono,
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
          const Flexible(
            child: Text(
              'Only this car can be set up',
              textAlign: TextAlign.end,
              style: TextStyle(color: AppColors.slate, fontSize: 12.5),
            ),
          ),
        ],
      ),
    ),
  );
}
