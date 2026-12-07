import 'dart:async';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../services/jarvis_client.dart';
import 'connect_screen.dart';

class HudScreen extends StatefulWidget {
  const HudScreen({super.key, required this.client});

  final JarvisClient client;

  @override
  State<HudScreen> createState() => _HudScreenState();
}

class _HudScreenState extends State<HudScreen> {
  final _cmdCtrl = TextEditingController();
  final _scrollCtrl = ScrollController();
  final List<_LogEntry> _logs = [];
  StreamSubscription<Map<String, dynamic>>? _sub;

  String _state = 'ONLINE';
  bool _sending = false;
  bool _uploading = false;

  @override
  void initState() {
    super.initState();
    _addLog('SYS', 'Connected to ${widget.client.baseUrl}');
    _sub = widget.client.events.listen(_handleEvent);
  }

  void _handleEvent(Map<String, dynamic> evt) {
    final type = (evt['type'] ?? '').toString();
    if (type == 'status') {
      setState(() => _state = (evt['state'] ?? 'ONLINE').toString().toUpperCase());
      return;
    }
    if (type == 'sys') {
      _addLog('SYS', (evt['text'] ?? '').toString());
    } else if (type == 'assistant' || type == 'reply') {
      _addLog('JARVIS', (evt['text'] ?? '').toString());
    } else if (type == 'user') {
      _addLog('YOU', (evt['text'] ?? '').toString());
    } else if (type == 'file_received') {
      _addLog('FILE', 'Uploaded ${evt['name']} (${evt['size']} bytes)');
    } else if (evt['text'] != null) {
      _addLog(type.isEmpty ? 'LOG' : type.toUpperCase(), evt['text'].toString());
    }
  }

  void _addLog(String tag, String text) {
    if (text.trim().isEmpty || !mounted) return;
    setState(() {
      _logs.add(_LogEntry(tag: tag, text: text));
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 180),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _sendCommand() async {
    final text = _cmdCtrl.text.trim();
    if (text.isEmpty || _sending) return;
    _cmdCtrl.clear();
    _addLog('YOU', text);
    setState(() => _sending = true);
    try {
      await widget.client.sendCommand(text);
    } catch (e) {
      _addLog('ERR', e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _wake() async {
    try {
      await widget.client.wake();
      _addLog('SYS', 'Wake signal sent.');
    } catch (e) {
      _addLog('ERR', e.toString());
    }
  }

  Future<void> _pickAndUploadFile() async {
    if (_uploading) return;
    final res = await FilePicker.platform.pickFiles();
    if (res == null || res.files.single.path == null) return;

    setState(() => _uploading = true);
    try {
      final name = await widget.client.uploadFile(File(res.files.single.path!));
      _addLog('FILE', 'Sent $name to desktop.');
    } catch (e) {
      _addLog('ERR', 'Upload failed: $e');
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _disconnect() async {
    await _sub?.cancel();
    widget.client.dispose();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(builder: (_) => const ConnectScreen()),
    );
  }

  @override
  void dispose() {
    _sub?.cancel();
    _cmdCtrl.dispose();
    _scrollCtrl.dispose();
    widget.client.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const cyan = Color(0xFF00D4FF);
    const panel = Color(0xFF010D14);
    const border = Color(0xFF0D3347);

    return Scaffold(
      appBar: AppBar(
        backgroundColor: panel,
        title: Row(
          children: [
            const Text(
              'J.A.R.V.I.S.',
              style: TextStyle(
                color: cyan,
                fontWeight: FontWeight.bold,
                letterSpacing: 2,
              ),
            ),
            const SizedBox(width: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                border: Border.all(color: const Color(0xFF00FF88)),
                color: const Color(0xFF011520),
              ),
              child: Text(
                _state,
                style: const TextStyle(
                  color: Color(0xFF00FF88),
                  fontSize: 10,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Wake Jarvis',
            icon: const Icon(Icons.bolt, color: Color(0xFFFFB547)),
            onPressed: _wake,
          ),
          IconButton(
            tooltip: 'Upload File',
            icon: _uploading
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: cyan),
                  )
                : const Icon(Icons.upload_file, color: cyan),
            onPressed: _uploading ? null : _pickAndUploadFile,
          ),
          IconButton(
            tooltip: 'Disconnect',
            icon: const Icon(Icons.logout, color: Color(0xFFFF3355)),
            onPressed: _disconnect,
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView.builder(
              controller: _scrollCtrl,
              padding: const EdgeInsets.all(12),
              itemCount: _logs.length,
              itemBuilder: (_, i) {
                final entry = _logs[i];
                final tagColor = switch (entry.tag) {
                  'YOU' => const Color(0xFFFFB547),
                  'JARVIS' => cyan,
                  'ERR' => const Color(0xFFFF3355),
                  'FILE' => const Color(0xFF00FF88),
                  _ => const Color(0xFF5AB8CC),
                };
                return Container(
                  margin: const EdgeInsets.only(bottom: 8),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: panel,
                    border: Border.all(color: border),
                  ),
                  child: RichText(
                    text: TextSpan(
                      children: [
                        TextSpan(
                          text: '[${entry.tag}] ',
                          style: TextStyle(
                            color: tagColor,
                            fontWeight: FontWeight.bold,
                            fontSize: 12,
                          ),
                        ),
                        TextSpan(
                          text: entry.text,
                          style: const TextStyle(
                            color: Color(0xFF8FFCFF),
                            fontSize: 13,
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
          ),
          Container(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
            decoration: const BoxDecoration(
              color: panel,
              border: Border(top: BorderSide(color: border)),
            ),
            child: SafeArea(
              top: false,
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _cmdCtrl,
                      style: const TextStyle(color: Color(0xFF8FFCFF)),
                      decoration: const InputDecoration(
                        hintText: 'Send a command to Jarvis…',
                        hintStyle: TextStyle(color: Color(0xFF3A8A9A)),
                        filled: true,
                        fillColor: Color(0xFF00060A),
                        contentPadding: EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 10,
                        ),
                        enabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: border),
                        ),
                        focusedBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: cyan),
                        ),
                      ),
                      onSubmitted: (_) => _sendCommand(),
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    height: 46,
                    child: ElevatedButton(
                      onPressed: _sending ? null : _sendCommand,
                      style: ElevatedButton.styleFrom(
                        backgroundColor: const Color(0xFF001F2E),
                        foregroundColor: cyan,
                        side: const BorderSide(color: cyan),
                        shape: const RoundedRectangleBorder(),
                      ),
                      child: const Icon(Icons.send),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _LogEntry {
  const _LogEntry({required this.tag, required this.text});
  final String tag;
  final String text;
}
