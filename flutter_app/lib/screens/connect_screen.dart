import 'package:flutter/material.dart';
import '../config.dart';
import '../services/auth_service.dart';

class ConnectScreen extends StatefulWidget {
  const ConnectScreen({
    super.key,
    required this.apiUrl,
    required this.onChangeApiUrl,
    required this.onStartDemoMode,
    this.authError,
    this.onClearAuthError,
    this.onAuthError,
  });

  final String apiUrl;
  final ValueChanged<String> onChangeApiUrl;
  final VoidCallback onStartDemoMode;
  final String? authError;
  final VoidCallback? onClearAuthError;
  final ValueChanged<String>? onAuthError;

  @override
  State<ConnectScreen> createState() => _ConnectScreenState();
}

class _ConnectScreenState extends State<ConnectScreen> {
  bool _launching = false;
  bool _waitingForBrowser = false;
  bool _showServerSettings = false;
  String? _localError;
  late final TextEditingController _urlController;

  String? get _displayedError => widget.authError ?? _localError;

  @override
  void initState() {
    super.initState();
    _urlController = TextEditingController(text: widget.apiUrl);
  }

  @override
  void didUpdateWidget(covariant ConnectScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.apiUrl != widget.apiUrl &&
        _urlController.text != widget.apiUrl) {
      _urlController.text = widget.apiUrl;
    }
    if (widget.authError != null && widget.authError != oldWidget.authError) {
      _waitingForBrowser = false;
      _localError = null;
    }
  }

  @override
  void dispose() {
    _urlController.dispose();
    super.dispose();
  }

  Future<void> _handleConnectGmail() async {
    widget.onClearAuthError?.call();
    setState(() {
      _launching = true;
      _waitingForBrowser = false;
      _localError = null;
    });

    try {
      await AuthService.instance.launchBackendOAuth(widget.apiUrl);
      if (!mounted) return;
      setState(() {
        _waitingForBrowser = true;
      });
    } catch (err) {
      if (!mounted) return;
      final message = err.toString();
      if (widget.onAuthError != null) {
        widget.onAuthError!(message);
      } else {
        setState(() {
          _localError = message;
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _launching = false;
        });
      }
    }
  }

  void _saveApiUrl() {
    final normalized = normalizeBaseUrl(_urlController.text);
    _urlController.text = normalized;
    widget.onChangeApiUrl(normalized);
    setState(() {
      _showServerSettings = false;
      _waitingForBrowser = false;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Backend URL updated to $normalized')),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colorScheme = Theme.of(context).colorScheme;
    final errorText = _displayedError;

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
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 5,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFFECFDF5),
                          borderRadius: BorderRadius.circular(999),
                          border: Border.all(color: const Color(0xFFA7F3D0)),
                        ),
                        child: const Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              Icons.lock_outline,
                              size: 14,
                              color: Color(0xFF065F46),
                            ),
                            SizedBox(width: 5),
                            Text(
                              'Read-Only Access (gmail.readonly)',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: Color(0xFF065F46),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Container(
                      width: 56,
                      height: 56,
                      decoration: BoxDecoration(
                        color: const Color(0xFFEEF2FF),
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Icon(
                        Icons.mark_email_read_outlined,
                        size: 30,
                        color: colorScheme.primary,
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),
                  const Text(
                    'Agentic Inbox-to-Task Organizer',
                    style: TextStyle(
                      fontSize: 23,
                      fontWeight: FontWeight.w800,
                      color: Color(0xFF0F172A),
                      height: 1.2,
                    ),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Autonomous Gemini AI triage reads unread emails without marking them read, filters promo spam, resolves deadlines, and pushes urgent task alerts.',
                    style: TextStyle(
                      fontSize: 14,
                      color: Color(0xFF475569),
                      height: 1.45,
                    ),
                  ),
                  const SizedBox(height: 22),
                  FilledButton.icon(
                    onPressed: _launching ? null : _handleConnectGmail,
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    icon: _launching
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.login_rounded),
                    label: Text(
                      _launching ? 'Opening browser...' : 'Connect Gmail',
                      style: const TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  FilledButton.tonalIcon(
                    onPressed: _launching ? null : widget.onStartDemoMode,
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    icon: const Icon(Icons.auto_awesome_outlined),
                    label: const Text(
                      'Try Demo Mode',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  if (_waitingForBrowser && errorText == null) ...[
                    const SizedBox(height: 14),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: const Color(0xFFEEF2FF),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: const Color(0xFFC7D2FE)),
                      ),
                      child: const Text(
                        'Complete Google sign-in in your browser. Once approved, you will be redirected back here automatically.',
                        style: TextStyle(
                          fontSize: 12.5,
                          color: Color(0xFF3730A3),
                          height: 1.4,
                        ),
                      ),
                    ),
                  ],
                  if (errorText != null) ...[
                    const SizedBox(height: 14),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFEF2F2),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: const Color(0xFFFECACA)),
                      ),
                      child: SelectableText(
                        errorText,
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: Color(0xFF991B1B),
                          height: 1.4,
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 20),
                  const Divider(color: Color(0xFFF1F5F9)),
                  const SizedBox(height: 8),
                  InkWell(
                    borderRadius: BorderRadius.circular(8),
                    onTap: () {
                      setState(() {
                        _showServerSettings = !_showServerSettings;
                      });
                    },
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      child: Row(
                        children: [
                          const Icon(
                            Icons.dns_outlined,
                            size: 16,
                            color: Color(0xFF64748B),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              'Backend: ${widget.apiUrl}',
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 12.5,
                                color: Color(0xFF475569),
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                          Text(
                            _showServerSettings ? 'Hide' : 'Edit',
                            style: TextStyle(
                              fontSize: 12.5,
                              color: colorScheme.primary,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  if (_showServerSettings) ...[
                    const SizedBox(height: 8),
                    const Text(
                      'Plug in your Render.com HTTPS URL or local FastAPI IP (e.g. http://192.168.1.25:8000):',
                      style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: _urlController,
                            keyboardType: TextInputType.url,
                            autocorrect: false,
                            decoration: InputDecoration(
                              isDense: true,
                              hintText: 'https://agentic-inbox-backend.onrender.com',
                              border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(10),
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        FilledButton(
                          onPressed: _saveApiUrl,
                          child: const Text('Save'),
                        ),
                      ],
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
