import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/jarvis_client.dart';
import 'hud_screen.dart';

class ConnectScreen extends StatefulWidget {
  const ConnectScreen({super.key});

  @override
  State<ConnectScreen> createState() => _ConnectScreenState();
}

class _ConnectScreenState extends State<ConnectScreen> {
  final _urlCtrl = TextEditingController(text: 'https://192.168.1.100:8001');
  final _pinCtrl = TextEditingController();
  bool _allowSelfSigned = true;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadSavedUrl();
  }

  Future<void> _loadSavedUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString('jarvis_server_url');
    if (saved != null && saved.isNotEmpty && mounted) {
      _urlCtrl.text = saved;
    }
  }

  Future<void> _connect() async {
    final url = _urlCtrl.text.trim();
    final pin = _pinCtrl.text.trim();
    if (url.isEmpty || pin.isEmpty) {
      setState(() => _error = 'Enter both the Jarvis server URL and 6-character PIN.');
      return;
    }

    setState(() {
      _loading = true;
      _error = null;
    });

    final client = JarvisClient(
      baseUrl: url,
      allowSelfSignedCert: _allowSelfSigned,
    );

    try {
      await client.loginWithPin(pin);
      await client.connectWebSocket();

      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('jarvis_server_url', url);

      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => HudScreen(client: client)),
      );
    } catch (e) {
      client.dispose();
      if (mounted) {
        setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
      }
    } finally {
      if (mounted) {
        setState(() => _loading = false);
      }
    }
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _pinCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const cyan = Color(0xFF00D4FF);
    const panel = Color(0xFF010D14);
    const border = Color(0xFF0D3347);

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Container(
                padding: const EdgeInsets.all(22),
                decoration: BoxDecoration(
                  color: panel,
                  border: Border.all(color: const Color(0xFF1A5C7A)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      '◈  J.A.R.V.I.S.  MOBILE',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: cyan,
                        fontSize: 20,
                        fontWeight: FontWeight.bold,
                        letterSpacing: 2.0,
                      ),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'Open ⚙ SETUP → REMOTE CONTROL on your desktop to get the URL and PIN.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Color(0xFF5AB8CC), fontSize: 12),
                    ),
                    const SizedBox(height: 20),
                    const Text(
                      'DESKTOP SERVER URL',
                      style: TextStyle(
                        color: Color(0xFF3A8A9A),
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        letterSpacing: 1.2,
                      ),
                    ),
                    const SizedBox(height: 6),
                    TextField(
                      controller: _urlCtrl,
                      keyboardType: TextInputType.url,
                      style: const TextStyle(color: Color(0xFF8FFCFF)),
                      decoration: const InputDecoration(
                        hintText: 'https://192.168.1.100:8001',
                        hintStyle: TextStyle(color: Color(0xFF3A8A9A)),
                        filled: true,
                        fillColor: Color(0xFF00060A),
                        enabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: border),
                        ),
                        focusedBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: cyan),
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    const Text(
                      'REMOTE CONTROL PIN',
                      style: TextStyle(
                        color: Color(0xFF3A8A9A),
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        letterSpacing: 1.2,
                      ),
                    ),
                    const SizedBox(height: 6),
                    TextField(
                      controller: _pinCtrl,
                      textCapitalization: TextCapitalization.characters,
                      style: const TextStyle(
                        color: Color(0xFFFF6B00),
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                        letterSpacing: 4,
                      ),
                      decoration: const InputDecoration(
                        hintText: 'ABC123',
                        hintStyle: TextStyle(color: Color(0xFF3A8A9A)),
                        filled: true,
                        fillColor: Color(0xFF00060A),
                        enabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: border),
                        ),
                        focusedBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: cyan),
                        ),
                      ),
                      onSubmitted: (_) => _loading ? null : _connect(),
                    ),
                    const SizedBox(height: 8),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text(
                        'Trust local self-signed HTTPS certificate',
                        style: TextStyle(color: Color(0xFF5AB8CC), fontSize: 12),
                      ),
                      activeColor: cyan,
                      value: _allowSelfSigned,
                      onChanged: (v) => setState(() => _allowSelfSigned = v),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 8),
                      Text(
                        _error!,
                        style: const TextStyle(color: Color(0xFFFF3355), fontSize: 12),
                      ),
                    ],
                    const SizedBox(height: 16),
                    SizedBox(
                      height: 44,
                      child: ElevatedButton(
                        onPressed: _loading ? null : _connect,
                        style: ElevatedButton.styleFrom(
                          backgroundColor: const Color(0xFF001F2E),
                          foregroundColor: cyan,
                          side: const BorderSide(color: cyan),
                          shape: const RoundedRectangleBorder(),
                        ),
                        child: _loading
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: cyan,
                                ),
                              )
                            : const Text(
                                '▸  CONNECT TO JARVIS',
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  letterSpacing: 1.5,
                                ),
                              ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
