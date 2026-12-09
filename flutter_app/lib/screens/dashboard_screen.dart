import 'package:flutter/material.dart';
import '../models/task_models.dart';
import '../services/api_service.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({
    super.key,
    required this.apiUrl,
    required this.demoMode,
    required this.lastTriage,
    required this.onRescan,
    required this.onDisconnect,
  });

  final String apiUrl;
  final bool demoMode;
  final TriageResponse? lastTriage;
  final VoidCallback onRescan;
  final VoidCallback onDisconnect;

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  List<TaskItem> _tasks = const [];
  List<TaskItem> _urgentAlerts = const [];
  bool _loading = false;
  String _statusFilter = 'All';
  String _priorityFilter = 'All';
  bool _showFilteredEmails = false;

  String get _source => widget.demoMode ? 'demo' : 'gmail';

  @override
  void initState() {
    super.initState();
    _urgentAlerts = widget.lastTriage?.urgentAlerts ?? const [];
    _loadTasks();
  }

  Future<void> _loadTasks() async {
    setState(() => _loading = true);
    try {
      final api = ApiService(widget.apiUrl);
      final data = await api.fetchTasks(source: _source);
      if (!mounted) return;
      setState(() {
        _tasks = data.tasks;
        _urgentAlerts = data.urgentAlerts;
      });
    } catch (err) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Could not refresh tasks: ${err.toString().replaceFirst("Exception: ", "")}',
          ),
        ),
      );
    } finally {
      if (mounted) {
        setState(() => _loading = false);
      }
    }
  }

  Future<void> _toggleTask(TaskItem item) async {
    final nextStatus = item.isCompleted ? 'Pending' : 'Completed';
    setState(() {
      _tasks = _tasks
          .map(
            (t) => t.id == item.id
                ? t.copyWith(
                    status: nextStatus,
                    isUrgent:
                        nextStatus == 'Pending' &&
                        (t.priority == 'High' || t.dueWithin48h),
                  )
                : t,
          )
          .toList();
    });

    try {
      final api = ApiService(widget.apiUrl);
      final updated = await api.toggleTaskStatus(
        item.id,
        status: nextStatus,
        source: _source,
      );
      if (!mounted) return;
      setState(() {
        _urgentAlerts = updated.urgentAlerts;
        _tasks = _tasks
            .map((t) => t.id == item.id ? updated.task : t)
            .toList();
      });
    } catch (err) {
      if (!mounted) return;
      await _loadTasks();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Failed to update task: $err')),
      );
    }
  }

  Future<void> _showAddTaskDialog() async {
    final titleCtrl = TextEditingController();
    final deadlineCtrl = TextEditingController();
    String selectedPriority = 'Medium';

    final created = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Add Manual Task'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: titleCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Task Description',
                    hintText: 'Submit capstone slides',
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: deadlineCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Deadline (YYYY-MM-DD or blank)',
                    hintText: '2026-12-12',
                  ),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: selectedPriority,
                  decoration: const InputDecoration(labelText: 'Priority'),
                  items: const [
                    DropdownMenuItem(value: 'High', child: Text('High')),
                    DropdownMenuItem(value: 'Medium', child: Text('Medium')),
                    DropdownMenuItem(value: 'Low', child: Text('Low')),
                  ],
                  onChanged: (val) {
                    if (val != null) {
                      setDialogState(() => selectedPriority = val);
                    }
                  },
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () async {
                final title = titleCtrl.text.trim();
                if (title.isEmpty) return;
                try {
                  final api = ApiService(widget.apiUrl);
                  final res = await api.createManualTask(
                    task: title,
                    deadline: deadlineCtrl.text.trim(),
                    priority: selectedPriority,
                    source: _source,
                  );
                  if (!ctx.mounted) return;
                  if (mounted) {
                    setState(() {
                      _tasks = [res.task, ..._tasks];
                      _urgentAlerts = res.urgentAlerts;
                    });
                  }
                  Navigator.of(ctx).pop(true);
                } catch (err) {
                  if (!ctx.mounted) return;
                  ScaffoldMessenger.of(ctx).showSnackBar(
                    SnackBar(content: Text('Could not create task: $err')),
                  );
                }
              },
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );

    titleCtrl.dispose();
    deadlineCtrl.dispose();
    if (created == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Task saved to backend.')),
      );
    }
  }

  Future<void> _resetDemoTasks() async {
    try {
      await ApiService(widget.apiUrl).clearTasks(source: 'demo');
      if (!mounted) return;
      widget.onRescan();
    } catch (err) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Reset failed: $err')),
      );
    }
  }

  List<TaskItem> get _filteredTasks {
    return _tasks.where((t) {
      if (_statusFilter != 'All' && t.status != _statusFilter) return false;
      if (_priorityFilter != 'All' && t.priority != _priorityFilter) {
        return false;
      }
      return true;
    }).toList();
  }

  @override
  Widget build(BuildContext context) {
    final activeCount = _tasks.where((t) => !t.isCompleted).length;
    final ignoredCount = widget.lastTriage?.ignoredCount ?? 0;
    final visibleTasks = _filteredTasks;
    final triage = widget.lastTriage;

    return Scaffold(
      backgroundColor: const Color(0xFFF8FAFC),
      appBar: AppBar(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              widget.demoMode ? 'Demo Mode • Sample Inbox' : 'Gmail • Read-Only',
              style: const TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w700,
                color: Color(0xFF4F46E5),
              ),
            ),
            const Text(
              'Inbox-to-Task Dashboard',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Add Task',
            onPressed: _showAddTaskDialog,
            icon: const Icon(Icons.add_task_outlined),
          ),
          IconButton(
            tooltip: 'Disconnect / Switch Mode',
            onPressed: widget.onDisconnect,
            icon: const Icon(Icons.logout_rounded),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _loadTasks,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (triage?.usedFallback == true) ...[
              Container(
                padding: const EdgeInsets.all(10),
                margin: const EdgeInsets.only(bottom: 12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFFFBEB),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: const Color(0xFFFDE68A)),
                ),
                child: const Text(
                  'Demo Preview active (configure GEMINI_API_KEY in backend environment for live Gemini reasoning).',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: Color(0xFF92400E),
                  ),
                ),
              ),
            ],
            _UrgentAlertBanner(urgentAlerts: _urgentAlerts),
            const SizedBox(height: 12),
            Row(
              children: [
                _MetricCard(
                  label: 'Active Tasks',
                  value: '$activeCount',
                  valueColor: const Color(0xFF0F172A),
                ),
                const SizedBox(width: 10),
                _MetricCard(
                  label: 'Urgent',
                  value: '${_urgentAlerts.length}',
                  valueColor: _urgentAlerts.isNotEmpty
                      ? const Color(0xFFDC2626)
                      : const Color(0xFF059669),
                ),
                const SizedBox(width: 10),
                _MetricCard(
                  label: 'Filtered Out',
                  value: '$ignoredCount',
                  valueColor: const Color(0xFF0F172A),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  flex: 3,
                  child: FilledButton.icon(
                    onPressed: widget.onRescan,
                    icon: const Icon(Icons.refresh_rounded, size: 18),
                    label: const Text(
                      'Re-scan Inbox',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  flex: 2,
                  child: OutlinedButton.icon(
                    onPressed: _showAddTaskDialog,
                    icon: const Icon(Icons.add, size: 18),
                    label: const Text('Add Task'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final s in const ['All', 'Pending', 'Completed']) ...[
                    ChoiceChip(
                      label: Text(s),
                      selected: _statusFilter == s,
                      onSelected: (_) => setState(() => _statusFilter = s),
                    ),
                    const SizedBox(width: 8),
                  ],
                  for (final p in const ['All', 'High', 'Medium', 'Low']) ...[
                    ChoiceChip(
                      label: Text(p == 'All' ? 'All Priorities' : p),
                      selected: _priorityFilter == p,
                      onSelected: (_) => setState(() => _priorityFilter = p),
                    ),
                    const SizedBox(width: 8),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 8),
            if (_loading && _tasks.isEmpty)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (visibleTasks.isEmpty)
              Card(
                color: Colors.white,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                  side: const BorderSide(color: Color(0xFFE2E8F0)),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    children: [
                      Text(
                        !widget.demoMode && triage != null
                            ? 'Scanned ${triage.emailsScanned} Gmail emails — 0 actionable tasks'
                            : 'No tasks match current filters',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: Color(0xFF0F172A),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        !widget.demoMode && triage != null
                            ? 'Gemini filtered ${triage.ignoredCount} promotional/notification emails.'
                            : 'Pull down to refresh or tap Re-scan Inbox.',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 13,
                          color: Color(0xFF64748B),
                        ),
                      ),
                    ],
                  ),
                ),
              )
            else
              for (final item in visibleTasks)
                _TaskCard(
                  item: item,
                  onToggle: () => _toggleTask(item),
                ),
            if (triage != null && triage.ignoredEmails.isNotEmpty) ...[
              const SizedBox(height: 16),
              OutlinedButton.icon(
                onPressed: () {
                  setState(() => _showFilteredEmails = !_showFilteredEmails);
                },
                icon: Icon(
                  _showFilteredEmails
                      ? Icons.keyboard_arrow_up
                      : Icons.keyboard_arrow_down,
                ),
                label: Text(
                  '${_showFilteredEmails ? "Hide" : "View"} ${triage.ignoredEmails.length} Filtered Emails (${triage.emailsScanned} scanned)',
                ),
              ),
              if (_showFilteredEmails)
                Card(
                  color: Colors.white,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                    side: const BorderSide(color: Color(0xFFE2E8F0)),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        for (final ig in triage.ignoredEmails) ...[
                          Text(
                            ig.subject,
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 13,
                            ),
                          ),
                          Text(
                            ig.sender,
                            style: const TextStyle(
                              fontSize: 11.5,
                              color: Color(0xFF64748B),
                            ),
                          ),
                          Text(
                            ig.reason,
                            style: const TextStyle(
                              fontSize: 11.5,
                              color: Color(0xFF4F46E5),
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          const Divider(),
                        ],
                      ],
                    ),
                  ),
                ),
            ],
            if (widget.demoMode) ...[
              const SizedBox(height: 10),
              TextButton(
                onPressed: _resetDemoTasks,
                child: const Text('Reset Demo Database & Re-scan'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _UrgentAlertBanner extends StatelessWidget {
  const _UrgentAlertBanner({required this.urgentAlerts});

  final List<TaskItem> urgentAlerts;

  @override
  Widget build(BuildContext context) {
    if (urgentAlerts.isEmpty) {
      return Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: const Color(0xFFECFDF5),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: const Color(0xFFA7F3D0)),
        ),
        child: const Row(
          children: [
            Icon(Icons.check_circle, color: Color(0xFF059669), size: 20),
            SizedBox(width: 8),
            Expanded(
              child: Text(
                'No urgent High-priority or <48h tasks pending.',
                style: TextStyle(
                  color: Color(0xFF065F46),
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                ),
              ),
            ),
          ],
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFFFEF2F2),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFFECACA)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.warning_amber_rounded,
                color: Color(0xFFDC2626),
                size: 20,
              ),
              const SizedBox(width: 6),
              Text(
                'Urgent Alerts (${urgentAlerts.length})',
                style: const TextStyle(
                  color: Color(0xFF991B1B),
                  fontSize: 15,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          for (final alert in urgentAlerts) ...[
            const Divider(color: Color(0xFFFEE2E2), height: 12),
            Text(
              alert.task,
              style: const TextStyle(
                color: Color(0xFF7F1D1D),
                fontWeight: FontWeight.w700,
                fontSize: 13.5,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              '${alert.priority} Priority • ${alert.deadlineLabel} (${alert.deadline})',
              style: const TextStyle(
                color: Color(0xFFB91C1C),
                fontSize: 12,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({
    required this.label,
    required this.value,
    required this.valueColor,
  });

  final String label;
  final String value;
  final Color valueColor;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: const Color(0xFFE2E8F0)),
        ),
        child: Column(
          children: [
            Text(
              value,
              style: TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w800,
                color: valueColor,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              label,
              style: const TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w600,
                color: Color(0xFF64748B),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _TaskCard extends StatelessWidget {
  const _TaskCard({required this.item, required this.onToggle});

  final TaskItem item;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    final done = item.isCompleted;
    final (bg, fg, border) = switch (item.priority) {
      'High' => (
          const Color(0xFFFEE2E2),
          const Color(0xFFB91C1C),
          const Color(0xFFFCA5A5),
        ),
      'Low' => (
          const Color(0xFFECFDF5),
          const Color(0xFF047857),
          const Color(0xFFA7F3D0),
        ),
      _ => (
          const Color(0xFFFEF3C7),
          const Color(0xFFB45309),
          const Color(0xFFFCD34D),
        ),
    };

    return Card(
      color: done ? const Color(0xFFF8FAFC) : Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(top: 8),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: Color(0xFFE2E8F0)),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onToggle,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    done ? Icons.check_box : Icons.check_box_outline_blank,
                    color: done
                        ? const Color(0xFF059669)
                        : const Color(0xFF4F46E5),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      item.task,
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        decoration:
                            done ? TextDecoration.lineThrough : TextDecoration.none,
                        color: done
                            ? const Color(0xFF94A3B8)
                            : const Color(0xFF0F172A),
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 9,
                      vertical: 3,
                    ),
                    decoration: BoxDecoration(
                      color: bg,
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: border),
                    ),
                    child: Text(
                      item.priority,
                      style: TextStyle(
                        color: fg,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  Text(
                    'Due: ${item.deadline} • ${item.deadlineLabel}',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: item.dueWithin48h && !done
                          ? FontWeight.w700
                          : FontWeight.w600,
                      color: item.dueWithin48h && !done
                          ? const Color(0xFFDC2626)
                          : const Color(0xFF475569),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                'From: ${item.sender}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 12, color: Color(0xFF334155)),
              ),
              Text(
                'Email: ${item.subject}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 11.5,
                  color: Color(0xFF64748B),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
