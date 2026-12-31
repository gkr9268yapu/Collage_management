import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './lib/session'
import { SessionsProvider } from './lib/sessions'
import { FirstPasswordPage, LoginPage } from './pages/Login'
import { BackupCodesPage } from './pages/LoginStep'
import { NotificationsPage } from './pages/shared/Notifications'
import { PasswordPage, ProfilePage } from './pages/shared/Profile'
import { CollegeSettingsPage, SettingsPage } from './pages/shared/Settings'
import { SearchPage } from './pages/shared/Search'
import { Shell } from './shell/Shell'
import { Button, Empty, LinkButton } from './ui/kit'

// each role's pages are a file of their own: a student never downloads the admin's pages
const StudentPages = lazy(() => import('./pages/student'))
const StaffPages = lazy(() => import('./pages/staff'))
const DoorPage = lazy(() => import('./pages/door/Door').then((m) => ({ default: m.DoorPage })))

/** The menus and pages follow the role, but the server checks every request again by itself. */
export function App() {
  const { user, ready, problem, newCodes } = useAuth()
  // the tablet at the door has no login (Stage 17)
  if (useLocation().pathname === '/door') return <Suspense fallback={null}><DoorPage /></Suspense>
  if (!ready) return <div className="starting"><span className="spin" /></div>
  if (problem && !user)
    return <div className="starting"><Empty action={<Button kind="main" onClick={() => location.reload()}>Try again</Button>}>{problem}</Empty></div>
  if (!user) return <LoginPage />
  if (newCodes) return <BackupCodesPage />
  if (user.must_change_password) return <FirstPasswordPage />
  const Pages = user.role === 'student' ? StudentPages : StaffPages
  return (
    <SessionsProvider key={user.id}>
      <Routes>
        <Route element={<Shell />}>
          <Route path="login" element={<Navigate to="/" replace />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="profile/password" element={<PasswordPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="settings/college" element={<Suspense fallback={null}><CollegeSettingsPage /></Suspense>} />
          <Route path="*" element={<Suspense fallback={<div className="loading"><i /><i /><i /></div>}><Pages /></Suspense>} />
        </Route>
      </Routes>
    </SessionsProvider>
  )
}

export const NotFound = () => <Empty action={<LinkButton to="/">Go to Home</LinkButton>}>This page does not exist, or it is not for your account.</Empty>
