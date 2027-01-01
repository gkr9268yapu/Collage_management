import { lazy } from 'react'
import { Route, Routes } from 'react-router-dom'
import { NotFound } from '../../App'
import { answersLeave, answersRequests, answersSalaries, asksLeave, givesAccess, isAdmin, isTeacher, makesCalls, opensEmployees, seesApplications, seesChanges, seesControl, seesEmployees, seesInquiries, seesLeave, seesLogins, seesNewStudents, seesRecords, seesReports, seesResults, seesSalaries, seesScreens, seesTimes, seesTimetable } from '../../lib/access'
import { useMe } from '../../lib/session'
import { ChatPage } from '../shared/Chat'
import NoticesOnlyPage from '../shared/Notices'
import { ResourcesPage } from '../shared/Resources'
import { MyTimetablePage } from '../shared/Timetable'
import { AttendanceDayPage, AttendanceSummaryPage, CoverPage } from './Attendance'
import { ClassListPage, ClassPage } from './Classes'
import { GradebookPage, StudentGradesPage } from './Gradebook'
import { HomePage, OfficeHomePage } from './Home'
import { MarkingPage } from './Marking'
import { StudentPage } from './Student'
import { WeekPage, WorkFormPage, WorkPage } from './Work'

const InquiriesPage = lazy(() => import('../office/Inquiries'))
const ApplicationsPage = lazy(() => import('../office/Applications'))
const NewStudentsPage = lazy(() => import('../office/NewStudents'))
const LoginsPage = lazy(() => import('../office/Logins'))
const ResultsPage = lazy(() => import('../office/Results'))
const EmployeesPage = lazy(() => import('../hr/Employees'))
const EmployeePage = lazy(() => import('../hr/Employee'))
const LeavePage = lazy(() => import('../hr/Leave'))
const MyLeavePage = lazy(() => import('../shared/MyLeave'))
const MySalaryPage = lazy(() => import('../shared/MySalary'))
const SalaryPage = lazy(() => import('../hr/Salary'))
const MyTimesPage = lazy(() => import('../shared/MyTimes'))
const TodayPage = lazy(() => import('../hr/Times'))
const MissingPage = lazy(() => import('../hr/Missing'))
const ScreensPage = lazy(() => import('../hr/Screens'))
const AbsentPage = lazy(() => import('../admin/Absent'))
const AccessPage = lazy(() => import('../admin/Access'))
const ApprovalsPage = lazy(() => import('../admin/Approvals'))
const ChangesPage = lazy(() => import('../admin/Changes'))
const TimetablePage = lazy(() => import('../admin/Timetable'))
const ClassControlPage = lazy(() => import('../admin/ClassControl'))
const RecordsPage = lazy(() => import('../admin/Records'))
const ReportsPage = lazy(() => import('../admin/Reports'))
const RequestsPage = lazy(() => import('../admin/Requests'))
const StudentsPage = lazy(() => import('../admin/Students'))
const TeachersPage = lazy(() => import('../admin/Teachers'))
const CoursesPage = lazy(() => import('../admin/Courses'))
const ProgramPage = lazy(() => import('../admin/Program'))

export default function StaffPages() {
  const me = useMe()
  const admin = isAdmin(me)
  const steps = <>{seesInquiries(me) && <Route path="inquiries" element={<InquiriesPage />} />}{seesApplications(me) && <Route path="applications" element={<ApplicationsPage />} />}{seesNewStudents(me) && <Route path="new-students" element={<NewStudentsPage />} />}{seesLogins(me) && <Route path="logins" element={<LoginsPage />} />}{seesResults(me) && <Route path="results" element={<ResultsPage />} />}</>
  const staff = <>{seesEmployees(me) && <Route path="employees" element={<EmployeesPage />} />}{opensEmployees(me) && <Route path="employees/:id" element={<EmployeePage />} />}{seesLeave(me) && <Route path="leave" element={<LeavePage />} />}{asksLeave(me) && <><Route path="my-leave" element={<MyLeavePage />} /><Route path="my-times" element={<MyTimesPage />} /><Route path="my-salary" element={<MySalaryPage />} /></>}{seesSalaries(me) && <Route path="salary" element={<SalaryPage />} />}{seesTimes(me) && <><Route path="today" element={<TodayPage />} /><Route path="missing" element={<MissingPage />} /></>}{seesScreens(me) && <Route path="screens" element={<ScreensPage />} />}</>
  const access = <>{steps}{staff}{seesTimetable(me) && <Route path="timetable" element={<TimetablePage />} />}{seesControl(me) && <Route path="class-control" element={<ClassControlPage />} />}{seesRecords(me) && <Route path="records" element={<RecordsPage />} />}{makesCalls(me) && <Route path="absent" element={<AbsentPage />} />}{seesReports(me) && <Route path="reports" element={<ReportsPage />} />}{(answersRequests(me) || answersLeave(me) || answersSalaries(me)) && <Route path="approvals" element={<ApprovalsPage />} />}{givesAccess(me) && <Route path="access" element={<AccessPage />} />}{seesChanges(me) && <Route path="changes" element={<ChangesPage />} />}</>
  // the office: no classes, so none of the class pages
  if (!admin && !isTeacher(me)) return <Routes><Route index element={<OfficeHomePage />} /><Route path="notices" element={<NoticesOnlyPage />} />{seesRecords(me) && <Route path="students/:id" element={<StudentPage />} />}{access}<Route path="*" element={<NotFound />} /></Routes>
  return (
    <Routes>
      <Route index element={<HomePage />} />
      <Route path="attendance" element={<ClassListPage title="Attendance" part="attendance" />} />
      {!seesTimetable(me) && <Route path="timetable" element={<MyTimetablePage />} />}
      <Route path="cover/:id" element={<CoverPage />} />
      <Route path="work" element={<ClassListPage title="Assignments and DQs" part="work" />} />
      <Route path="grades" element={<ClassListPage title={admin ? 'Grades' : 'Gradebook'} part="grades" />} />
      <Route path="chats" element={<ChatPage />} />
      <Route path="notices" element={<ChatPage />} />
      <Route path="classes/:id" element={<ClassPage />} />
      <Route path="classes/:id/attendance" element={<AttendanceDayPage />} />
      <Route path="classes/:id/attendance/summary" element={<AttendanceSummaryPage />} />
      <Route path="classes/:id/work" element={<WorkPage />} />
      <Route path="classes/:id/work/week/:week" element={<WeekPage />} />
      <Route path="classes/:id/grades" element={<GradebookPage />} />
      <Route path="classes/:id/grades/:student" element={<StudentGradesPage />} />
      <Route path="classes/:id/resources" element={<ResourcesPage />} />
      <Route path="classes/:id/changes" element={<ChangesPage />} />
      <Route path="classes/:id/chat" element={<ChatPage />} />
      <Route path="work/:work" element={<MarkingPage />} />
      <Route path="work/:work/edit" element={<WorkFormPage />} />
      <Route path="students/:id" element={<StudentPage />} />
      {admin ? (
        <>
          <Route path="students" element={<StudentsPage />} />
          <Route path="teachers" element={<TeachersPage />} />
          <Route path="courses" element={<CoursesPage />} />
          <Route path="courses/programs/:id" element={<ProgramPage />} />
          <Route path="requests" element={<RequestsPage />} />
        </>
      ) : (
        <Route path="courses" element={<ClassListPage title="My courses" part="" />} />
      )}
      {access}
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
