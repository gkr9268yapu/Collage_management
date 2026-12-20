-- =====================================================================
-- MIT College App - database schema (Stage 1)
-- Target: MySQL 8.0.16+ (InnoDB, utf8mb4). All times are stored in UTC.
--
-- How to load (run from the project folder):
--   mysql -u root -p -e "CREATE DATABASE mit_college CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
--   mysql -u root -p mit_college < docs/schema.sql
--
-- Tables are created in dependency order (parents before children).
-- In Stage 2 this file is turned into Alembic migrations; keep both in sync.
-- =====================================================================

SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. Settings (global, admin-editable)
-- ---------------------------------------------------------------------
CREATE TABLE settings (
  setting_key   VARCHAR(64)  NOT NULL,
  setting_value VARCHAR(255) NOT NULL,
  description   VARCHAR(255) NULL,
  updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (setting_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 2. Programs, subjects, sections, academic sessions
-- ---------------------------------------------------------------------
CREATE TABLE programs (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code        VARCHAR(20)  NOT NULL,              -- BIT, BBA, MBA
  name        VARCHAR(150) NOT NULL,
  is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
  external_id VARCHAR(100) NULL,                  -- id in an external portal (e.g. Moodle)
  source      ENUM('local','moodle') NOT NULL DEFAULT 'local',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_programs_code (code),
  UNIQUE KEY uq_programs_external (source, external_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE subjects (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  program_id  BIGINT UNSIGNED NOT NULL,
  code        VARCHAR(30)  NOT NULL,
  name        VARCHAR(150) NOT NULL,              -- e.g. Information Technology
  credits     DECIMAL(4,1) NULL,
  is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
  external_id VARCHAR(100) NULL,
  source      ENUM('local','moodle') NOT NULL DEFAULT 'local',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_subjects_program_code (program_id, code),
  UNIQUE KEY uq_subjects_external (source, external_id),
  CONSTRAINT fk_subjects_program FOREIGN KEY (program_id) REFERENCES programs (id),
  CONSTRAINT ck_subjects_credits CHECK (credits IS NULL OR credits >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- A section is a group of students inside a program (e.g. BIT section N).
CREATE TABLE sections (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  program_id  BIGINT UNSIGNED NOT NULL,
  name        VARCHAR(20)  NOT NULL,              -- N, M, J ...
  batch_year  SMALLINT UNSIGNED NULL,             -- intake year, optional
  is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
  external_id VARCHAR(100) NULL,
  source      ENUM('local','moodle') NOT NULL DEFAULT 'local',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  -- Note: MySQL treats NULLs as distinct, so "no batch year" uniqueness is checked in the service.
  UNIQUE KEY uq_sections_program_name_batch (program_id, name, batch_year),
  UNIQUE KEY uq_sections_external (source, external_id),
  CONSTRAINT fk_sections_program FOREIGN KEY (program_id) REFERENCES programs (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- A ~2-month teaching period. planned = only admin sees it.
CREATE TABLE academic_sessions (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name        VARCHAR(100) NOT NULL,              -- e.g. "Jan-Feb 2027"
  start_date  DATE NOT NULL,
  end_date    DATE NOT NULL,
  weeks       TINYINT UNSIGNED NOT NULL DEFAULT 8,
  status      ENUM('planned','current','completed') NOT NULL DEFAULT 'planned',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_academic_sessions_name (name),
  KEY ix_academic_sessions_status (status),
  CONSTRAINT ck_academic_sessions_dates CHECK (end_date >= start_date),
  CONSTRAINT ck_academic_sessions_weeks CHECK (weeks BETWEEN 1 AND 52)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 3. Users and login
-- ---------------------------------------------------------------------
CREATE TABLE users (
  id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  role                 ENUM('admin','teacher','student') NOT NULL,
  login_id             VARCHAR(50)  NOT NULL,     -- student no / employee no
  email                VARCHAR(190) NULL,
  password_hash        VARCHAR(255) NOT NULL,     -- bcrypt/argon2 hash, never the password
  full_name            VARCHAR(150) NOT NULL,
  phone                VARCHAR(30)  NULL,
  avatar_file_id       BIGINT UNSIGNED NULL,      -- FK added after `files` is created
  is_active            BOOLEAN NOT NULL DEFAULT TRUE,
  must_change_password BOOLEAN NOT NULL DEFAULT TRUE,
  last_login_at        DATETIME NULL,
  external_id          VARCHAR(100) NULL,
  source               ENUM('local','moodle') NOT NULL DEFAULT 'local',
  created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_role_login (role, login_id),
  UNIQUE KEY uq_users_email (email),
  UNIQUE KEY uq_users_external (source, external_id),
  KEY ix_users_full_name (full_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE student_profiles (
  user_id         BIGINT UNSIGNED NOT NULL,
  student_no      VARCHAR(50)  NOT NULL,
  program_id      BIGINT UNSIGNED NOT NULL,
  section_id      BIGINT UNSIGNED NULL,           -- NULL until admin places the student
  batch_year      SMALLINT UNSIGNED NULL,
  date_of_birth   DATE NULL,
  guardian_name   VARCHAR(150) NULL,
  guardian_phone  VARCHAR(30)  NULL,
  address         VARCHAR(255) NULL,
  created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_student_profiles_no (student_no),
  KEY ix_student_profiles_program_section (program_id, section_id),
  CONSTRAINT fk_student_profiles_user    FOREIGN KEY (user_id)    REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_student_profiles_program FOREIGN KEY (program_id) REFERENCES programs (id),
  CONSTRAINT fk_student_profiles_section FOREIGN KEY (section_id) REFERENCES sections (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE teacher_profiles (
  user_id      BIGINT UNSIGNED NOT NULL,
  employee_no  VARCHAR(50)  NOT NULL,
  program_id   BIGINT UNSIGNED NULL,              -- program the teacher was added under
  designation  VARCHAR(100) NULL,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_teacher_profiles_no (employee_no),
  KEY ix_teacher_profiles_program (program_id),
  CONSTRAINT fk_teacher_profiles_user    FOREIGN KEY (user_id)    REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_teacher_profiles_program FOREIGN KEY (program_id) REFERENCES programs (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 30-day refresh tokens. Only a hash is stored, so a DB leak does not leak tokens.
CREATE TABLE refresh_tokens (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id     BIGINT UNSIGNED NOT NULL,
  token_hash  CHAR(64)     NOT NULL,              -- SHA-256 hex
  device_name VARCHAR(100) NULL,
  expires_at  DATETIME NOT NULL,
  revoked_at  DATETIME NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_refresh_tokens_hash (token_hash),
  KEY ix_refresh_tokens_user (user_id),
  CONSTRAINT fk_refresh_tokens_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 4. Files (used by avatars, submissions and announcements)
-- ---------------------------------------------------------------------
CREATE TABLE files (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  uploaded_by   BIGINT UNSIGNED NOT NULL,
  storage_path  VARCHAR(500) NOT NULL,            -- path on server disk (later: cloud key)
  original_name VARCHAR(255) NOT NULL,
  mime_type     VARCHAR(100) NOT NULL,
  size_bytes    BIGINT UNSIGNED NOT NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_files_uploaded_by (uploaded_by),
  CONSTRAINT fk_files_uploaded_by FOREIGN KEY (uploaded_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE users
  ADD CONSTRAINT fk_users_avatar FOREIGN KEY (avatar_file_id) REFERENCES files (id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------
-- 5. Class offerings, teachers and enrollments
-- ---------------------------------------------------------------------
-- One subject taught to one section during one academic session.
-- Rule checked in the service layer: subject.program_id = section.program_id.
CREATE TABLE class_offerings (
  id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  subject_id          BIGINT UNSIGNED NOT NULL,
  section_id          BIGINT UNSIGNED NOT NULL,
  academic_session_id BIGINT UNSIGNED NOT NULL,
  created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_class_offerings (subject_id, section_id, academic_session_id),
  KEY ix_class_offerings_session (academic_session_id),
  KEY ix_class_offerings_section (section_id),
  CONSTRAINT fk_class_offerings_subject FOREIGN KEY (subject_id)          REFERENCES subjects (id),
  CONSTRAINT fk_class_offerings_section FOREIGN KEY (section_id)          REFERENCES sections (id),
  CONSTRAINT fk_class_offerings_session FOREIGN KEY (academic_session_id) REFERENCES academic_sessions (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- The core of teacher permissions: a teacher may only touch offerings listed here.
CREATE TABLE teacher_assignments (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  class_offering_id BIGINT UNSIGNED NOT NULL,
  teacher_id        BIGINT UNSIGNED NOT NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_teacher_assignments (class_offering_id, teacher_id),
  KEY ix_teacher_assignments_teacher (teacher_id),
  CONSTRAINT fk_teacher_assignments_offering FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id) ON DELETE CASCADE,
  CONSTRAINT fk_teacher_assignments_teacher  FOREIGN KEY (teacher_id)        REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- The core of student permissions: a student only sees offerings listed here.
CREATE TABLE enrollments (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  class_offering_id BIGINT UNSIGNED NOT NULL,
  student_id        BIGINT UNSIGNED NOT NULL,
  status            ENUM('active','dropped') NOT NULL DEFAULT 'active',
  external_id       VARCHAR(100) NULL,
  source            ENUM('local','moodle') NOT NULL DEFAULT 'local',
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_enrollments (class_offering_id, student_id),
  KEY ix_enrollments_student (student_id),
  CONSTRAINT fk_enrollments_offering FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id),
  CONSTRAINT fk_enrollments_student  FOREIGN KEY (student_id)        REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 6. Attendance (one sheet per offering per day)
-- ---------------------------------------------------------------------
CREATE TABLE attendance_sheets (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  class_offering_id BIGINT UNSIGNED NOT NULL,
  sheet_date        DATE NOT NULL,
  taken_by          BIGINT UNSIGNED NOT NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_attendance_sheets_day (class_offering_id, sheet_date),
  CONSTRAINT fk_attendance_sheets_offering FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id),
  CONSTRAINT fk_attendance_sheets_taken_by FOREIGN KEY (taken_by)          REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE attendance_records (
  id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  sheet_id         BIGINT UNSIGNED NOT NULL,
  student_id       BIGINT UNSIGNED NOT NULL,
  status           ENUM('P','LP','A') NOT NULL,   -- Present, Late Present, Absent
  marked_by        BIGINT UNSIGNED NOT NULL,
  client_marked_at DATETIME NOT NULL,             -- when the teacher tapped it (phone clock, UTC)
  client_uuid      CHAR(36) NULL,                 -- set by offline sync; makes retries safe
  version          INT UNSIGNED NOT NULL DEFAULT 1,
  created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_attendance_records_student (sheet_id, student_id),
  UNIQUE KEY uq_attendance_records_client_uuid (client_uuid),
  KEY ix_attendance_records_student (student_id),
  CONSTRAINT fk_attendance_records_sheet     FOREIGN KEY (sheet_id)   REFERENCES attendance_sheets (id),
  CONSTRAINT fk_attendance_records_student   FOREIGN KEY (student_id) REFERENCES users (id),
  CONSTRAINT fk_attendance_records_marked_by FOREIGN KEY (marked_by)  REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Every change to a record is kept here (who, when, from where).
CREATE TABLE attendance_audit (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  record_id   BIGINT UNSIGNED NOT NULL,
  old_status  ENUM('P','LP','A') NULL,            -- NULL = first time marked
  new_status  ENUM('P','LP','A') NOT NULL,
  changed_by  BIGINT UNSIGNED NOT NULL,
  source      ENUM('online','offline_sync','admin') NOT NULL,
  changed_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_attendance_audit_record (record_id),
  CONSTRAINT fk_attendance_audit_record     FOREIGN KEY (record_id)  REFERENCES attendance_records (id),
  CONSTRAINT fk_attendance_audit_changed_by FOREIGN KEY (changed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 7. Grades
-- ---------------------------------------------------------------------
-- Parts of a subject's total mark. Subject total = SUM(max_marks).
-- The 'attendance' component is calculated automatically (max = attendance_max_marks setting).
CREATE TABLE grade_components (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  subject_id BIGINT UNSIGNED NOT NULL,
  name       VARCHAR(100) NOT NULL,
  type       ENUM('attendance','assignment','discussion','exam','other') NOT NULL,
  max_marks  DECIMAL(6,2) NOT NULL,
  sort_order SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  -- 1 for the attendance row, NULL otherwise -> at most one attendance component per subject
  attendance_flag TINYINT AS (IF(type = 'attendance', 1, NULL)) STORED,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_grade_components_name (subject_id, name),
  UNIQUE KEY uq_grade_components_one_attendance (subject_id, attendance_flag),
  CONSTRAINT fk_grade_components_subject FOREIGN KEY (subject_id) REFERENCES subjects (id),
  CONSTRAINT ck_grade_components_max CHECK (max_marks > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Marks typed in by teachers for exam/other components.
CREATE TABLE component_marks (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  component_id      BIGINT UNSIGNED NOT NULL,
  class_offering_id BIGINT UNSIGNED NOT NULL,
  student_id        BIGINT UNSIGNED NOT NULL,
  marks             DECIMAL(6,2) NOT NULL,
  entered_by        BIGINT UNSIGNED NOT NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_component_marks (component_id, class_offering_id, student_id),
  KEY ix_component_marks_student (student_id),
  KEY ix_component_marks_offering (class_offering_id),
  CONSTRAINT fk_component_marks_component  FOREIGN KEY (component_id)      REFERENCES grade_components (id),
  CONSTRAINT fk_component_marks_offering   FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id),
  CONSTRAINT fk_component_marks_student    FOREIGN KEY (student_id)        REFERENCES users (id),
  CONSTRAINT fk_component_marks_entered_by FOREIGN KEY (entered_by)        REFERENCES users (id),
  CONSTRAINT ck_component_marks_marks CHECK (marks >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 8. Assignments and submissions
-- ---------------------------------------------------------------------
CREATE TABLE assignments (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  class_offering_id BIGINT UNSIGNED NOT NULL,
  component_id      BIGINT UNSIGNED NULL,         -- which grade component it counts toward
  week_no           TINYINT UNSIGNED NOT NULL,
  kind              ENUM('assignment','discussion') NOT NULL,  -- discussion = DQ
  title             VARCHAR(200) NOT NULL,
  description       TEXT NULL,
  max_marks         DECIMAL(6,2) NOT NULL,
  due_at            DATETIME NULL,
  published_at      DATETIME NULL,                -- NULL = draft, students cannot see it
  created_by        BIGINT UNSIGNED NOT NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_assignments_offering_week (class_offering_id, week_no),
  CONSTRAINT fk_assignments_offering   FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id),
  CONSTRAINT fk_assignments_component  FOREIGN KEY (component_id)      REFERENCES grade_components (id),
  CONSTRAINT fk_assignments_created_by FOREIGN KEY (created_by)        REFERENCES users (id),
  CONSTRAINT ck_assignments_week CHECK (week_no >= 1),
  CONSTRAINT ck_assignments_max  CHECK (max_marks > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE assignment_questions (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  assignment_id BIGINT UNSIGNED NOT NULL,
  order_no      SMALLINT UNSIGNED NOT NULL,
  question_text TEXT NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_assignment_questions_order (assignment_id, order_no),
  CONSTRAINT fk_assignment_questions_assignment FOREIGN KEY (assignment_id) REFERENCES assignments (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE submissions (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  assignment_id BIGINT UNSIGNED NOT NULL,
  student_id    BIGINT UNSIGNED NOT NULL,
  answer_text   TEXT NULL,
  submitted_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  status        ENUM('submitted','late','graded') NOT NULL DEFAULT 'submitted',
  marks         DECIMAL(6,2) NULL,
  feedback      TEXT NULL,
  graded_by     BIGINT UNSIGNED NULL,
  graded_at     DATETIME NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_submissions (assignment_id, student_id),
  KEY ix_submissions_student (student_id),
  CONSTRAINT fk_submissions_assignment FOREIGN KEY (assignment_id) REFERENCES assignments (id),
  CONSTRAINT fk_submissions_student    FOREIGN KEY (student_id)    REFERENCES users (id),
  CONSTRAINT fk_submissions_graded_by  FOREIGN KEY (graded_by)     REFERENCES users (id),
  CONSTRAINT ck_submissions_marks CHECK (marks IS NULL OR marks >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE submission_files (
  submission_id BIGINT UNSIGNED NOT NULL,
  file_id       BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (submission_id, file_id),
  CONSTRAINT fk_submission_files_submission FOREIGN KEY (submission_id) REFERENCES submissions (id) ON DELETE CASCADE,
  CONSTRAINT fk_submission_files_file       FOREIGN KEY (file_id)       REFERENCES files (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 9. Announcements (group chat per class offering) and polls
-- ---------------------------------------------------------------------
CREATE TABLE messages (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  class_offering_id BIGINT UNSIGNED NOT NULL,
  sender_id         BIGINT UNSIGNED NOT NULL,
  type              ENUM('text','file','image','poll') NOT NULL,
  body              TEXT NULL,
  file_id           BIGINT UNSIGNED NULL,
  deleted_at        DATETIME NULL,                -- soft delete (moderation)
  deleted_by        BIGINT UNSIGNED NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_messages_offering_time (class_offering_id, created_at),
  CONSTRAINT fk_messages_offering   FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id),
  CONSTRAINT fk_messages_sender     FOREIGN KEY (sender_id)         REFERENCES users (id),
  CONSTRAINT fk_messages_file       FOREIGN KEY (file_id)           REFERENCES files (id),
  CONSTRAINT fk_messages_deleted_by FOREIGN KEY (deleted_by)        REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE polls (
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  message_id     BIGINT UNSIGNED NOT NULL,
  question       VARCHAR(500) NOT NULL,
  allow_multiple BOOLEAN NOT NULL DEFAULT FALSE,  -- single choice is enforced in the service
  closes_at      DATETIME NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_polls_message (message_id),
  CONSTRAINT fk_polls_message FOREIGN KEY (message_id) REFERENCES messages (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE poll_options (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  poll_id     BIGINT UNSIGNED NOT NULL,
  option_text VARCHAR(200) NOT NULL,
  sort_order  SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  KEY ix_poll_options_poll (poll_id),
  CONSTRAINT fk_poll_options_poll FOREIGN KEY (poll_id) REFERENCES polls (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE poll_votes (
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  poll_id        BIGINT UNSIGNED NOT NULL,
  poll_option_id BIGINT UNSIGNED NOT NULL,
  student_id     BIGINT UNSIGNED NOT NULL,
  voted_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_poll_votes (poll_option_id, student_id),
  KEY ix_poll_votes_poll_student (poll_id, student_id),
  CONSTRAINT fk_poll_votes_poll    FOREIGN KEY (poll_id)        REFERENCES polls (id) ON DELETE CASCADE,
  CONSTRAINT fk_poll_votes_option  FOREIGN KEY (poll_option_id) REFERENCES poll_options (id) ON DELETE CASCADE,
  CONSTRAINT fk_poll_votes_student FOREIGN KEY (student_id)     REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
-- 10. Default settings
-- ---------------------------------------------------------------------
INSERT INTO settings (setting_key, setting_value, description) VALUES
  ('lp_weight',            '0.5', 'How much a Late Present (LP) counts compared to Present (P = 1)'),
  ('attendance_max_marks', '68',  'Marks for 100% attendance'),
  ('past_edit_days',       '7',   'Days a teacher can still edit past attendance; older = admin only'),
  ('weeks_per_session',    '8',   'Default length of an academic session in weeks'),
  ('assignments_per_week', '1',   'Assignments expected per week'),
  ('dq_per_week_min',      '2',   'Minimum discussion questions per week'),
  ('dq_per_week_max',      '3',   'Maximum discussion questions per week'),
  ('session_days',         '30',  'How long a login stays valid (refresh token lifetime)');
