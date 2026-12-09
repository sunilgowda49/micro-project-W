import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:agentic_inbox_organizer/main.dart';

void main() {
  testWidgets('Renders Connect Gmail landing screen', (WidgetTester tester) async {
    await tester.pumpWidget(const InboxOrganizerApp());
    expect(find.text('Agentic Inbox-to-Task Organizer'), findsOneWidget);
    expect(find.text('Connect Gmail'), findsOneWidget);
    expect(find.text('Try Demo Mode'), findsOneWidget);
    expect(find.byType(FilledButton), findsNWidgets(2));
  });
}
