/** What the logged-in person may do. Only for menus and buttons: the server checks every request by itself. */
import type { MeOut, OfferingOut } from './types'

export const isAdmin = (me: MeOut) => me.levels.includes('admin')
export const isTeacher = (me: MeOut) => me.role === 'teacher'
/** The page People and access: the founder, or management with this tick. */
export const givesAccess = (me: MeOut) => me.rights.includes('decide_access')
/** The page Approvals: section changes and study breaks. The founder, or management with this tick. */
export const answersRequests = (me: MeOut) => me.rights.includes('decide_section')
/** The page Reports (only numbers): the founder, management with this tick, the admin and Level 1. */
export const seesReports = (me: MeOut) => me.rights.includes('see_reports') || isAdmin(me) || me.levels.includes('numbers')
/** Every student's record, only to look: Level 2, the founder, management with this tick, and the admin. */
export const seesRecords = (me: MeOut) => me.rights.includes('see_students') || isAdmin(me) || me.levels.includes('records')
/** The page Absent today: Reception and the admin. */
export const makesCalls = (me: MeOut) => isAdmin(me) || me.levels.includes('reception')
const levelOrFounder = (level: string) => (me: Pick<MeOut, 'levels'>) => me.levels.includes(level) || me.levels.includes('founder')
/** Inquiries, Applications and Logins: their department works there, the founder only looks. */
export const seesInquiries = levelOrFounder('inquiry')
export const seesApplications = levelOrFounder('admission')
export const seesLogins = levelOrFounder('enrollment')
/** The page New students: the admin chooses the sections, the founder only looks. */
export const seesNewStudents = levelOrFounder('admin')
/** The page Timetable with every class: the admin and the founder; a head of program with the tick to see, only the own program. */
export const seesTimetable = (me: MeOut) => levelOrFounder('admin')(me) || !!me.head?.may.includes('see')
/** The page Class control: the admin decides, the founder looks. */
export const seesControl = levelOrFounder('admin')
/** The page Results: the numbers of all steps for Inquiry and Admission. */
export const seesResults = (me: Pick<MeOut, 'levels'>) => ['inquiry', 'admission'].some((x) => me.levels.includes(x))
/** The page Change history: each of these levels sees its own changes, the founder all. A teacher finds the
 * changes of a class on the page of that class. */
export const seesChanges = (me: MeOut) => isAdmin(me) || givesAccess(me) || answersRequests(me)
/** A teacher who may open more classes than the ones they teach. */
export const seesMore = (me: MeOut) => isTeacher(me) && (isAdmin(me) || !!me.head?.may.length)
/** Added to a list's address: show also the classes of my other levels, not only the ones I teach. */
export const everything = (me: MeOut) => (seesMore(me) ? 'true' : '')

const teaches = (me: MeOut, o: OfferingOut) => o.teachers.some((t) => t.id === me.id)
/** Add work, publish and write to the class: its teachers and the admin. */
export const mayRun = (me: MeOut, o: OfferingOut) => isAdmin(me) || teaches(me, o)
/** Open a class from the page of a student. Level 2 sees the student, but not the class. */
export const mayOpen = (me: MeOut, o: OfferingOut) => isAdmin(me) || teaches(me, o) || (isTeacher(me) && !seesRecords(me)) || (me.head?.program.id === o.program.id && me.head.may.length > 0)
/** What the founder ticked for a head of program, in the classes of that program. */
const ticked = (me: MeOut, o: OfferingOut, tick: 'correct' | 'teachers') => me.head?.program.id === o.program.id && me.head.may.includes(tick)
export const mayCorrect = (me: MeOut, o: OfferingOut) => mayRun(me, o) || ticked(me, o, 'correct')
export const mayChooseTeachers = (me: MeOut, o: OfferingOut) => isAdmin(me) || (ticked(me, o, 'teachers') && o.academic_session.status !== 'completed')

export const SHORT: Record<string, string> = {
  founder: 'Founder', management: 'Management', admin: 'Admin', head: 'Head of program', numbers: 'Level 1', records: 'Level 2',
  inquiry: 'Inquiry', admission: 'Admission', enrollment: 'Enrollment', reception: 'Reception', hr: 'HR',
}
/** "Teacher, head of BIT", "Founder, Admin", "Student": below the name on top of every page. */
export function roleName(me: MeOut): string {
  if (me.role === 'student') return 'Student'
  const names = me.levels.map((x) => (x === 'head' && me.head ? `Head of ${me.head.program.code}` : (SHORT[x] ?? x)))
  return [...(isTeacher(me) ? ['Teacher'] : []), ...names].join(', ') || me.job_title || 'No access yet'
}

type Shape = Pick<MeOut, 'role' | 'levels' | 'rights'>
export type Page = 'home' | 'students' | 'records' | 'teachers' | 'courses' | 'timetable' | 'control' | 'attendance' | 'work' | 'grades' | 'chats' | 'requests' | 'inquiries' | 'applications' | 'new' | 'logins' | 'results' | 'absent' | 'reports' | 'approvals' | 'access' | 'changes'
/** The pages in the side menu. More come with the next stages; a page that isn't built is not promised here. */
export function pagesOf({ role, levels, rights }: Shape): Page[] {
  const classes: Page[] = levels.includes('admin') ? ['students', 'teachers', 'courses', 'timetable', 'control', 'attendance', 'work', 'grades', 'chats', 'requests']
    : role === 'teacher' ? ['timetable', 'attendance', 'work', 'courses', 'grades', 'chats'] : []
  // the founder without classes of their own only looks at them
  if (levels.includes('founder') && !levels.includes('admin')) classes.push(...(['timetable', 'control'] as const).filter((x) => !classes.includes(x)))
  const may = (right: string) => levels.includes('founder') || (levels.includes('management') && rights.includes(right))
  const access = may('decide_access'), answers = may('decide_section')
  const calls = levels.includes('admin') || levels.includes('reception')
  const reports = may('see_reports') || levels.includes('admin') || levels.includes('numbers')
  // the admin has a page Students of their own
  const records = !levels.includes('admin') && (may('see_students') || levels.includes('records'))
  const steps: [Page, boolean][] = [['inquiries', seesInquiries({ levels })], ['applications', seesApplications({ levels })], ['new', seesNewStudents({ levels })], ['logins', seesLogins({ levels })], ['results', seesResults({ levels })]]
  return ['home', ...classes, ...(records ? ['records' as Page] : []), ...steps.filter(([, on]) => on).map(([page]) => page), ...(calls ? ['absent' as Page] : []), ...(reports ? ['reports' as Page] : []), ...(answers ? ['approvals' as Page] : []), ...(access ? ['access' as Page] : []), ...(access || answers || levels.includes('admin') ? ['changes' as Page] : [])]
}
