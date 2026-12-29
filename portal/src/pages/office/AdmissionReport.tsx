/** Reports, the tab Admission: from the first question to the login, only numbers (Stage 14). Blue is who asked, green who enrolled. */
import type { CSSProperties } from 'react'
import { many } from '../../lib/format'
import type { AdmissionReport, SessionSteps } from '../../lib/types'
import { Empty } from '../../ui/kit'
import { Icon, type IconName } from '../../ui/icons'
import type { Cell, Sheet } from '../../lib/xlsx'
import { WHY } from './common'
import { FromWhere, percent, Ring, scale, WHO } from '../admin/Reports'

type Step = 'asked' | 'applied' | 'accepted' | 'enrolled'
const STEPS: [Step, string, IconName, string][] = [['asked', 'Asked', 'chat', ''], ['applied', 'Applied', 'doc', 'asked'], ['accepted', 'Accepted', 'approve', 'applied'], ['enrolled', 'Enrolled', 'cap', 'accepted']]

export function Admission({ r }: { r: AdmissionReport }) {
  const now = r.by_session.find((s) => s.id === r.session_id)
  if (!r.by_session.length && !r.no_session) return <Empty>Nobody has asked yet. The charts fill up as Inquiry and Admission work.</Empty>
  return (
    <div className="report-grid admission">
      <div className="four">{STEPS.map(([key, name, icon, from]) => <Card key={key} what={key} name={name} icon={icon} from={from as Step | ''} list={r.by_session} now={now} />)}</div>
      <OverTime list={r.by_session} />
      <Who r={r} />
      <WaitingNow r={r} />
      <ByProgram r={r} />
      <FromWhere key={`${r.program_id} ${r.session_id}`} all={r.provinces} total={now?.asked ?? 0} title="Where they come from" none="Nobody has asked for this session." unit={['person', 'people']} fix="Inquiry can fill it in." />
      <WhyNot r={r} />
    </div>
  )
}

function Card({ what, name, icon, from, list, now }: { what: Step; name: string; icon: IconName; from: Step | ''; list: SessionSteps[]; now?: SessionSteps }) {
  const most = Math.max(1, ...list.map((s) => s[what])), value = now?.[what] ?? 0
  return (
    <section className={`rcard number ${what}`} aria-label={name}>
      <h2><span className="round"><Icon name={icon} size={20} /></span>{name}</h2>
      <p className="value">{value}</p>
      {list.length > 1 && <ol className="mini">{list.map((s) => (
        <li key={s.id} className={s === now ? 'on' : ''} title={`${s.name}: ${s[what]}`}><b>{s[what]}</b><i style={{ '--share': Math.max(.04, s[what] / most) } as CSSProperties} /><span className="unseen"> in {s.name}</span></li>
      ))}</ol>}
      <p className="mute">{from ? `${percent(value, now?.[from] ?? 0)} of ${name === 'Applied' ? 'who asked' : name === 'Accepted' ? 'who applied' : 'who was accepted'}` : now ? `For ${now.name}` : 'No session yet'}</p>
    </section>
  )
}

/** Two lines. The numbers stand above the blue and below the green points, so they never cross a line. */
function OverTime({ list }: { list: SessionSteps[] }) {
  const lines = scale(Math.max(1, ...list.map((s) => s.asked))), top = lines.at(-1)!
  const x = (i: number) => (list.length === 1 ? 50 : 8 + (i * 84) / (list.length - 1)), y = (n: number) => 100 - (n / top) * 100
  const points = (what: Step) => list.map((s, i) => `${x(i)},${y(s[what])}`).join(' ')
  return (
    <section className="rcard trend two" aria-label="Asked and enrolled over time">
      <h2>Asked and enrolled over time</h2>
      <p className="mute keys"><span><i className="asked" />Asked</span><span><i className="enrolled" />Enrolled</span></p>
      {!list.length ? <Empty>No data yet.</Empty> : (
        <div className="plot">
          <div className="field-of" aria-hidden="true">
            {lines.map((n) => <span key={n} className="line" style={{ top: `${y(n)}%` }}><small>{n}</small></span>)}
            {list.length > 1 && <svg viewBox="0 0 100 100" preserveAspectRatio="none"><polyline points={points('asked')} /><polyline className="enrolled" points={points('enrolled')} /></svg>}
          </div>
          <ol>{list.map((s, i) => (
            <li key={s.id} style={{ left: `${x(i)}%` }} title={`${s.name}: ${s.asked} asked, ${s.enrolled} enrolled`}>
              <b style={{ top: `${y(s.asked)}%` }}>{s.asked}<span className="unseen"> asked</span></b><i style={{ top: `${y(s.asked)}%` }} />
              <b className="enrolled" style={{ top: `${y(s.enrolled)}%` }}>{s.enrolled}<span className="unseen"> enrolled</span></b><i className="enrolled" style={{ top: `${y(s.enrolled)}%` }} />
              <small>{s.name}</small>
            </li>
          ))}</ol>
        </div>
      )}
    </section>
  )
}

function Who({ r: { genders: g } }: { r: AdmissionReport }) {
  const all = g.women + g.men + g.other + g.unknown
  return (
    <section className="rcard who-now" aria-label="Women and men">
      <h2>Women and men</h2><p className="mute">Everybody who asked</p>
      <Ring parts={WHO.filter(([k]) => g[k] > 0 || k === 'women' || k === 'men').map(([key, name]) => ({ key, name, n: g[key] }))} big={`${all}`} small="asked" />
    </section>
  )
}

function WaitingNow({ r: { waiting: w } }: { r: AdmissionReport }) {
  const rows: [string, string, IconName, number][] = [
    ['Calls for today', 'Inquiry', 'call', w.calls], ['Applications to check', 'Admission', 'doc', w.applications],
    ['No section yet', 'Admin', 'users', w.sections], ['No login yet', 'Enrollment', 'login', w.logins],
  ]
  return (
    <section className="rcard filled" aria-label="Waiting now">
      <h2>Waiting now</h2><p className="mute">Who has to do the next step, all sessions</p>
      <ul className="next-steps">{rows.map(([name, who, icon, n]) => <li key={name}><span className="round"><Icon name={icon} size={18} /></span><span>{name}<small>{who}</small></span><b>{n}</b></li>)}</ul>
    </section>
  )
}

function ByProgram({ r }: { r: AdmissionReport }) {
  const all = r.by_program.reduce((s, p) => STEPS.map(([k], i) => s[i]! + p[k]), [0, 0, 0, 0])
  const cells = (n: number[]) => <>{n.map((x, i) => <td key={STEPS[i]![0]} className="n">{x}</td>)}<td className="n"><span className="share"><span className="track"><i style={{ width: percent(n[3]!, n[0]!) }} /></span>{percent(n[3]!, n[0]!)}</span></td></>
  return (
    <section className="rcard by-program" aria-label="By program">
      <h2>By program</h2><p className="mute">Share enrolled: of all who asked</p>
      {!r.by_program.length ? <Empty>No programs yet.</Empty> : (
        <div className="scroll">
          <table className="table asked-programs">
            <thead><tr><th>Program</th>{STEPS.map(([k, name]) => <th key={k} className="n">{name}</th>)}<th className="n">Share</th></tr></thead>
            <tbody>{r.by_program.map((p) => <tr key={p.id} title={p.name}><td><b>{p.code}</b></td>{cells(STEPS.map(([k]) => p[k]))}</tr>)}</tbody>
            {r.by_program.length > 1 && <tfoot><tr><td>All</td>{cells(all)}</tr></tfoot>}
          </table>
        </div>
      )}
      {r.no_session > 0 && <p className="mute under-table">{many(r.no_session, 'more person', 'more people')} asked without choosing a session.</p>}
    </section>
  )
}

function WhyNot({ r }: { r: AdmissionReport }) {
  const all = r.not_coming.reduce((n, w) => n + w.count, 0), asked = r.by_program.reduce((n, p) => n + p.asked, 0)
  const most = Math.max(1, ...r.not_coming.map((w) => w.count))
  return (
    <section className="rcard why-not" aria-label="Why some did not come">
      <h2>Why some did not come</h2>
      {!all ? <Empty>Nobody said no yet.</Empty> : (
        <><p className="mute">{all} of the {asked} said no</p>
          <ul className="why">{r.not_coming.map((w) => <li key={w.why}><span>{WHY[w.why]}</span><b>{w.count}</b><span className="mute">{percent(w.count, all)}</span><span className="track"><i style={{ width: `${(w.count / most) * 100}%` }} /></span></li>)}</ul></>
      )}
    </section>
  )
}

/** The Excel file: the same numbers, no names. */
export function admissionSheets(r: AdmissionReport): Sheet[] {
  const session = r.sessions.find((s) => s.id === r.session_id)?.name ?? 'No session', program = r.programs.find((p) => p.id === r.program_id)?.code ?? 'All programs'
  const names = STEPS.map(([, name]) => name), g = r.genders, w = r.waiting
  return [
    { name: 'Programs', widths: [24, 12, 12, 12, 12], rows: [[session, ...names], ...r.by_program.map((p): Cell[] => [p.code, ...STEPS.map(([k]) => p[k])])] },
    { name: 'Sessions', widths: [24, 12, 12, 12, 12], rows: [[program, ...names], ...r.by_session.map((s): Cell[] => [s.name, ...STEPS.map(([k]) => s[k])])] },
    { name: 'Places', widths: [22, 24, 12], rows: [['Province', 'District', 'Asked'], ...r.provinces.flatMap((p): Cell[][] => (p.places.length ? p.places.map((d) => [p.name, d.name, d.count]) : [[p.name, '', 0]]))] },
    { name: 'Who and why', widths: [28, 12], rows: [['Asked', program], ...WHO.map(([k, name]): Cell[] => [name, g[k]]), ['', ''], ['Did not come', ''], ...r.not_coming.map((x): Cell[] => [WHY[x.why], x.count])] },
    { name: 'Waiting now', widths: [28, 12], rows: [['All sessions', ''], ['Calls for today', w.calls], ['Applications to check', w.applications], ['No section yet', w.sections], ['No login yet', w.logins]] },
  ]
}
