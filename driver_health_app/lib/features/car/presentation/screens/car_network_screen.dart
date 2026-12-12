import 'dart:async';

import 'package:driver_health_app/app/router/app_routes.dart';
import 'package:driver_health_app/core/navigation/back_navigation.dart';
import 'package:driver_health_app/core/presentation/widgets/cabinguard_text_field.dart';
import 'package:driver_health_app/core/presentation/widgets/content_page.dart';
import 'package:driver_health_app/core/presentation/widgets/gradient_button.dart';
import 'package:driver_health_app/core/presentation/widgets/inline_message.dart';
import 'package:driver_health_app/core/theme/app_colors.dart';
import 'package:driver_health_app/features/car/application/car_controller.dart';
import 'package:driver_health_app/features/car/domain/car_models.dart';
import 'package:driver_health_app/features/car/presentation/widgets/car_widgets.dart';
import 'package:driver_health_app/features/car/presentation/widgets/pairing_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// How the car reaches the server: WiFi or GSM (one of them).
class CarNetworkScreen extends ConsumerStatefulWidget {
  const new({this.setup = false, super.key});

  /// Opened right after pairing: shown as the last step of the setup.
  final bool setup;

  @override
  ConsumerState<CarNetworkScreen> createState() => _CarNetworkScreenState();
}

/// APNs of the Tunisian operators, as suggestions (the field stays editable).
const _apnPresets = {
  'Ooredoo': 'internet.ooredoo.tn',
  'Orange': 'weborange',
  'Tunisie Telecom': 'internet.tn',
};

class _CarNetworkScreenState extends ConsumerState<CarNetworkScreen> {
  final _form = GlobalKey<FormState>();
  final _ssid = TextEditingController();
  final _wifiPassword = TextEditingController();
  final _apn = TextEditingController();
  final _apnUser = TextEditingController();
  final _apnPassword = TextEditingController();
  final _simPin = TextEditingController();
  late NetworkMode _mode;
  bool _showPassword = false;

  @override
  void initState() {
    super.initState();
    final current = ref.read(carControllerProvider).network?.mode;
    _mode = current == NetworkMode.gsm ? NetworkMode.gsm : NetworkMode.wifi;
  }

  @override
  void dispose() {
    for (final c in [
      _ssid,
      _wifiPassword,
      _apn,
      _apnUser,
      _apnPassword,
      _simPin,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  void _save() {
    if (!(_form.currentState?.validate() ?? false)) return;
    FocusScope.of(context).unfocus();
    final config = _mode == NetworkMode.wifi
        ? WifiConfig(ssid: _ssid.text.trim(), password: _wifiPassword.text)
        : GsmConfig(
            apn: _apn.text.trim(),
            user: _apnUser.text.trim(),
            password: _apnPassword.text,
            pin: _simPin.text.trim(),
          );
    unawaited(ref.read(carControllerProvider.notifier).sendNetwork(config));
  }

  @override
  Widget build(BuildContext context) {
    final car = ref.watch(carControllerProvider);
    final connected = car.link == CarLink.connected;
    final hasGsm = car.info?.hasGsmModule ?? false;

    return ContentPage(
      title: 'Car network',
      subtitle:
          'The car uses one network to reach the CabinGuard server: '
          'WiFi or a GSM SIM card. The car must be stopped to change it.',
      onBack: () => context.popOrGo(AppRoutes.car),
      children: [
        if (widget.setup) ...[
          const SetupSteps(current: 2),
          const SizedBox(height: 16),
        ],
        if (!connected) ...[
          const InlineMessage(
            message:
                'The car is not connected. Go back and connect to it first.',
          ),
          const SizedBox(height: 12),
        ],
        if (car.error != null) ...[
          InlineMessage(message: car.error!),
          const SizedBox(height: 12),
        ],
        NetworkCard(status: car.network),
        const SizedBox(height: 20),
        SegmentedButton<NetworkMode>(
          segments: const [
            ButtonSegment(
              value: NetworkMode.wifi,
              icon: Icon(Icons.wifi_rounded),
              label: Text('WiFi'),
            ),
            ButtonSegment(
              value: NetworkMode.gsm,
              icon: Icon(Icons.sim_card_outlined),
              label: Text('GSM'),
            ),
          ],
          selected: {_mode},
          onSelectionChanged: (s) => setState(() => _mode = s.first),
          style: SegmentedButton.styleFrom(
            foregroundColor: AppColors.slate,
            selectedForegroundColor: Colors.white,
            selectedBackgroundColor: AppColors.cobalt,
            side: BorderSide(color: AppColors.cyan.withValues(alpha: 0.3)),
          ),
        ),
        const SizedBox(height: 16),
        Form(
          key: _form,
          child: _mode == NetworkMode.wifi ? _wifiFields() : _gsmFields(hasGsm),
        ),
        const SizedBox(height: 20),
        GradientButton(
          label: _mode == NetworkMode.wifi
              ? 'Connect the car to WiFi'
              : 'Save GSM settings',
          loading: car.sending,
          onPressed: connected ? _save : null,
        ),
        const SizedBox(height: 8),
        if (connected && car.network?.state != NetworkState.notConfigured)
          TextButton(
            onPressed: car.sending
                ? null
                : () => unawaited(
                    ref
                        .read(carControllerProvider.notifier)
                        .sendNetwork(const ForgetNetwork()),
                  ),
            child: const Text(
              'Erase the network settings',
              style: TextStyle(color: AppColors.slate),
            ),
          ),
      ],
    );
  }

  Widget _wifiFields() => Column(
    children: [
      CabinGuardTextField(
        label: 'WiFi name (SSID)',
        controller: _ssid,
        prefixIcon: Icons.wifi_rounded,
        autocorrect: false,
        textInputAction: TextInputAction.next,
        validator: (v) {
          final s = v?.trim() ?? '';
          if (s.isEmpty) return 'Enter the WiFi name';
          if (s.length > 32) return 'At most 32 characters';
          return null;
        },
      ),
      const SizedBox(height: 12),
      CabinGuardTextField(
        label: 'WiFi password',
        controller: _wifiPassword,
        prefixIcon: Icons.lock_outline_rounded,
        obscureText: !_showPassword,
        autocorrect: false,
        textInputAction: TextInputAction.done,
        onFieldSubmitted: (_) => _save(),
        suffix: IconButton(
          tooltip: _showPassword ? 'Hide password' : 'Show password',
          color: AppColors.slate,
          onPressed: () => setState(() => _showPassword = !_showPassword),
          icon: Icon(
            _showPassword
                ? Icons.visibility_off_outlined
                : Icons.visibility_outlined,
          ),
        ),
        validator: (v) {
          final s = v ?? '';
          if (s.isNotEmpty && s.length < 8) {
            return 'At least 8 characters (or empty for an open network)';
          }
          if (s.length > 63) return 'At most 63 characters';
          return null;
        },
      ),
      const SizedBox(height: 8),
      const Text(
        'Use a 2.4 GHz network: the car cannot see 5 GHz WiFi.',
        style: TextStyle(color: AppColors.slate, fontSize: 13),
      ),
    ],
  );

  Widget _gsmFields(bool hasGsm) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      if (!hasGsm) ...[
        const InlineMessage(
          tone: InlineMessageTone.info,
          icon: Icons.info_outline_rounded,
          message:
              'This car has no GSM module yet. The settings are saved in '
              'the car and used once a module is installed.',
        ),
        const SizedBox(height: 12),
      ],
      Wrap(
        spacing: 8,
        children: [
          for (final e in _apnPresets.entries)
            ActionChip(
              label: Text(e.key),
              onPressed: () => setState(() => _apn.text = e.value),
            ),
        ],
      ),
      const SizedBox(height: 10),
      CabinGuardTextField(
        label: 'APN',
        hintText: 'internet.ooredoo.tn',
        controller: _apn,
        prefixIcon: Icons.cell_tower_rounded,
        autocorrect: false,
        textInputAction: TextInputAction.next,
        validator: (v) {
          final s = v?.trim() ?? '';
          if (s.isEmpty) return 'Enter the APN of the SIM operator';
          if (s.length > 63) return 'At most 63 characters';
          return null;
        },
      ),
      const SizedBox(height: 12),
      CabinGuardTextField(
        label: 'APN user (optional)',
        controller: _apnUser,
        prefixIcon: Icons.person_outline_rounded,
        autocorrect: false,
        textInputAction: TextInputAction.next,
      ),
      const SizedBox(height: 12),
      CabinGuardTextField(
        label: 'APN password (optional)',
        controller: _apnPassword,
        prefixIcon: Icons.lock_outline_rounded,
        obscureText: true,
        autocorrect: false,
        textInputAction: TextInputAction.next,
      ),
      const SizedBox(height: 12),
      CabinGuardTextField(
        label: 'SIM PIN (optional)',
        controller: _simPin,
        prefixIcon: Icons.pin_outlined,
        obscureText: true,
        keyboardType: TextInputType.number,
        inputFormatters: [
          FilteringTextInputFormatter.digitsOnly,
          LengthLimitingTextInputFormatter(8),
        ],
        textInputAction: TextInputAction.done,
        validator: (v) {
          final s = v?.trim() ?? '';
          if (s.isNotEmpty && s.length < 4) return '4 to 8 digits';
          return null;
        },
      ),
    ],
  );
}
