/** The links of the side menu (teachers and everybody who works at the college). Which ones: pagesOf(). */
import type { Page } from '../lib/access'
import type { IconName } from '../ui/icons'

export interface Item { to: string; icon: IconName; label: string; on?: RegExp }
export const CHAT = /\/chat|^\/notices/
const ITEMS: Record<Page, Item> = {
  home: { to: '/', icon: 'home', label: 'Home', on: /^\/$/ },
  students: { to: '/students', icon: 'cap', label: 'Students', on: /^\/(students|records)/ },
  records: { to: '/records', icon: 'cap', label: 'Students', on: /^\/(students|records)/ },
  teachers: { to: '/teachers', icon: 'users', label: 'Teachers' },
  courses: { to: '/courses', icon: 'book', label: 'Courses', on: /^\/courses|^\/classes\/\d+$|^\/students/ },
  timetable: { to: '/timetable', icon: 'week', label: 'Timetable' },
  control: { to: '/class-control', icon: 'move', label: 'Class control' },
  attendance: { to: '/attendance', icon: 'check', label: 'Attendance', on: /\/attendance/ },
  work: { to: '/work', icon: 'doc', label: 'Assignments', on: /\/work/ },
  grades: { to: '/grades', icon: 'chart', label: 'Gradebook', on: /\/grades/ },
  chats: { to: '/chats', icon: 'chat', label: 'Announcements', on: CHAT },
  notices: { to: '/notices', icon: 'chat', label: 'Notices', on: CHAT },
  requests: { to: '/requests', icon: 'mail', label: 'Requests' },
  inquiries: { to: '/inquiries', icon: 'call', label: 'Inquiries' },
  applications: { to: '/applications', icon: 'doc', label: 'Applications' },
  new: { to: '/new-students', icon: 'users', label: 'New students' },
  logins: { to: '/logins', icon: 'login', label: 'Logins' },
  results: { to: '/results', icon: 'chart', label: 'Results' },
  absent: { to: '/absent', icon: 'phone', label: 'Absent today' },
  employees: { to: '/employees', icon: 'users', label: 'Employees' },
  today: { to: '/today', icon: 'approve', label: 'Today' },
  missing: { to: '/missing', icon: 'info', label: 'Missing records' },
  screens: { to: '/screens', icon: 'qr', label: 'QR screen' },
  leave: { to: '/leave', icon: 'mail', label: 'Leave' },
  times: { to: '/my-times', icon: 'clock', label: 'My times' },
  mine: { to: '/my-leave', icon: 'sun', label: 'My leave' },
  salary: { to: '/salary', icon: 'money', label: 'Salary' },
  mysalary: { to: '/my-salary', icon: 'money', label: 'My salary' },
  reports: { to: '/reports', icon: 'pie', label: 'Reports' },
  approvals: { to: '/approvals', icon: 'approve', label: 'Approvals' },
  access: { to: '/access', icon: 'key', label: 'People and access' },
  changes: { to: '/changes', icon: 'history', label: 'Change history' },
}
export const menuLabel = (page: Page, admin: boolean) => (page === 'grades' && admin ? 'Grades' : ITEMS[page].label)
/** With a page Students of its own, a student belongs to that link and not to Courses. */
export const menuItem = (page: Page, admin: boolean, students = admin): Item => ({ ...ITEMS[page], label: menuLabel(page, admin), ...(page === 'courses' && students && { on: /^\/courses|^\/classes\/\d+$/ }) })
