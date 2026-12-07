import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:http/io_client.dart';
import 'package:web_socket_channel/io.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

/// Client for the Jarvis AI `dashboard/server.py` HTTP + WebSocket API.
class JarvisClient {
  JarvisClient({
    required this.baseUrl,
    this.allowSelfSignedCert = true,
  });

  final String baseUrl;
  final bool allowSelfSignedCert;

  String? _token;
  WebSocketChannel? _ws;
  StreamSubscription? _wsSub;
  final _eventsController = StreamController<Map<String, dynamic>>.broadcast();

  Stream<Map<String, dynamic>> get events => _eventsController.stream;
  bool get isAuthenticated => _token != null && _token!.isNotEmpty;

  String get _normalizedBase {
    var url = baseUrl.trim();
    if (!url.startsWith('http://') && !url.startsWith('https://')) {
      url = 'https://$url';
    }
    while (url.endsWith('/')) {
      url = url.substring(0, url.length - 1);
    }
    return url;
  }

  http.Client _createHttpClient() {
    if (!allowSelfSignedCert) {
      return http.Client();
    }
    final ioClient = HttpClient()
      ..badCertificateCallback = (cert, host, port) => true;
    return IOClient(ioClient);
  }

  Map<String, String> _authHeaders({bool jsonBody = true}) {
    final headers = <String, String>{};
    if (jsonBody) {
      headers['Content-Type'] = 'application/json';
    }
    if (_token != null && _token!.isNotEmpty) {
      headers['Authorization'] = 'Bearer $_token';
    }
    return headers;
  }

  /// Authenticate using the 6-character PIN shown in Jarvis Remote Control.
  Future<void> loginWithPin(String pin) async {
    final client = _createHttpClient();
    try {
      final resp = await client
          .post(
            Uri.parse('$_normalizedBase/login'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'pin': pin.trim().toUpperCase()}),
          )
          .timeout(const Duration(seconds: 10));

      final data = jsonDecode(resp.body) as Map<String, dynamic>;
      if (resp.statusCode != 200 || data['ok'] != true) {
        throw Exception(data['error'] ?? 'Login failed (${resp.statusCode})');
      }
      _token = data['token'] as String?;
    } finally {
      client.close();
    }
  }

  /// Open the live `/ws` stream for status, sys logs, and assistant replies.
  Future<void> connectWebSocket() async {
    if (_token == null || _token!.isEmpty) {
      throw StateError('Authenticate before opening WebSocket.');
    }
    await disconnectWebSocket();

    final uri = Uri.parse(_normalizedBase);
    final wsScheme = uri.scheme == 'https' ? 'wss' : 'ws';
    final wsUri = uri.replace(
      scheme: wsScheme,
      path: '/ws',
      queryParameters: {'token': _token!},
    );

    if (allowSelfSignedCert && wsScheme == 'wss') {
      final ioHttp = HttpClient()
        ..badCertificateCallback = (cert, host, port) => true;
      final socket = await WebSocket.connect(
        wsUri.toString(),
        customClient: ioHttp,
      );
      _ws = IOWebSocketChannel(socket);
    } else {
      _ws = IOWebSocketChannel.connect(wsUri);
    }

    _wsSub = _ws!.stream.listen(
      (raw) {
        try {
          final parsed = jsonDecode(raw.toString());
          if (parsed is Map<String, dynamic>) {
            _eventsController.add(parsed);
          }
        } catch (_) {}
      },
      onError: (err) {
        _eventsController.add({'type': 'sys', 'text': 'WebSocket error: $err'});
      },
      onDone: () {
        _eventsController.add({'type': 'status', 'state': 'disconnected'});
      },
    );
  }

  Future<void> disconnectWebSocket() async {
    await _wsSub?.cancel();
    _wsSub = null;
    await _ws?.sink.close();
    _ws = null;
  }

  /// Send a text command to Jarvis (`POST /api/command`).
  Future<void> sendCommand(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;

    final client = _createHttpClient();
    try {
      final resp = await client
          .post(
            Uri.parse('$_normalizedBase/api/command'),
            headers: _authHeaders(),
            body: jsonEncode({'text': trimmed}),
          )
          .timeout(const Duration(seconds: 10));
      if (resp.statusCode != 200) {
        throw Exception('Command failed (${resp.statusCode})');
      }
    } finally {
      client.close();
    }
  }

  /// Wake Jarvis remotely (`POST /api/wake`).
  Future<void> wake() async {
    final client = _createHttpClient();
    try {
      final resp = await client
          .post(
            Uri.parse('$_normalizedBase/api/wake'),
            headers: _authHeaders(),
          )
          .timeout(const Duration(seconds: 10));
      if (resp.statusCode != 200) {
        throw Exception('Wake failed (${resp.statusCode})');
      }
    } finally {
      client.close();
    }
  }

  /// List uploaded files (`GET /api/files`).
  Future<List<Map<String, dynamic>>> listFiles() async {
    final client = _createHttpClient();
    try {
      final resp = await client
          .get(
            Uri.parse('$_normalizedBase/api/files'),
            headers: _authHeaders(jsonBody: false),
          )
          .timeout(const Duration(seconds: 10));
      if (resp.statusCode != 200) {
        throw Exception('Failed to list files (${resp.statusCode})');
      }
      final data = jsonDecode(resp.body) as Map<String, dynamic>;
      final rawList = data['files'] as List<dynamic>? ?? const [];
      return rawList.cast<Map<String, dynamic>>();
    } finally {
      client.close();
    }
  }

  /// Upload a file to Jarvis (`POST /api/upload`).
  Future<String> uploadFile(File file) async {
    final client = _createHttpClient();
    try {
      final request = http.MultipartRequest(
        'POST',
        Uri.parse('$_normalizedBase/api/upload'),
      );
      if (_token != null && _token!.isNotEmpty) {
        request.headers['Authorization'] = 'Bearer $_token';
      }
      request.files.add(await http.MultipartFile.fromPath('file', file.path));
      final streamed = await client.send(request);
      final resp = await http.Response.fromStream(streamed);
      final data = jsonDecode(resp.body) as Map<String, dynamic>;
      if (resp.statusCode != 200 || data['ok'] != true) {
        throw Exception(data['error'] ?? 'Upload failed (${resp.statusCode})');
      }
      return data['name']?.toString() ?? file.path.split(Platform.pathSeparator).last;
    } finally {
      client.close();
    }
  }

  void dispose() {
    disconnectWebSocket();
    _eventsController.close();
  }
}
