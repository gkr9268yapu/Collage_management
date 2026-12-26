/** Settings, opened from the bottom-left corner. The admin also finds the rules of the college here. */
import { lazy } from 'react'
import { Link } from 'react-router-dom'
import { isAdmin, isTeacher } from '../../lib/access'
import type { ApiError } from '../../lib/api'
import { useAuth, useMe } from '../../lib/session'
import { setLook, useLook, type Look } from '../../lib/theme'
import { useToast } from '../../ui/feedback'
import { Icon, type IconName } from '../../ui/icons'
import { PageHead } from '../../ui/kit'
import { NotFound } from '../../App'
import { PhoneNotices } from './Notifications'
import { Logins } from './SafeLogin'

const CollegeRules = lazy(() => import('../admin/Settings'))

const LOOKS: [Look, IconName, string, string][] = [
  ['light', 'sun', 'Light', 'White pages'],
  ['dark', 'moon', 'Dark', 'Easier on the eyes at night'],
  ['system', 'screen', 'Same as this device', 'Changes when the device changes'],
]

const Tabs = () => (
  <nav className="tabs" aria-label="Settings">
    <SettingsTab to="/settings">My settings</SettingsTab>
    <SettingsTab to="/settings/college">College settings</SettingsTab>
  </nav>
)
function SettingsTab({ to, children }: { to: string; children: string }) {
  const here = window.location.pathname.replace(/\/$/, '').endsWith(to)
  return <Link to={to} className={here ? 'active' : ''} aria-current={here ? 'page' : undefined}>{children}</Link>
}

export function CollegeSettingsPage() {
  if (!isAdmin(useMe())) return <NotFound />
  return <CollegeRules tabs={<Tabs />} />
}

export function SettingsPage() {
  const me = useMe()
  const { logout } = useAuth()
  const toast = useToast()
  const look = useLook()
  return (
    <>
      <PageHead title="Settings" />
      {isAdmin(me) && <Tabs />}
      <div className="narrow-page">
        <section className="block">
          <h2 id="look">Look</h2>
          <div className="looks" role="radiogroup" aria-labelledby="look">
            {LOOKS.map(([v, icon, name, hint]) => (
              <label key={v} className={v === look ? 'on' : ''}>
                <input type="radio" name="look" checked={v === look} onChange={() => setLook(v)} />
                <Icon name={icon} size={24} /><b>{name}</b><small>{hint}</small>
              </label>
            ))}
          </div>
        </section>
        <section className="block">
          <h2>Account</h2>
          <div className="rows">
            <Row to="/profile" icon="user" title="My profile" text="Photo, phone and email" />
            <Row to="/profile/password" icon="lock" title="Change password" text="Your phone and other browsers will be logged out" />
          </div>
        </section>
        <Logins />
        {(me.role === 'student' || isTeacher(me)) && <PhoneNotices />}
        <section className="block">
          <h2>More</h2>
          <div className="rows">
            <a href="/privacy" target="_blank" rel="noopener"><Icon name="info" /><span><b>Privacy policy</b><small>What the college saves about you</small></span><Icon name="right" size={18} /></a>
            <button type="button" onClick={() => logout().catch((e: ApiError) => toast(e.message, 'bad'))}><Icon name="logout" /><span><b>Log out</b><small>{me.full_name}, {me.login_id}</small></span></button>
          </div>
        </section>
      </div>
    </>
  )
}
const Row = ({ to, icon, title, text }: { to: string; icon: IconName; title: string; text: string }) => (
  <Link to={to}><Icon name={icon} /><span><b>{title}</b><small>{text}</small></span><Icon name="right" size={18} /></Link>
)
