import { Route, Routes } from 'react-router-dom'
import { NotFound } from '../../App'
import { ChatPage } from '../shared/Chat'
import { ResourcesPage } from '../shared/Resources'
import { AttendancePage, ClassAttendancePage } from './Attendance'
import { ClassGradesPage, GradesPage, HistoryPage } from './Grades'
import { HomePage } from './Home'
import { MyTimetablePage } from '../shared/Timetable'
import { RequestsPage } from './Requests'
import { MyTeachersPage } from './Teachers'
import { ClassPage, WorkListPage, WorkPage } from './Work'

export default function StudentPages() {
  return (
    <Routes>
      <Route index element={<HomePage />} />
      <Route path="attendance" element={<AttendancePage />} />
      <Route path="timetable" element={<MyTimetablePage />} />
      <Route path="work" element={<WorkListPage />} />
      <Route path="work/:id" element={<WorkPage />} />
      <Route path="grades" element={<GradesPage />} />
      <Route path="history" element={<HistoryPage />} />
      <Route path="chats" element={<ChatPage />} />
      <Route path="notices" element={<ChatPage />} />
      <Route path="teachers" element={<MyTeachersPage />} />
      <Route path="requests" element={<RequestsPage />} />
      <Route path="classes/:id" element={<ClassPage />} />
      <Route path="classes/:id/attendance" element={<ClassAttendancePage />} />
      <Route path="classes/:id/grades" element={<ClassGradesPage />} />
      <Route path="classes/:id/resources" element={<ResourcesPage />} />
      <Route path="classes/:id/chat" element={<ChatPage />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
