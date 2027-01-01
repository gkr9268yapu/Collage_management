// Made by backend/scripts/portal_types.py from the server's schemas. Don't edit by hand.
export interface AbsentDay {
  day: string
  today: string
  classes_taken: number
  classes_total: number
  students: AbsentStudent[]
}
export interface AbsentStudent {
  id: number
  login_id: string
  full_name: string
  program: string
  section: string | null
  phones: PhoneOut[]
  missed: MissedClass[]
  state: 'to_call' | 'leave_waits' | 'called'
  call: CallOut | null
  earlier: CallOut[]
  why_not: string | null
}
export interface AcademicSessionBrief {
  id: number
  name: string
  status: string
  weeks: number
}
export interface AcademicSessionIn {
  name: string
  start_date: string
  end_date: string
  weeks?: number
  status?: 'planned' | 'current' | 'completed'
  class_weekdays?: number[]
  holidays?: HolidayIn[]
}
export interface AcademicSessionOut {
  id: number
  name: string
  start_date: string
  end_date: string
  weeks: number
  status: string
  class_weekdays: number[]
  holidays: HolidayOut[]
  class_days: number
}
export interface AcademicSessionUpdate {
  name?: string | null
  start_date?: string | null
  end_date?: string | null
  weeks?: number | null
  class_weekdays?: number[] | null
  holidays?: HolidayIn[] | null
}
export interface AccessIn {
  levels: ('founder' | 'management' | 'admin' | 'head' | 'numbers' | 'records' | 'inquiry' | 'admission' | 'enrollment' | 'reception' | 'hr')[]
  rights?: ('see_reports' | 'see_students' | 'see_employees' | 'see_salaries' | 'see_ratings' | 'decide_leave' | 'decide_section' | 'decide_salaries' | 'decide_access')[]
  head?: HeadIn | null
}
export interface AccessOut {
  people: PersonAccess[]
  levels: LevelOut[]
  programs: ProgramBrief[]
  answered_by: string
  can_choose_answers: boolean
}
export interface AccountIn {
  bank: string
  account_name: string
  account_number: string
}
export interface AccountsIn {
  confirmed: boolean
}
export interface ActiveIn {
  is_active: boolean
}
export interface AdminRequestOut {
  id: number
  kind: 'leave' | 'section_change' | 'study_break' | 'come_back'
  status: 'waiting' | 'with_office' | 'approved' | 'refused' | 'taken_back'
  reason: string
  first_day: string
  last_day: string
  whole_days: boolean
  classes: RequestClass[]
  sent_at: string
  sent_late: boolean
  file: FileOut | null
  answer: string | null
  answered_at: string | null
  from_section: string | null
  to_section: string | null
  takes_effect: 'next_session' | 'now' | null
  by_office: boolean
  advice: string | null
  started: boolean
  student: RequestStudent
  asked_by: string | null
  checked_by: string | null
  checked_at: string | null
  to_section_id: number | null
  marks_rule: 'by_week' | 'attendance_only' | null
  breaks: BreaksOut | null
  why_not: string | null
  answered_by: string | null
  change_id: number | null
}
export interface AdmissionReport {
  sessions: SessionName[]
  programs: ProgramName[]
  session_id: number | null
  program_id: number | null
  by_session: SessionSteps[]
  by_program: ProgramSteps[]
  genders: AskedGenders
  provinces: Province[]
  not_coming: WhyNot[]
  waiting: WaitingNow
  no_session: number
}
export interface AgreeIn {
  slip_ids: number[]
  total: number | string
}
export interface AnswerIn {
  answer: string
}
export interface AnswersIn {
  answered_by: 'both' | 'management'
}
export interface AppStepCodeIn {
  ticket: string
  code: string
  device_key: string
}
export interface AppStepOut {
  ticket: string
  first: boolean
  needs_email: boolean
  may_change_email: boolean
  email: string | null
  problem: string | null
  backup: boolean
  wait_seconds: number
  minutes: number
  device_key: string
}
export interface ApplicantChoices {
  programs: ProgramBrief[]
  sessions: SessionChoice[]
  next_session_id: number | null
  provinces: Record<string, string[]>
}
export interface ApplicantFile {
  id: number
  name: string
  mime_type: string
  size_bytes: number
  right: boolean
  checked_by: string | null
  removed_at: string | null
}
export interface ApplicantIn {
  full_name: string
  phone: string
  program_id: number
  gender?: string | null
  province?: string | null
  district?: string | null
  academic_session_id?: number | null
  wish?: string | null
  same_phone_ok?: boolean
}
export interface ApplicationIn {
  full_name: string
  program_id: number
  academic_session_id?: number | null
  wish?: string | null
  details?: Record<string, string | null>
}
export interface ApplicationOut {
  id: number
  full_name: string
  program: string
  applied_at: string
  status: 'asked' | 'not_coming' | 'applied' | 'accepted' | 'refused'
  missing: number
  unchecked: number
  papers_asked: boolean
  program_id: number
  phone: string
  asked_on: string
  academic_session_id: number | null
  session: string | null
  wish: string | null
  direct: boolean
  notes: NoteOut[]
  papers: PaperOut[]
  removed: ApplicantFile[]
  removed_from: Record<string, string>
  details: DetailGroup[]
  answer: string | null
  answered_by: string | null
  answered_at: string | null
  can_delete: boolean
  is_student: boolean
}
export interface ApplicationRow {
  id: number
  full_name: string
  program: string
  applied_at: string
  status: 'asked' | 'not_coming' | 'applied' | 'accepted' | 'refused'
  missing: number
  unchecked: number
  papers_asked: boolean
}
export interface ApplicationsOut {
  waiting: number
  accepted: number
  refused: number
  steps: StepsOut
  total: number
  applications: ApplicationRow[]
}
export interface ApprovalsBoardOut {
  waiting: AdminRequestOut[]
  waiting_total: number
  for_others: number
  with_admin: ComingRequest[]
  with_admin_total: number
  answered: AdminRequestOut[]
}
export interface AskForIn {
  advice?: string | null
  section_id?: number | null
  takes_effect?: 'next_session' | 'now' | null
  marks_rule?: 'by_week' | 'attendance_only' | null
  student_id: number
  kind: 'section_change' | 'study_break'
  reason: string
  first_day?: string | null
  back_on?: string | null
}
export interface AskIn {
  question: string
}
export interface AskTimeIn {
  day: string
  arrived: string
  left?: string | null
  reason: string
}
export interface AskedGenders {
  women: number
  men: number
  other: number
  unknown: number
}
export interface AskedIn {
  asked: boolean
}
export interface AssignmentIn {
  kind: 'assignment' | 'discussion'
  week_no: number
  title: string
  description?: string | null
  max_marks: number | string
  due_at?: string | null
  end_at?: string | null
  questions?: string[]
  publish?: boolean
}
export interface AssignmentOut {
  id: number
  offering_id: number
  kind: 'assignment' | 'discussion'
  week_no: number
  title: string
  description: string | null
  max_marks: number
  due_at: string | null
  end_at: string | null
  published: boolean
  questions: string[]
  now: string
  open: boolean
  penalty_per_day: number
  counts: Counts | null
  mine: Result | null
}
export interface AssignmentUpdate {
  kind: 'assignment' | 'discussion'
  week_no: number
  title: string
  description?: string | null
  max_marks: number | string
  due_at?: string | null
  end_at?: string | null
  questions?: string[]
  publish?: boolean | null
}
export interface AudienceIn {
  audience: 'all' | 'programs' | 'sections' | 'subjects' | 'classes'
  ids?: number[]
  with_staff?: boolean
}
export interface BackupCodesOut {
  codes: string[]
}
export interface BreakOut {
  first_day: string
  back_on: string | null
  ended_on: string | null
  came_back: boolean
  days: number
}
export interface BreaksOut {
  breaks: BreakOut[]
  days: number
}
export interface BringBackIn {
  section_id?: number | null
  reason: string
}
export interface CallIn {
  day: string
  result: 'reason' | 'no_answer'
  reason?: string | null
  correct?: boolean
}
export interface CallNoteIn {
  text?: string | null
  next_call: string | null
}
export interface CallOut {
  result: 'reason' | 'no_answer'
  reason: string | null
  called_by: string
  called_at: string
}
export interface ChangeDetail {
  change: ChangeOut
  reverts: ChangeLink | null
  items: ChangeItem[]
  items_total: number
  can_revert: boolean
  why_not: string | null
  warnings: string[]
  also: ChangeItem[]
}
export interface ChangeField {
  name: string
  old: string | null
  new: string | null
}
export interface ChangeItem {
  what: string
  label: string
  action: 'added' | 'changed' | 'deleted'
  fields: ChangeField[]
}
export interface ChangeLink {
  id: number
  title: string
  actor_name: string
  made_at: string
}
export interface ChangeOut {
  id: number
  made_at: string
  actor_name: string
  level: string
  kind: 'access' | 'people' | 'programs' | 'sessions' | 'classes' | 'enrollments' | 'grades' | 'settings' | 'attendance' | 'marks' | 'work' | 'resources' | 'notices' | 'requests' | 'leave' | 'times' | 'salary' | 'calls' | 'applicants' | 'timetable'
  offering_id: number | null
  title: string
  reason: string | null
  reverted_by: ChangeLink | null
}
export interface ChangePasswordIn {
  current_password: string
  new_password: string
}
export interface ChatOut {
  offering: OfferingOut
  unread: number
  last_message: LastMessage | null
  can_post: boolean
}
export interface Choice {
  id: number
  name: string
  program_id: number | null
}
export interface ChooseTeacherIn {
  offering_id: number
  for_day: string
  teacher_id: number
}
export interface ClassHourIn {
  id?: number | null
  shift: string
  start: string
  end: string
}
export interface ClassHourOut {
  id: number
  shift: string
  number: number
  start: string
  end: string
  used: number
}
export interface ClassHoursIn {
  hours: ClassHourIn[]
}
export interface ClassKey {
  offering_id: number
  for_day: string
}
export interface ClassKeyIn {
  offering_id: number
  for_day: string
}
export interface ClassPartIn {
  id?: number | null
  name: string
  max_marks: number | string
}
export interface ClassPartsIn {
  parts: ClassPartIn[]
  remove_marks?: boolean
}
export interface ClassTimesIn {
  usual?: TimeIn | null
  days?: DayTimeIn[]
  anyway?: boolean
}
export interface ClassTimesOut {
  offering_id: number
  class_weekdays: number[]
  usual: TimeOut | null
  days: DayTimeOut[]
}
export interface ClassWithoutTime {
  offering_id: number
  subject: SubjectBrief
  program: string
  section: SectionBrief
  teachers: UserBrief[]
}
export interface ClassesIn {
  classes: ClassKey[]
}
export interface CollegeOut {
  name: string | null
  short_name: string | null
}
export interface ComeBackIn {
  back_on: string
  reason: string
}
export interface ComingRequest {
  id: number
  kind: 'leave' | 'section_change' | 'study_break' | 'come_back'
  student: RequestStudent
  sent_at: string
  first_day: string
  last_day: string
  from_section: string | null
  to_section: string | null
}
export interface ComingUp {
  id: number
  text: string
  event_date: string
  sent_to: string
}
export interface ComponentIn {
  id?: number | null
  name: string
  type: 'assignment' | 'discussion' | 'exam' | 'other'
  max_marks: number | string
}
export interface ComponentOut {
  id: number | null
  name: string
  type: 'attendance' | 'assignment' | 'discussion' | 'exam' | 'other'
  max_marks: number
  typed: boolean
  class_only: boolean
}
export interface ComponentsIn {
  components: ComponentIn[]
}
export interface ContactIn {
  email?: string | null
  phone?: string | null
}
export interface ControlDayOut {
  day: string
  today: string
  holiday: string | null
  classes: MeetingOut[]
}
export interface CorrectIn {
  absent?: boolean
  arrived?: string | null
  left?: string | null
  reason: string
}
export interface Correction {
  by: string
  locked: boolean
}
export interface Counts {
  students: number
  submitted: number
  late: number
  graded: number
}
export interface CreatedStudentOut {
  student: StudentOut
  temporary_password: string
  temporary_password_expires_at: string
}
export interface CreatedTeacherOut {
  teacher: TeacherOut
  temporary_password: string
  temporary_password_expires_at: string
}
export interface DayChange {
  day: string
  state: 'moved' | 'waits' | 'cancelled'
  to_day: string | null
}
export interface DayClass {
  for_day: string
  start: string | null
  end: string | null
  room: string | null
  saved: boolean
}
export interface DayCounts {
  P: number
  LP: number
  A: number
}
export interface DayIn {
  date: string
  for_day?: string | null
  records: MarkIn[]
}
export interface DayOut {
  offering_id: number
  subject: string
  section: string
  date: string
  for_day: string
  start: string | null
  end: string | null
  room: string | null
  substitute: string | null
  classes: DayClass[]
  today: string
  session_start: string
  session_end: string
  saved: boolean
  taken_by: string | null
  updated_at: string | null
  can_edit: boolean
  reason: string | null
  counts: DayCounts
  students: DayStudent[]
}
export interface DayStudent {
  student_id: number
  student_no: string
  full_name: string
  status: 'P' | 'LP' | 'A' | null
  enrolled: boolean
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  correction: Correction | null
  on_leave: boolean
}
export interface DayTimeIn {
  hour_id?: number | null
  start?: string | null
  end?: string | null
  room?: string | null
  weekday: number
}
export interface DayTimeOut {
  hour_id: number | null
  start: string
  end: string
  room: string | null
  weekday: number
}
export interface DecidedClass {
  change_id: number
  offering_id: number
  for_day: string
  subject: string
  section: string
  to_day: string | null
  start: string | null
  end: string | null
  room: string | null
  teacher: string | null
  open: boolean
  ended_by: string | null
  end_reason: string | null
}
export interface DecidedOut {
  classes: number
  told: number
}
export interface DecisionOut {
  id: number
  kind: 'move' | 'cancel' | 'substitute'
  day: string
  reason: string | null
  made_by: string
  made_at: string
  warned: boolean
  can_take_back: boolean
  classes: DecidedClass[]
}
export interface DeleteResult {
  result: string
}
export interface DepartmentIn {
  id?: number | null
  name: string
}
export interface DepartmentOut {
  id: number
  name: string
  people: number
}
export interface DepartmentsIn {
  departments: DepartmentIn[]
}
export interface DetailField {
  key: string
  label: string
  column: string
  kind: 'text' | 'phone' | 'email' | 'date' | 'year' | 'choice'
  max: number
  options: string[]
  country: string | null
  within: string | null
  districts: Record<string, string[]>
  value: string | null
}
export interface DetailGroup {
  key: string
  title: string
  fields: DetailField[]
}
export interface DeviceIn {
  token: string
  platform?: 'android' | 'ios'
}
export interface DocumentKindIn {
  id?: number | null
  name: string
}
export interface DocumentKindOut {
  id: number
  name: string
}
export interface DocumentKindsIn {
  kinds: DocumentKindIn[]
}
export interface DoorCodeOut {
  name: string
  college: string
  code: string
  now: string
  next_in: number
}
export interface DoorKeyOut {
  key: string
  name: string
}
export interface DoorOpenIn {
  link: string
}
export interface DueSoonOut {
  assignment_id: number
  offering_id: number
  subject_code: string
  title: string
  kind: string
  stage: string
  deadline: string
}
export interface EmployeeChoices {
  departments: DepartmentOut[]
  programs: ProgramBrief[]
  usual_weekdays: number[]
  usual_start: string
  usual_end: string
  details: DetailGroup[]
  college_paid_days: number
}
export interface EmployeeFull {
  id: number
  login_id: string
  full_name: string
  photo_id: number | null
  kind: 'teacher' | 'other'
  position: string | null
  department: string | null
  program: string | null
  part_time: boolean | null
  phone: string | null
  email: string | null
  state: 'working' | 'leaving' | 'left'
  last_day: string | null
  is_active: boolean
  waits_for_login: boolean
  missing: string[]
  details: DetailGroup[]
  department_id: number | null
  program_id: number | null
  weekdays: number[] | null
  usual_weekdays: number[]
  work_start: string | null
  work_end: string | null
  usual_start: string
  usual_end: string
  first_day: string | null
  paid_days: number | null
  college_paid_days: number
  left_reason: string | null
  classes: OfferingOut[]
  tabs: ('overview' | 'timetable' | 'times' | 'leave' | 'salary')[]
  may_change: boolean
  why_not_leave: string | null
  may_give_password: boolean
}
export interface EmployeeIn {
  kind: 'teacher' | 'other'
  full_name: string
  position?: string | null
  department_id?: number | null
  program_id?: number | null
  part_time?: boolean | null
  weekdays?: number[] | null
  work_start?: string | null
  work_end?: string | null
  first_day?: string | null
  paid_days?: number | null
  details?: Record<string, string | null>
}
export interface EmployeeLeaveOut {
  part_time: boolean
  balance: LeaveBalance | null
  leaves: LeaveOut[]
}
export interface EmployeeOut {
  id: number
  login_id: string
  full_name: string
  photo_id: number | null
  kind: 'teacher' | 'other'
  position: string | null
  department: string | null
  program: string | null
  part_time: boolean | null
  phone: string | null
  email: string | null
  state: 'working' | 'leaving' | 'left'
  last_day: string | null
  is_active: boolean
  waits_for_login: boolean
  missing: string[]
}
export interface EmployeeSalaryOut {
  employee: UserBrief
  pay_kind: 'month' | 'class' | 'day'
  terms: SalaryTermOut[]
  fixed: SalaryFixedOut[]
  account: SalaryAccountOut | null
  shows_account: boolean
  months: SalaryPerson[]
  sent_until: string | null
  subjects: SalarySubject[]
  why_not_change: string | null
}
export interface EmployeeTimesOut {
  month: string
  days: StaffDayOut[]
  total: TimesSum
  starts: string
  ends: string
  part_time: boolean
  allowed: number
  since: string | null
  phone: UsualPhone | null
  why_not_correct: string | null
}
export interface EmployeeUpdate {
  full_name?: string | null
  position?: string | null
  department_id?: number | null
  program_id?: number | null
  part_time?: boolean | null
  weekdays?: number[] | null
  work_start?: string | null
  work_end?: string | null
  first_day?: string | null
  paid_days?: number | null
  details?: Record<string, string | null>
}
export interface EmployeesOut {
  employees: EmployeeOut[]
  total: number
  teachers: number
  others: number
  missing: number
}
export interface EmptyClass {
  offering_id: number
  for_day: string
  day: string
  start: string | null
  end: string | null
  subject: string
  section: string
  teachers: UserBrief[]
  until: string
  taught: Taught | null
  may_confirm: boolean
  may_undo: boolean
  why_not: string | null
}
export interface EnrollIdsIn {
  student_ids: number[]
}
export interface EnrollImportResult {
  enrolled: number
  already_enrolled: number
  preview: boolean
  columns: Record<string, string>
}
export interface EnrollResult {
  enrolled: number
  already_enrolled: number
}
export interface EnrollmentOut {
  student_id: number
  student_no: string
  full_name: string
  status: string
}
export interface FileOut {
  id: number
  name: string
  mime_type: string
  size_bytes: number
}
export interface FixedIn {
  user_ids: number[]
  kind: 'add' | 'deduct' | 'tax'
  name: string
  amount: number | string
  first_month: string
  last_month?: string | null
}
export interface FixedUpdate {
  name?: string | null
  amount?: number | string | null
  last_month?: string | null
}
export interface FreeDayOut {
  date: string
  clashes: number
  holiday: string | null
}
export interface FreeDaysIn {
  classes: ClassKey[]
  start?: string | null
}
export interface FreeTeacherOut {
  teacher: UserBrief
  busy: string | null
}
export interface GiveBackIn {
  note?: string | null
}
export interface Grade {
  total: number
  max_total: number
  percent: number
  letter: string | null
  points: number | null
  description: string | null
}
export interface GradeIn {
  marks: number | string
  feedback?: string | null
  waive_penalty?: boolean
  waive_reason?: string | null
}
export interface Gradebook {
  offering: OfferingOut
  parts: ComponentOut[]
  students: GradebookRow[]
  can_edit: boolean
  can_change_parts: boolean
  session_ended: boolean
  published: boolean
  published_at: string | null
  can_publish: boolean
}
export interface GradebookRow {
  student: StudentBrief
  parts: (number | null)[]
  corrections: (Correction | null)[]
  so_far: SoFar
  grade: Grade | null
}
export interface HeadIn {
  program_id: number
  may?: ('see' | 'correct' | 'teachers' | 'move')[]
}
export interface HeadInfo {
  program: ProgramBrief
  may: string[]
}
export interface HeadOut {
  program: ProgramBrief
  may: string[]
}
export interface HistoryCourse {
  code: string
  name: string
  credits: number | null
  earned: number
  letter: string | null
  points: number | null
  status: 'enrolled' | 'waiting' | 'completed' | 'dropped_out' | 'not_finished' | 'study_break'
}
export interface HistoryDay {
  date: string
  for_day: string
  counted: boolean
  taken_by: string
  counts: DayCounts
}
export interface HistoryOut {
  student: StudentBrief
  program: HistoryProgram
  gpa: number | null
  letter: string | null
  credits: number
  credits_missing: boolean
  sessions: HistorySession[]
}
export interface HistoryProgram {
  code: string
  name: string
  total_credits: number | null
  started: string | null
  active: boolean
  status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  status_on: string | null
}
export interface HistorySession {
  name: string
  start_date: string
  end_date: string
  running: boolean
  courses: HistoryCourse[]
  credits: number
  gpa: number | null
  letter: string | null
  gpa_in_all: number | null
}
export interface HolidayDay {
  date: string
  name: string
}
export interface HolidayIn {
  date: string
  name: string
}
export interface HolidayOut {
  date: string
  name: string
}
export interface HomeOut {
  coming_up: ComingUp[]
  questions: OpenQuestion[]
  work: UpcomingWorkOut[]
  classes_today: TodayClassOut[]
  classes_total: number
  classes_taken: number
}
export interface ImportResult {
  created: ImportedUser[]
  preview: boolean
  columns: Record<string, string>
}
export interface ImportedUser {
  id: number | null
  login_id: string
  full_name: string
  temporary_password: string | null
  temporary_password_expires_at: string | null
}
export interface InquiriesOut {
  today: string
  call_today: number
  later: number
  all: number
  steps: StepsOut
  total: number
  inquiries: InquiryRow[]
}
export interface InquiryCreate {
  full_name: string
  phone: string
  program_id: number
  gender?: string | null
  province?: string | null
  district?: string | null
  academic_session_id?: number | null
  wish?: string | null
  same_phone_ok?: boolean
  how?: 'phone' | 'college' | null
  note?: string | null
  next_call?: string | null
}
export interface InquiryIn {
  full_name: string
  phone: string
  program_id: number
  gender?: string | null
  province?: string | null
  district?: string | null
  academic_session_id?: number | null
  wish?: string | null
  same_phone_ok?: boolean
  how?: 'phone' | 'college' | null
}
export interface InquiryOut {
  id: number
  full_name: string
  phone: string
  program: string
  place: string | null
  status: 'asked' | 'not_coming' | 'applied' | 'accepted' | 'refused'
  asked_on: string
  next_call: string | null
  program_id: number
  gender: string | null
  province: string | null
  district: string | null
  academic_session_id: number | null
  session: string | null
  wish: string | null
  how: 'phone' | 'college' | null
  left_why: 'other_college' | 'too_expensive' | 'too_far' | 'other' | null
  left_text: string | null
  applied_at: string | null
  notes: NoteOut[]
  can_take_back: boolean
  can_delete: boolean
}
export interface InquiryRow {
  id: number
  full_name: string
  phone: string
  program: string
  place: string | null
  status: 'asked' | 'not_coming' | 'applied' | 'accepted' | 'refused'
  asked_on: string
  next_call: string | null
}
export interface ItemMark {
  assignment_id: number
  kind: 'assignment' | 'discussion'
  label: string
  week_no: number
  title: string
  max_marks: number
  marks: number | null
  status: 'missing' | 'submitted' | 'late' | 'graded'
  outside_app: boolean
  counted: boolean
}
export interface LastMessage {
  sender: string
  preview: string
  at: string
}
export interface LeaveAnswerIn {
  approve: boolean
  answer?: string | null
}
export interface LeaveAskIn {
  first_day: string
  last_day: string
  part?: 'day' | 'first' | 'second'
  kind?: 'paid' | 'sick' | 'unpaid' | null
  reason: string
}
export interface LeaveBalance {
  first: string
  last: string
  paid: number
  paid_used: number
  paid_waiting: number
  paid_left: number
  sick: number
  sick_used: number
  sick_waiting: number
  sick_left: number
  unpaid: number
}
export interface LeaveBoard {
  check: LeaveOut[]
  now: LeaveOut[]
  coming: LeaveOut[]
  sent: LeaveOut[]
}
export interface LeaveCheckIn {
  kind?: 'paid' | 'sick' | 'unpaid' | null
  extra_reason?: string | null
  note?: string | null
}
export interface LeaveClass {
  offering_id: number
  for_day: string
  day: string
  start: string | null
  end: string | null
  subject: string
  section: string
  substitute: string | null
}
export interface LeaveClassesOut {
  leave_id: number
  teacher: UserBrief
  first_day: string
  last_day: string
  part: 'day' | 'first' | 'second'
  confirmed: boolean
  classes: MeetingOut[]
}
export interface LeaveDaysIn {
  first_day: string
  last_day: string
  part?: 'day' | 'first' | 'second'
}
export interface LeaveFull {
  id: number
  employee: UserBrief
  employee_kind: 'teacher' | 'other'
  position: string | null
  part_time: boolean
  status: 'waiting' | 'sent' | 'approved' | 'refused' | 'taken_back'
  asked_kind: 'paid' | 'sick' | 'unpaid' | null
  kind: 'paid' | 'sick' | 'unpaid' | null
  first_day: string
  last_day: string
  part: 'day' | 'first' | 'second'
  days: number
  split: LeaveSum
  reason: string
  sent_late: boolean
  asked_at: string
  asked_by: string | null
  extra_reason: string | null
  note: string | null
  checked_by: string | null
  checked_at: string | null
  answer: string | null
  answered_by: string | null
  answered_at: string | null
  may_take_back: boolean
  may_check: boolean
  may_undo_check: boolean
  may_answer: boolean
  why_not_answer: string | null
  may_undo_answer: boolean
  balances: LeaveBalance[]
  plans: LeavePlan[]
  classes: LeaveClass[]
}
export interface LeaveOut {
  id: number
  employee: UserBrief
  employee_kind: 'teacher' | 'other'
  position: string | null
  part_time: boolean
  status: 'waiting' | 'sent' | 'approved' | 'refused' | 'taken_back'
  asked_kind: 'paid' | 'sick' | 'unpaid' | null
  kind: 'paid' | 'sick' | 'unpaid' | null
  first_day: string
  last_day: string
  part: 'day' | 'first' | 'second'
  days: number
  split: LeaveSum
  reason: string
  sent_late: boolean
  asked_at: string
  asked_by: string | null
  extra_reason: string | null
  note: string | null
  checked_by: string | null
  checked_at: string | null
  answer: string | null
  answered_by: string | null
  answered_at: string | null
  may_take_back: boolean
  may_check: boolean
  may_undo_check: boolean
  may_answer: boolean
  why_not_answer: string | null
  may_undo_answer: boolean
}
export interface LeavePlan {
  kind: 'paid' | 'sick' | 'unpaid'
  days: LeaveSum
  enough: boolean
}
export interface LeavePreview {
  days: number
  dates: string[]
  plans: LeavePlan[]
  classes: number
  late: boolean
  problem: string | null
}
export interface LeaveSum {
  paid: number
  sick: number
  unpaid: number
}
export interface LeaveWriteIn {
  kind?: 'paid' | 'sick' | 'unpaid' | null
  extra_reason?: string | null
  note?: string | null
  first_day: string
  last_day: string
  part?: 'day' | 'first' | 'second'
  reason: string
  employee_id: number
}
export interface LeavingOut {
  closes_now: boolean
  classes: OfferingOut[]
}
export interface LeftIn {
  last_day: string
  reason: string
}
export interface LevelOut {
  key: string
  name: string
  why_not: string | null
}
export interface LoginDeviceOut {
  id: number
  name: string
  kind: string
  ip: string | null
  first_at: string
  last_at: string
  current: boolean
  logged_in: boolean
  known_until: string | null
}
export interface LoginIn {
  login_id: string
  password: string
  device_name?: string | null
  device_key?: string | null
}
export interface LoginOut {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  session_expires_at: string
  must_change_password: boolean
  user: MeOut
  device_key: string
  backup_codes: string[] | null
}
export interface LoginRow {
  id: number
  full_name: string
  student_no: string | null
  phone: string | null
  program: string
  section: string | null
  came_back: boolean
  placed_at: string | null
  accounts_by: string | null
  accounts_at: string | null
  classes_start: string | null
  made_by: string | null
  made_at: string | null
  password_until: string | null
  logged_in: boolean
}
export interface LoginsOut {
  email_step: boolean
  email: string | null
  known_days: number
  backup_left: number
  devices: LoginDeviceOut[]
}
export interface LogoutIn {
  refresh_token: string
  device_token?: string | null
}
export interface MakeLogin {
  id: number
  student_no: string | null
}
export interface MakeLoginsIn {
  students: MakeLogin[]
}
export interface MarkEntry {
  student_id: number
  marks: number | string | null
}
export interface MarkIn {
  student_id: number
  status: 'P' | 'LP' | 'A'
}
export interface MarksIn {
  component_id: number
  marks: MarkEntry[]
}
export interface MaterialClass {
  offering: OfferingOut
  documents: number
  links: number
  students: number
  opened: number
  possible: number
  opened_percent: number | null
  questions: number
  open_questions: number
}
export interface MaterialGroup {
  id: number
  name: string
  documents: number
  links: number
  opened_percent: number | null
  questions: number
  open_questions: number
  classes: MaterialClass[]
}
export interface MaterialReport {
  session_id: number | null
  session: string | null
  teachers: MaterialGroup[]
  subjects: MaterialGroup[]
}
export interface MeOut {
  id: number
  role: string
  login_id: string
  full_name: string
  email: string | null
  phone: string | null
  photo_id: number | null
  must_change_password: boolean
  student: StudentInfo | null
  teacher: TeacherInfo | null
  job_title: string | null
  levels: string[]
  email_step: boolean
  rights: string[]
  head: HeadInfo | null
}
export interface MeetingOut {
  offering_id: number
  for_day: string
  day: string | null
  start: string | null
  end: string | null
  room: string | null
  state: 'usual' | 'holiday' | 'cancelled' | 'waits' | 'moved'
  holiday: string | null
  reason: string | null
  subject: SubjectBrief
  program: string
  section: SectionBrief
  session_id: number
  session_status: string
  teachers: UserBrief[]
  substitute: UserBrief | null
  substitute_change_id: number | null
  change_id: number | null
  usual_start: string | null
  usual_end: string | null
  usual_room: string | null
  saved: boolean
  leave: 'approved' | 'waiting' | null
}
export interface MessageOut {
  id: number
  offering_id: number
  sender: PersonOut
  type: string
  body: string | null
  file: FileOut | null
  poll: PollOut | null
  created_at: string
  removed: boolean
  removed_by: string | null
  can_delete: boolean
}
export interface MessagesPage {
  messages: MessageOut[]
  has_more: boolean
  can_post: boolean
  can_poll: boolean
  read_only_reason: string | null
}
export interface MissedClass {
  subject: string
  section: string
  leave: 'none' | 'waiting' | 'refused'
}
export interface MissingClass {
  offering_id: number
  for_day: string
  day: string
  start: string | null
  end: string | null
  subject: string
  section: string
}
export interface MissingDay {
  employee: UserBrief
  kind: 'teacher' | 'other'
  day: string
  starts: string | null
  classes: MissingClass[]
  may_correct: boolean
  why_not: string | null
}
export interface MissingOut {
  month: string
  since: string | null
  asked: WaitingTime[]
  no_scan: MissingDay[]
  taken: MissingDay[]
  classes: EmptyClass[]
  before: number
}
export interface MovedMark {
  what: string
  old: number
  old_max: number
  new: number
  new_max: number
}
export interface MyClassAttendance {
  offering: OfferingOut
  score: ScoreOut
}
export interface MyClassDetail {
  session_start: string
  session_end: string
  today: string
  days: MyDay[]
  class_weekdays: number[]
  holidays: HolidayDay[]
  changes: DayChange[]
  joined_on: string
  offering: OfferingOut
  score: ScoreOut
  rule: RuleOut
}
export interface MyDay {
  date: string
  for_day: string
  status: 'P' | 'LP' | 'A'
  on_leave: boolean
}
export interface MyDetailsIn {
  details?: Record<string, string | null>
}
export interface MyEmployeeOut {
  details: DetailGroup[]
  may_change: string[]
  position: string | null
  department: string | null
  program: string | null
  part_time: boolean | null
  weekdays: number[]
  work_start: string
  work_end: string
  first_day: string | null
  last_day: string | null
}
export interface MyGradeSummary {
  offering: OfferingOut
  so_far: SoFar
  grade: Grade | null
}
export interface MyLeaveOut {
  part_time: boolean
  kinds: ('paid' | 'sick' | 'unpaid')[]
  balance: LeaveBalance | null
  leaves: LeaveOut[]
  why_not_ask: string | null
}
export interface MyRequestsOut {
  requests: RequestOut[]
  may_ask: ('leave' | 'section_change' | 'study_break' | 'come_back')[]
  sections: SectionBrief[]
  max_break_days: number | null
  today: string
  earliest: string
}
export interface MySalaryOut {
  account: SalaryAccountOut | null
  months: SalaryPerson[]
}
export interface MyTeacherOut {
  teacher_id: number
  full_name: string
  designation: string | null
  email: string | null
  photo_id: number | null
  offering_id: number
  subject_code: string
  subject_name: string
  section_name: string | null
}
export interface MyTimesOut {
  month: string
  days: StaffDayOut[]
  total: TimesSum
  starts: string
  ends: string
  part_time: boolean
  allowed: number
  since: string | null
  today: StaffDayOut | null
  why_not_scan: string | null
}
export interface NetworksIn {
  networks: string[]
}
export interface NewEmailCodesIn {
  ticket: string
  new_code: string
  old_code?: string | null
}
export interface NewEmailIn {
  password: string
  email: string
}
export interface NewEmployeeOut {
  employee: EmployeeFull
  temporary_password: string
  temporary_password_expires_at: string
}
export interface NewPasswordsIn {
  user_ids: number[]
}
export interface NewPersonOut {
  person: PersonAccess
  temporary_password: string
  temporary_password_expires_at: string
}
export interface NewStudent {
  applicant_id: number | null
  student_id: number | null
  student_no: string | null
  full_name: string
  phone: string | null
  program_id: number
  program: string
  session: string | null
  wish: string | null
  reason: string | null
  old_section: string | null
  since: string
}
export interface NewStudentsOut {
  programs: WaitingProgram[]
  sections: SectionChoice[]
  students: NewStudent[]
  placed: PlacedStudent[]
}
export interface NotComingIn {
  why: 'other_college' | 'too_expensive' | 'too_far' | 'other'
  text?: string | null
}
export interface NoteOut {
  id: number
  text: string
  by: string
  at: string
}
export interface NoteTextIn {
  text: string
}
export interface NoticeChoices {
  programs: Choice[]
  sections: Choice[]
  subjects: Choice[]
  classes: Choice[]
}
export interface NoticeCount {
  students: number
  teachers: number
  others: number
}
export interface NoticeEdit {
  body: string
  event_date: string | null
}
export interface NoticeOut {
  id: number
  body: string
  file: FileOut | null
  event_date: string | null
  sent_to: string
  writer: PersonOut
  as_admin: boolean
  created_at: string
  changed_at: string | null
  is_new: boolean
  can_change: boolean
  people: number | null
  opened: number | null
}
export interface NoticeReader {
  person: PersonOut
  opened_at: string | null
}
export interface NoticeReaders {
  opened: NoticeReader[]
  not_opened: NoticeReader[]
}
export interface NoticesChat {
  unread: number
  last_text: string | null
  last_at: string | null
  can_write: 'college' | 'classes' | null
}
export interface NoticesOpened {
  ids: number[]
}
export interface NoticesPage {
  notices: NoticeOut[]
  has_more: boolean
  can_write: 'college' | 'classes' | null
}
export interface NotificationOut {
  id: number
  kind: string
  title: string
  body: string
  data: Record<string, string>
  created_at: string
  read: boolean
}
export interface NotificationSettingsIn {
  messages?: boolean | null
  work?: boolean | null
  grades?: boolean | null
}
export interface NotificationSettingsOut {
  messages: boolean
  work: boolean
  grades: boolean
}
export interface NotificationsOut {
  items: NotificationOut[]
  unread: number
  more: boolean
}
export interface OfferingIn {
  subject_id: number
  section_id: number
  academic_session_id: number
  attendance_max_marks?: number | null
}
export interface OfferingOut {
  id: number
  program: ProgramBrief
  subject: SubjectBrief
  section: SectionBrief
  academic_session: AcademicSessionBrief
  teachers: UserBrief[]
  attendance_max_marks: number | null
}
export interface OpenQuestion {
  id: number
  resource_id: number
  offering_id: number
  title: string
  body: string
  author: string
  subject_code: string
  section_name: string
  created_at: string
}
export interface OpenedBy {
  student: PersonOut
  first_at: string | null
  last_at: string | null
  emoji: 'like' | 'heart' | 'idea' | 'thanks' | 'wow' | 'think' | null
}
export interface OpenedIn {
  page: 'work' | 'grades' | 'resources' | 'questions' | 'requests' | 'approvals' | 'student' | 'logins' | 'timetable' | 'leave' | 'leave_approvals' | 'my_leave' | 'class_control' | 'employee' | 'my_times' | 'missing' | 'attendance' | 'salary' | 'salary_approvals' | 'my_salary'
  ids?: number[] | null
}
export interface OpenedOut {
  id: number
  title: string
  opened: OpenedBy[]
  not_opened: OpenedBy[]
  can_remind: boolean
  reminded_at: string | null
}
export interface OtherClass {
  id: number
  section: string
}
export interface PaidIn {
  slip_ids: number[]
  paid_on: string
}
export interface PaperOut {
  kind_id: number
  name: string
  needed: boolean
  right: boolean
  files: ApplicantFile[]
}
export interface PartMark {
  component_id: number | null
  name: string
  type: string
  max_marks: number
  earned: number | null
  note: string | null
}
export interface PartsOut {
  subject_id: number
  parts: ComponentOut[]
  total_max: number
}
export interface PasswordIn {
  password: string
}
export interface PersonAccess {
  id: number
  login_id: string
  full_name: string
  role: string
  job_title: string | null
  is_active: boolean
  must_change_password: boolean
  levels: string[]
  rights: string[]
  head: HeadOut | null
  email_step: boolean
  why_not_change: string | null
  why_not_login: string | null
}
export interface PersonIn {
  full_name: string
  job_title: string
}
export interface PersonOut {
  id: number
  login_id: string
  full_name: string
  role: string
  photo_id: number | null
}
export interface PhoneOut {
  who: string
  phone: string
}
export interface PlaceCount {
  name: string
  count: number
}
export interface PlaceIn {
  applicant_ids?: number[]
  student_ids?: number[]
  section_id: number
  full_ok?: boolean
}
export interface PlacedOut {
  section: string
  students: string[]
  classes: string[]
}
export interface PlacedStudent {
  student_id: number
  full_name: string
  program: string
  section: string
  placed_at: string
  came_back: boolean
  stays: string | null
}
export interface PollIn {
  question: string
  options: string[]
  allow_multiple?: boolean
  closes_at?: string | null
}
export interface PollOptionOut {
  id: number
  text: string
  votes: number
}
export interface PollOut {
  id: number
  question: string
  allow_multiple: boolean
  closes_at: string | null
  is_open: boolean
  options: PollOptionOut[]
  voters: number
  my_votes: number[]
  can_vote: boolean
}
export interface PostIn {
  body: string
}
export interface PostOut {
  id: number
  author: PersonOut
  body: string | null
  created_at: string
  changed_at: string | null
  from_teacher: boolean
  is_right: boolean
  removed: boolean
  can_change: boolean
  can_remove: boolean
}
export interface PreviewOut {
  classes: number
  warnings: string[]
  notes: string[]
  message: string | null
  messages: number
  needs_reason: boolean
}
export interface ProgramBrief {
  id: number
  code: string
  name: string
}
export interface ProgramCounts {
  id: number
  code: string
  name: string
  sections: SectionCounts[]
}
export interface ProgramIn {
  code: string
  name: string
  total_credits?: number | string | null
}
export interface ProgramName {
  id: number
  code: string
  name: string
}
export interface ProgramOut {
  id: number
  code: string
  name: string
  total_credits: string | null
  is_active: boolean
}
export interface ProgramSteps {
  asked: number
  applied: number
  accepted: number
  enrolled: number
  id: number
  code: string
  name: string
}
export interface ProgramUpdate {
  code?: string | null
  name?: string | null
  total_credits?: number | string | null
  is_active?: boolean | null
}
export interface Province {
  name: string
  count: number
  kind: string
  places: PlaceCount[]
}
export interface QuestionOut {
  question: PostOut
  answers: PostOut[]
  answered: boolean
}
export interface QuestionsOut {
  resource_id: number
  title: string
  questions: QuestionOut[]
  can_ask: boolean
  can_answer: boolean
  can_mark: boolean
}
export interface RateIn {
  subject_id: number
  amount: number | string
}
export interface ReactIn {
  emoji: 'like' | 'heart' | 'idea' | 'thanks' | 'wow' | 'think' | null
}
export interface Reaction {
  counts: Record<string, number>
  mine: 'like' | 'heart' | 'idea' | 'thanks' | 'wow' | 'think' | null
}
export interface ReadIn {
  last_message_id: number
}
export interface ReasonIn {
  reason: string
}
export interface RecordChoices {
  programs: RecordProgram[]
  sessions: SessionName[]
  provinces: string[]
}
export interface RecordOut {
  waiting: WaitingOut[]
  decisions: DecisionOut[]
  more: boolean
}
export interface RecordProgram {
  id: number
  code: string
  name: string
  sections: SectionBrief[]
}
export interface RecordRow {
  id: number
  student_no: string
  full_name: string
  photo_id: number | null
  program: ProgramBrief
  section: SectionBrief | null
  batch_year: number | null
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  place: string | null
  attendance: number | null
}
export interface RefreshIn {
  refresh_token: string
}
export interface ReplyIn {
  body: string
}
export interface ReplyOut {
  id: number
  submission_id: number
  author: PersonOut
  body: string
  created_at: string
  removed: boolean
}
export interface ReportOut {
  sessions: SessionName[]
  programs: ProgramName[]
  session_id: number | null
  program_id: number | null
  studying: Studying
  by_session: SessionCounts[]
  provinces: Province[]
  by_program: ProgramCounts[]
}
export interface RequestClass {
  offering_id: number
  subject: string
  section: string
}
export interface RequestOut {
  id: number
  kind: 'leave' | 'section_change' | 'study_break' | 'come_back'
  status: 'waiting' | 'with_office' | 'approved' | 'refused' | 'taken_back'
  reason: string
  first_day: string
  last_day: string
  whole_days: boolean
  classes: RequestClass[]
  sent_at: string
  sent_late: boolean
  file: FileOut | null
  answer: string | null
  answered_at: string | null
  from_section: string | null
  to_section: string | null
  takes_effect: 'next_session' | 'now' | null
  by_office: boolean
  advice: string | null
  started: boolean
}
export interface RequestStudent {
  id: number
  login_id: string
  full_name: string
  photo_id: number | null
  program: string
  section: string | null
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
}
export interface ResourceEdit {
  title: string
  description: string | null
  url: string | null
}
export interface ResourceNumbers {
  id: number
  title: string
  is_link: boolean
  created_at: string
  opened: number
  students: number
  questions: number
  open_questions: number
}
export interface ResourceOut {
  id: number
  offering_id: number
  title: string
  description: string | null
  file: FileOut | null
  url: string | null
  created_at: string
  i_opened: boolean | null
  opened: number | null
  students: number | null
  reactions: Reaction
  questions: number
  open_questions: number
}
export interface ResourcesOut {
  documents: ResourceOut[]
  links: ResourceOut[]
  can_edit: boolean
  can_react: boolean
  other_classes: OtherClass[]
  max_file_mb: number
}
export interface Result {
  status: 'missing' | 'submitted' | 'late' | 'graded'
  submitted_at: string | null
  late_days: number
  marks: number | null
  penalty_percent: number
  penalty_waived: boolean
  waive_reason: string | null
  final_marks: number | null
  feedback: string | null
  outside_app: boolean
  correction: Correction | null
  returned: boolean
  return_note: string | null
}
export interface ResultRow {
  session: string | null
  program: string
  asked: number
  applied: number
  accepted: number
  enrolled: number
}
export interface RevertIn {
  reason: string
}
export interface RightIn {
  right: boolean
}
export interface RosterRow {
  student: PersonOut
  enrolled: boolean
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  submission_id: number | null
  result: Result
}
export interface RuleOut {
  lp_weight: number
  max_marks: number
  late_streak: number
}
export interface RulesOut {
  assignments_per_week: number
  dq_per_week_min: number
  dq_per_week_max: number
  late_penalty_percent: number
  late_days: number
}
export interface SalaryAccountOut {
  bank: string
  account_name: string
  account_number: string
}
export interface SalaryApprovalMonth {
  month: string
  people: SalaryPerson[]
}
export interface SalaryAsked {
  employee: UserBrief
  month: string
  question: SalaryQuestionOut
  may_answer: boolean
}
export interface SalaryChoice {
  offering_id: number
  for_day: string
  day: string
  text: string
  teachers: SalaryTeacher[]
  teacher_id: number | null
}
export interface SalaryDetail {
  day: string | null
  text: string
}
export interface SalaryFixedOut {
  id: number
  kind: 'add' | 'deduct' | 'tax'
  name: string
  amount: number
  first_month: string
  last_month: string | null
  may_delete: boolean
}
export interface SalaryLineOut {
  key: string
  kind: 'base' | 'leave' | 'absent' | 'late' | 'add' | 'deduct' | 'tax' | 'correction' | 'carry'
  name: string
  amount: number
  note: string | null
  details: SalaryDetail[]
}
export interface SalaryMonthOut {
  month: string
  over: boolean
  people: SalaryPerson[]
  may_prepare: boolean
  may_download: boolean
}
export interface SalaryOpenQuestion {
  kind: 'no_amount' | 'other_kind' | 'asked' | 'time_request' | 'scan' | 'leave' | 'class' | 'choose'
  text: string
  days: string[]
  must: boolean
}
export interface SalaryPerson {
  employee: UserBrief
  kind: 'teacher' | 'other'
  position: string | null
  department: string | null
  slip_id: number | null
  month: string
  state: 'open' | 'ready' | 'asked' | 'sent' | 'agreed' | 'paid'
  pay_kind: 'month' | 'class' | 'day' | null
  lines: SalaryLineOut[]
  tax: number
  total: number
  carry: number
  open: SalaryOpenQuestion[]
  special: string[]
  choices: SalaryChoice[]
  questions: SalaryQuestionOut[]
  sent_by: string | null
  sent_at: string | null
  agreed_by: string | null
  agreed_at: string | null
  paid_on: string | null
  may_send: boolean
  may_take_back: boolean
  may_pay: boolean
  may_undo_paid: boolean
  may_agree: boolean
  why_not_agree: string | null
  may_undo_agree: boolean
}
export interface SalaryQuestionOut {
  id: number
  of_employee: boolean
  question: string
  asked_by: string
  asked_at: string
  answer: string | null
  answered_by: string | null
  answered_at: string | null
}
export interface SalaryRateOut {
  subject_id: number
  subject: string
  amount: number
}
export interface SalarySubject {
  id: number
  name: string
  code: string
}
export interface SalaryTeacher {
  id: number
  full_name: string
}
export interface SalaryTermOut {
  id: number
  from_month: string
  pay_kind: 'month' | 'class' | 'day'
  amount: number
  rates: SalaryRateOut[]
  may_delete: boolean
}
export interface ScaleIn {
  rows: ScaleRow[]
}
export interface ScaleOut {
  letter: string
  min_percent: number
  points: number
  description: string | null
}
export interface ScaleRow {
  letter: string
  min_percent: number | string
  points: number | string
  description: string | null
}
export interface ScanIn {
  code: string
}
export interface ScanOut {
  kind: 'arrived' | 'left' | 'again'
  at: string
  day: string
  arrived: string
  late: number | null
  other_phone: boolean
}
export interface ScoreOut {
  days: number
  present: number
  late: number
  absent: number
  late_as_absent: number
  class_days: number
  points: number
  percent: number
  marks: number | null
}
export interface ScreenIn {
  name: string
}
export interface ScreenLinkOut {
  screen: ScreenOut
  link: string
}
export interface ScreenOut {
  id: number
  name: string
  is_active: boolean
  state: 'off' | 'link' | 'on' | 'silent'
  opened_at: string | null
  last_seen_at: string | null
  network: string | null
}
export interface ScreenUpdate {
  name?: string | null
  is_active?: boolean | null
}
export interface ScreensOut {
  screens: ScreenOut[]
  networks: string[]
  may_change: boolean
}
export interface SearchHit {
  kind: string
  id: number
  title: string
  subtitle: string
  offering_id: number | null
  program_id: number | null
}
export interface SearchOut {
  query: string
  hits: SearchHit[]
}
export interface SectionBrief {
  id: number
  name: string
  batch_year: number | null
}
export interface SectionChangeIn {
  section_id?: number | null
  reason: string
}
export interface SectionChoice {
  id: number
  program_id: number
  name: string
  students: number
  seats: number | null
  classes: string[]
}
export interface SectionCounts {
  id: number | null
  name: string | null
  studying: number
  added: number
  dropped_out: number
  passed_out: number
}
export interface SectionIn {
  program_id: number
  name: string
  batch_year?: number | null
  seats?: number | null
}
export interface SectionMove {
  subject: string
  session: string
  planned: boolean
  from_section: string
  moves: boolean
  attendance_days: number
  marks: MovedMark[]
  left: string[]
  to_type: string[]
}
export interface SectionMoves {
  to_section: string
  classes: SectionMove[]
  also: string[]
}
export interface SectionOut {
  id: number
  program_id: number
  name: string
  batch_year: number | null
  seats: number | null
  is_active: boolean
}
export interface SectionUpdate {
  name?: string | null
  batch_year?: number | null
  seats?: number | null
  is_active?: boolean | null
}
export interface SendIn {
  month: string
  user_ids: number[]
  total: number | string
  anyway?: boolean
}
export interface SendOnIn {
  advice?: string | null
  section_id?: number | null
  takes_effect?: 'next_session' | 'now' | null
  marks_rule?: 'by_week' | 'attendance_only' | null
}
export interface SessionChoice {
  id: number
  name: string
  open: boolean
}
export interface SessionCounts {
  id: number
  name: string
  studying: number
  added: number
  dropped_out: number
  passed_out: number
}
export interface SessionImportResult {
  created: SessionImportRow[]
  preview: boolean
  columns: Record<string, string>
}
export interface SessionImportRow {
  name: string
  start_date: string
  end_date: string
  weeks: number
  class_weekdays: number[]
  holidays: HolidayOut[]
  class_days: number
}
export interface SessionName {
  id: number
  name: string
  running: boolean
}
export interface SessionSteps {
  asked: number
  applied: number
  accepted: number
  enrolled: number
  id: number
  name: string
}
export interface SettingOut {
  key: string
  value: string
  description: string | null
}
export interface SlipsIn {
  slip_ids: number[]
}
export interface SoFar {
  total: number | null
  max_total: number
}
export interface StaffDayOut {
  day: string
  state: 'here' | 'open' | 'missing' | 'absent' | 'leave' | 'holiday' | 'free'
  arrived: string | null
  left: string | null
  starts: string | null
  ends: string | null
  late: number | null
  leave: 'day' | 'first' | 'second' | null
  holiday: string | null
  classes: number
  typed_by: string | null
  typed_at: string | null
  reason: string | null
  scans: string[]
  other_phone: boolean
  request: TimeRequestOut | null
  may_ask: boolean
  may_correct: boolean
}
export interface StatusCheck {
  id: number
  login_id: string
  full_name: string
  classes: string[]
}
export interface StepCodeIn {
  ticket: string
  code: string
}
export interface StepEmailIn {
  ticket: string
  email: string
}
export interface StepIn {
  ticket: string
}
export interface StepOut {
  ticket: string
  first: boolean
  needs_email: boolean
  may_change_email: boolean
  email: string | null
  problem: string | null
  backup: boolean
  wait_seconds: number
  minutes: number
}
export interface StepsOut {
  asked: number
  direct: number
  open: number
  not_coming: number
  applied: number
  waiting: number
  refused: number
  accepted: number
  no_section: number
  no_login: number
  enrolled: number
}
export interface StudentAttendance {
  session_start: string
  session_end: string
  today: string
  days: MyDay[]
  class_weekdays: number[]
  holidays: HolidayDay[]
  changes: DayChange[]
  joined_on: string
  score: ScoreOut
}
export interface StudentBrief {
  id: number
  student_no: string
  full_name: string
}
export interface StudentClass {
  offering: OfferingOut
  enrolled: boolean
  attendance: StudentAttendance
  work: StudentWork[]
  parts: PartMark[]
  so_far: SoFar
  grade: Grade | null
}
export interface StudentCreate {
  student_no: string
  full_name: string
  email?: string | null
  phone?: string | null
  program_id: number
  section_id?: number | null
  batch_year?: number | null
  date_of_birth?: string | null
  guardian_name?: string | null
  guardian_phone?: string | null
  address?: string | null
  details?: Record<string, string | null>
}
export interface StudentDetail {
  student: StudentProfile
  sessions: AcademicSessionBrief[]
  academic_session_id: number | null
  classes: StudentClass[]
}
export interface StudentFullOut {
  id: number
  login_id: string
  student_no: string
  full_name: string
  email: string | null
  phone: string | null
  program: ProgramBrief
  section: SectionBrief | null
  batch_year: number | null
  date_of_birth: string | null
  guardian_name: string | null
  guardian_phone: string | null
  address: string | null
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  is_active: boolean
  must_change_password: boolean
  no_login: boolean
  coming_back: boolean
  photo_id: number | null
  details: DetailGroup[]
}
export interface StudentGrades {
  offering: OfferingOut
  student: StudentBrief
  dqs: ItemMark[]
  assignments: ItemMark[]
  parts: PartMark[]
  attendance: ScoreOut
  so_far: SoFar
  grade: Grade | null
  session_ended: boolean
  published: boolean
}
export interface StudentInfo {
  student_no: string
  program: ProgramBrief
  section: SectionBrief | null
  batch_year: number | null
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  date_of_birth: string | null
  guardian_name: string | null
  guardian_phone: string | null
  address: string | null
}
export interface StudentLoginsOut {
  waiting: number
  done: number
  total: number
  programs: ProgramBrief[]
  next_no: string | null
  password_days: number
  students: LoginRow[]
}
export interface StudentNoIn {
  student_no: string
}
export interface StudentOut {
  id: number
  login_id: string
  student_no: string
  full_name: string
  email: string | null
  phone: string | null
  program: ProgramBrief
  section: SectionBrief | null
  batch_year: number | null
  date_of_birth: string | null
  guardian_name: string | null
  guardian_phone: string | null
  address: string | null
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  is_active: boolean
  must_change_password: boolean
  no_login: boolean
  coming_back: boolean
  photo_id: number | null
}
export interface StudentPrivate {
  breaks: BreaksOut
  statuses: StudentStatusOut[]
  details: DetailGroup[]
  date_of_birth: string | null
  guardian_name: string | null
  guardian_phone: string | null
  address: string | null
}
export interface StudentProfile {
  id: number
  login_id: string
  student_no: string
  full_name: string
  email: string | null
  phone: string | null
  program: ProgramBrief
  section: SectionBrief | null
  batch_year: number | null
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  status_on: string | null
  is_active: boolean
  no_login: boolean
  private: StudentPrivate | null
  photo_id: number | null
}
export interface StudentStatusOut {
  status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  on_date: string
  back_on: string | null
  reason: string | null
  session: string | null
  made_by: string
  made_at: string
}
export interface StudentUpdate {
  student_no?: string | null
  full_name?: string | null
  email?: string | null
  phone?: string | null
  program_id?: number | null
  section_id?: number | null
  batch_year?: number | null
  date_of_birth?: string | null
  guardian_name?: string | null
  guardian_phone?: string | null
  address?: string | null
  details?: Record<string, string | null>
}
export interface StudentWork {
  assignment_id: number
  kind: string
  week_no: number
  title: string
  max_marks: number
  due_at: string
  submission_id: number | null
  result: Result
}
export interface StudyBreakIn {
  first_day: string
  back_on: string
  reason: string
}
export interface Studying {
  total: number
  women: number
  men: number
  other: number
  unknown: number
  on_break: number
  no_class: number
}
export interface SubjectBrief {
  id: number
  code: string
  name: string
}
export interface SubjectImportResult {
  created: SubjectImportRow[]
  preview: boolean
  columns: Record<string, string>
}
export interface SubjectImportRow {
  code: string
  name: string
  credits: string | null
}
export interface SubjectIn {
  program_id: number
  code: string
  name: string
  credits?: number | string | null
}
export interface SubjectOut {
  id: number
  program_id: number
  code: string
  name: string
  credits: string | null
  is_active: boolean
}
export interface SubjectUpdate {
  code?: string | null
  name?: string | null
  credits?: number | string | null
  is_active?: boolean | null
}
export interface SubmissionOut {
  id: number
  assignment_id: number
  student: PersonOut
  answer_text: string | null
  answer_format: Record<string, unknown>[] | null
  files: FileOut[]
  result: Result
  replies: ReplyOut[]
  replies_written: ReplyOut[]
  can_change: boolean
  versions: VersionOut[]
}
export interface SummaryOut {
  offering_id: number
  total_days: number
  session_start: string
  session_days: number
  rule: RuleOut
  students: SummaryStudent[]
}
export interface SummaryStudent {
  days: number
  present: number
  late: number
  absent: number
  late_as_absent: number
  class_days: number
  points: number
  percent: number
  marks: number | null
  student_id: number
  student_no: string
  full_name: string
  enrolled: boolean
  study_status: 'studying' | 'dropped_out' | 'passed_out' | 'on_break'
  photo_id: number | null
  joined_on: string
}
export interface TakeBackIn {
  changes?: number[] | null
  reason?: string | null
  anyway?: boolean
}
export interface Taught {
  teacher: UserBrief
  reason: string
  by: string
  at: string
}
export interface TaughtIn {
  offering_id: number
  for_day: string
  teacher_id?: number | null
  reason: string
}
export interface TeacherAssignIn {
  teacher_id: number
}
export interface TeacherCreate {
  employee_no: string
  full_name: string
  email?: string | null
  phone?: string | null
  program_id?: number | null
  designation?: string | null
}
export interface TeacherInfo {
  employee_no: string
  program: ProgramBrief | null
  designation: string | null
}
export interface TeacherOut {
  id: number
  login_id: string
  employee_no: string
  full_name: string
  email: string | null
  phone: string | null
  program: ProgramBrief | null
  designation: string | null
  is_active: boolean
  must_change_password: boolean
  photo_id: number | null
  email_step: boolean
}
export interface TeacherUpdate {
  employee_no?: string | null
  full_name?: string | null
  email?: string | null
  phone?: string | null
  program_id?: number | null
  designation?: string | null
}
export interface TemporaryPasswordOut {
  temporary_password: string
  temporary_password_expires_at: string
}
export interface TermIn {
  from_month: string
  amount: number | string
  rates?: RateIn[]
}
export interface TimeAnswerIn {
  accept: boolean
  answer?: string | null
}
export interface TimeIn {
  hour_id?: number | null
  start?: string | null
  end?: string | null
  room?: string | null
}
export interface TimeOut {
  hour_id: number | null
  start: string
  end: string
  room: string | null
}
export interface TimeRequestOut {
  id: number
  day: string
  arrived: string
  left: string | null
  reason: string
  status: 'waiting' | 'done' | 'refused' | 'taken_back'
  asked_at: string
  answer: string | null
}
export interface TimesSum {
  here: number
  late: number
  late_minutes: number
  missing: number
  absent: number
  leave: number
}
export interface TimetableChoices {
  sections: TimetableSection[]
  teachers: UserBrief[]
  rooms: string[]
  hours: ClassHourOut[]
  start_day: string
}
export interface TimetableResultOut {
  rows: number
  classes_created: number
  teachers_assigned: number
  students_enrolled: number
  times_set: number
  warnings: string[]
  preview: boolean
  columns: Record<string, string>
}
export interface TimetableSection {
  id: number
  name: string
}
export interface TodayClassOut {
  offering_id: number
  subject_code: string
  subject_name: string
  section_name: string | null
  taken: boolean
  for_day: string
  start: string | null
  end: string | null
  room: string | null
  moved: boolean
  teacher: string | null
  substitute: boolean
}
export interface TodayOut {
  day: string
  now: string
  people: TodayPerson[]
  since: string | null
}
export interface TodayPerson {
  employee: UserBrief
  kind: 'teacher' | 'other'
  position: string | null
  department_id: number | null
  department: string | null
  part_time: boolean
  state: 'here' | 'left' | 'late' | 'not_yet' | 'leave' | 'free'
  arrived: string | null
  left: string | null
  starts: string | null
  late: number | null
  leave: 'day' | 'first' | 'second' | null
  other_phone: boolean
  may_correct: boolean
}
export interface TokenOut {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  session_expires_at: string
  must_change_password: boolean
}
export interface UndoPaidIn {
  slip_ids: number[]
  reason: string
}
export interface UnreadOut {
  unread: number
}
export interface UpcomingWorkOut {
  assignment_id: number
  offering_id: number
  subject_code: string
  section_name: string | null
  title: string
  kind: string
  due_at: string
  end_at: string | null
  late: boolean
}
export interface UserBrief {
  id: number
  login_id: string
  full_name: string
  photo_id: number | null
}
export interface UsualPhone {
  name: string
  since: string
}
export interface VersionOut {
  id: number
  answer_text: string | null
  answer_format: Record<string, unknown>[] | null
  files: FileOut[]
  submitted_at: string
}
export interface VoteIn {
  option_ids: number[]
}
export interface VoterOut {
  option_id: number
  text: string
  students: PersonOut[]
}
export interface WaitingNow {
  calls: number
  applications: number
  sections: number
  logins: number
}
export interface WaitingOut {
  day: string
  holiday: string | null
  reason: string | null
  classes: MeetingOut[]
}
export interface WaitingProgram {
  id: number
  code: string
  name: string
  waiting: number
}
export interface WaitingTime {
  employee: UserBrief
  request: TimeRequestOut
  scans: string[]
  may_correct: boolean
  why_not: string | null
}
export interface WaitingUser {
  id: number
  login_id: string
  full_name: string
  temporary_password_expires_at: string | null
}
export interface WebSessionOut {
  access_token: string
  expires_in: number
  user: MeOut
  backup_codes: string[] | null
}
export interface WeekDay {
  date: string
  holiday: string | null
}
export interface WeekOut {
  first: string
  last: string
  today: string
  days: WeekDay[]
  classes: MeetingOut[]
  no_time: ClassWithoutTime[]
}
export interface WhyNot {
  why: 'other_college' | 'too_expensive' | 'too_far' | 'other'
  count: number
}
export interface app__schemas__academics__StatusIn {
  status: 'planned' | 'current' | 'completed'
}
export interface app__schemas__people__StatusIn {
  student_ids: number[]
  status: 'dropped_out' | 'passed_out'
  on_date: string
  reason?: string | null
}
export interface app__schemas__requests__DecisionIn {
  approve: boolean
  answer?: string | null
  section_id?: number | null
}
export interface app__schemas__timetable__DecisionIn {
  classes: ClassKey[]
  kind: 'move' | 'cancel' | 'substitute' | 'usual'
  to_day?: string | null
  start?: string | null
  end?: string | null
  room?: string | null
  teacher_id?: number | null
  reason?: string | null
  anyway?: boolean
}
