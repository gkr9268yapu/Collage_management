import 'package:material_ui/material_ui.dart';

import '../../data/models.dart';

/// One feature on the home screen: a square tile, or a wide row under the tiles (Teachers).
class HomeTile {
  const HomeTile(this.key, this.label, this.icon, {required this.stage, required this.about, this.wide = false});

  final String key;
  final String label;
  final IconData icon;

  /// The build stage in which this feature arrives.
  final String stage;
  final String about;

  /// A full-width row ("Teachers  >") instead of a square tile.
  final bool wide;
}

const _attendances = HomeTile(
  'attendances',
  'Attendance',
  Icons.check_rounded,
  stage: '4',
  about: "Take or see attendance (P, LP, A), starting with today's.",
);
const _assignments = HomeTile(
  'assignments',
  'Assignments',
  Icons.description_rounded,
  stage: '5',
  about: 'Weekly assignments, discussion questions, submissions and marks.',
);
const _students = HomeTile(
  'students',
  'Students',
  Icons.local_library_rounded,
  stage: '3b',
  about: 'Add, search and import students; place them in sections.',
);
const _courseAdmin = HomeTile(
  'course',
  'Course',
  Icons.school_rounded,
  stage: '3b',
  about: 'Programs, subjects, sections, academic sessions and classes.',
);
const _course = HomeTile(
  'course',
  'Course',
  Icons.school_rounded,
  stage: '5',
  about: 'Your subjects for this session and previous ones, with marks.',
);
const _announcement = HomeTile(
  'announcement',
  'Announcement',
  Icons.chat_rounded,
  stage: '7',
  about: 'Group chat per subject and section: messages, files and polls.',
);
const _grade = HomeTile(
  'grade',
  'Grade',
  Icons.workspace_premium_rounded,
  stage: '5',
  about: 'Marks per subject: DQ, assignments, class activity, attendance (100% = 68), total and letter.',
);
const _teachers = HomeTile(
  'teachers',
  'Teachers',
  Icons.groups_rounded,
  stage: '3b',
  about: 'Add, search and import teachers; assign them to classes.',
  wide: true,
);
const _myTeachers = HomeTile(
  'teachers',
  'Teachers',
  Icons.groups_rounded,
  stage: '10c', // built: /my-teachers
  about: 'The teachers of your subjects this session, with their email; tap one to open the class chat.',
  wide: true,
);

/// Features per role, in the order of the home-screen design (Stage 10a). Wide rows come last.
List<HomeTile> tilesFor(Role role) => switch (role) {
  Role.admin => const [_attendances, _assignments, _grade, _courseAdmin, _announcement, _students, _teachers],
  Role.teacher => const [_attendances, _assignments, _grade, _course, _announcement],
  Role.student => const [_attendances, _assignments, _grade, _course, _announcement, _myTeachers],
};

/// Square tiles per row (the same for every role in the new design).
int columnsFor(Role role) => 3;

HomeTile? findTile(Role role, String key) {
  for (final t in tilesFor(role)) {
    if (t.key == key) return t;
  }
  return null;
}
