import 'dart:async';
import 'package:flutter/material.dart';
import '../models/task_models.dart';
import '../services/api_service.dart';
import '../services/notification_service.dart';

class ProcessingScreen extends StatefulWidget {
  const ProcessingScreen({
    super.key,
    required this.apiUrl,
    required this.demoMode,
    required this.accessToken,
    required this.onComplete,
    required this.onBack,
  });

  final String apiUrl;
  final bool demoMode;
  final String? accessToken;
  final ValueChanged<TriageResponse> onComplete;
  final VoidCallback onBack;

  @override
  State<ProcessingScreen> createState() => _ProcessingScreenState();
}

class _ProcessingScreenState extends State<ProcessingScreen>
    with SingleTickerProviderStateMixin {
  static const List<({String label, IconData icon})> _steps = [
    (label: 'Fetching Unread Emails', icon: Icons.mark_email_unread_outlined),
    (label: 'Filtering Spam & Noise', icon: Icons.verified_user_outlined),
    (label: 'Extracting Tasks & Deadlines', icon: Icons.event_available_outlined),
  ];

  late final AnimationController _pulseController;
  int _activeStep = 0;
  String? _errorMsg;
  Timer? _stepTimer1;
  Timer? _stepTimer2;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
      lowerBound: 0.94,
      upperBound: 1.06,
    )..repeat(reverse: true);
    _runTriage();
  }

  @override
  void dispose() {
    _stepTimer1?.cancel();
    _stepTimer2?.cancel();
    _pulseController.dispose();
    super.dispose();
  }

  Future<void> _runTriage() async {
    _stepTimer1?.cancel();
    _stepTimer2?.cancel();
    setState(() {
      _activeStep = 0;
      _errorMsg = null;
    });

    _stepTimer1 = Timer(const Duration(milliseconds: 650), () {
      if (mounted && _errorMsg == null && _activeStep < 1) {
        setState(() => _activeStep = 1);
      }
    });
    _stepTimer2 = Timer(const Duration(milliseconds: 1400), () {
      if (mounted && _errorMsg == null && _activeStep < 2) {
        setState(() => _activeStep = 2);
      }
    });

    try {
      final api = ApiService(widget.apiUrl);
      final result = await api.triageInbox(
        demoMode: widget.demoMode,
        accessToken: widget.accessToken,
        limit: 10,
      );

      _stepTimer1?.cancel();
      _stepTimer2?.cancel();
      if (!mounted) return;
      setState(() => _activeStep = 3);

      final alertsToNotify = result.urgentAlerts.isNotEmpty
          ? result.urgentAlerts
          : result.newTasks.where((t) => t.isUrgent).toList();
      if (alertsToNotify.isNotEmpty) {
        await NotificationService.instance.showUrgentAlerts(alertsToNotify);
      }

      await Future<void>.delayed(const Duration(milliseconds: 400));
      if (!mounted) return;
      widget.onComplete(result);
    } catch (err) {
      _stepTimer1?.cancel();
      _stepTimer2?.cancel();
      if (!mounted) return;
      setState(() {
        _errorMsg = err.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final progress = _errorMsg != null ? 0.0 : (_activeStep / _steps.length);

    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: Card(
            elevation: 1,
            color: Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(24),
              side: const BorderSide(color: Color(0xFFE2E8F0)),
            ),
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: const Color(0xFFEEF2FF),
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      widget.demoMode
                          ? 'Demo Mode • sample_inbox.json'
                          : 'Live Gmail • Read-Only',
                      style: const TextStyle(
                        color: Color(0xFF3730A3),
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  const SizedBox(height: 20),
                  if (_errorMsg == null)
                    ScaleTransition(
                      scale: _pulseController,
                      child: Container(
                        width: 74,
                        height: 74,
                        decoration: const BoxDecoration(
                          shape: BoxShape.circle,
                          color: Color(0xFFEEF2FF),
                        ),
                        child: const Center(child: CircularProgressIndicator()),
                      ),
                    )
                  else
                    Container(
                      width: 74,
                      height: 74,
                      decoration: const BoxDecoration(
                        shape: BoxShape.circle,
                        color: Color(0xFFFEF2F2),
                      ),
                      child: const Icon(
                        Icons.error_outline,
                        color: Color(0xFFDC2626),
                        size: 38,
                      ),
                    ),
                  const SizedBox(height: 18),
                  Text(
                    _errorMsg == null
                        ? 'AI Agent Triaging Inbox...'
                        : 'Triage Paused',
                    style: const TextStyle(
                      fontSize: 21,
                      fontWeight: FontWeight.w800,
                      color: Color(0xFF0F172A),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    _errorMsg == null
                        ? 'Scanning unread emails, checking SQLite duplicates, and resolving deadlines.'
                        : 'Could not complete inbox scan.',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 13.5,
                      color: Color(0xFF64748B),
                      height: 1.4,
                    ),
                  ),
                  const SizedBox(height: 18),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(999),
                    child: LinearProgressIndicator(
                      value: _errorMsg == null ? progress.clamp(0.12, 1.0) : 0,
                      minHeight: 7,
                      backgroundColor: const Color(0xFFE2E8F0),
                    ),
                  ),
                  const SizedBox(height: 18),
                  for (int i = 0; i < _steps.length; i++) ...[
                    _StepTile(
                      label: _steps[i].label,
                      icon: _steps[i].icon,
                      done: _activeStep > i,
                      active: _activeStep == i && _errorMsg == null,
                    ),
                    if (i < _steps.length - 1) const SizedBox(height: 10),
                  ],
                  if (_errorMsg != null) ...[
                    const SizedBox(height: 18),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFEF2F2),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: const Color(0xFFFECACA)),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(
                            _errorMsg!,
                            style: const TextStyle(
                              color: Color(0xFF991B1B),
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          const SizedBox(height: 6),
                          Text(
                            'Backend URL: ${widget.apiUrl}',
                            style: const TextStyle(
                              color: Color(0xFF7F1D1D),
                              fontSize: 12,
                            ),
                          ),
                          const SizedBox(height: 12),
                          Row(
                            children: [
                              Expanded(
                                child: FilledButton(
                                  onPressed: _runTriage,
                                  style: FilledButton.styleFrom(
                                    backgroundColor: const Color(0xFFDC2626),
                                  ),
                                  child: const Text('Retry'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: OutlinedButton(
                                  onPressed: widget.onBack,
                                  child: const Text('Back'),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _StepTile extends StatelessWidget {
  const _StepTile({
    required this.label,
    required this.icon,
    required this.done,
    required this.active,
  });

  final String label;
  final IconData icon;
  final bool done;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final bgColor = done
        ? const Color(0xFFECFDF5)
        : active
        ? const Color(0xFFEEF2FF)
        : const Color(0xFFF8FAFC);
    final borderColor = done
        ? const Color(0xFFA7F3D0)
        : active
        ? const Color(0xFFA5B4FC)
        : const Color(0xFFE2E8F0);
    final fgColor = done
        ? const Color(0xFF065F46)
        : active
        ? const Color(0xFF312E81)
        : const Color(0xFF64748B);

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: borderColor),
      ),
      child: Row(
        children: [
          Icon(done ? Icons.check_circle : icon, size: 20, color: fgColor),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                fontSize: 14,
                fontWeight: done || active ? FontWeight.w700 : FontWeight.w600,
                color: fgColor,
              ),
            ),
          ),
          if (active)
            const SizedBox(
              width: 16,
              height: 16,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
        ],
      ),
    );
  }
}
