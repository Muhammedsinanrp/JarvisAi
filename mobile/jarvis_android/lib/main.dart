import 'package:flutter/material.dart';

import 'screens/connect_screen.dart';

void main() {
  runApp(const JarvisAndroidApp());
}

class JarvisAndroidApp extends StatelessWidget {
  const JarvisAndroidApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Jarvis AI',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: const Color(0xFF00060A),
        colorScheme: const ColorScheme.dark(
          primary: Color(0xFF00D4FF),
          secondary: Color(0xFFFF6B00),
          surface: Color(0xFF010D14),
        ),
        useMaterial3: true,
      ),
      home: const ConnectScreen(),
    );
  }
}
