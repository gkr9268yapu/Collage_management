/** Reports: how many students study, came and left, and where they come from (Stage 13). The server sends only counts.
 * For the founder, management with the tick for reports, the admin and Level 1. Who may also see the student records can click
 * a number and gets the list of these students. */
import { createContext, Fragment, useContext, useState, type CSSProperties } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { query, saveBlob } from '../../lib/api'
import { isAdmin, seesRecords } from '../../lib/access'
import { useGet } from '../../lib/data'
import { many } from '../../lib/format'
import { useMe } from '../../lib/session'
import { useSessions } from '../../lib/sessions'
import type { AdmissionReport, MaterialReport, ProgramCounts, Province, ReportOut, SectionCounts, SessionCounts } from '../../lib/types'
import { book, type Cell, type Sheet } from '../../lib/xlsx'
import { Button, Empty, Filter, Load, PageHead, TabButtons } from '../../ui/kit'
import { Icon, type IconName } from '../../ui/icons'
import { Admission, admissionSheets } from '../office/AdmissionReport'
import { Material, materialSheets } from './Material'
import { recordsLink, type RecordFind } from './Records'

type What = 'added' | 'dropped_out' | 'passed_out'
const WHAT: [What, string, IconName][] = [['added', 'Added', 'plus'], ['dropped_out', 'Dropped out', 'logout'], ['passed_out', 'Passed out', 'approve']]
const COUNTS: ('studying' | What)[] = ['studying', 'added', 'dropped_out', 'passed_out']
export const WHO = [['women', 'Women'], ['men', 'Men'], ['other', 'Other'], ['unknown', 'Not filled in']] as const
const GENDER = { women: 'Female', men: 'Male', other: 'Other', unknown: 'none' }
const FEW = 6 // so few sections in the whole college are all open from the start
export const percent = (n: number, all: number) => (all ? `${Math.round((n / all) * 100)}%` : '0%')
const sum = (rows: SectionCounts[]) => COUNTS.map((k) => rows.reduce((n, r) => n + r[k], 0))
const sectionsOf = (p: ProgramCounts) => p.sections.filter((s) => s.name !== null).length

const Chosen = createContext<number | null>(null) // the program
/** A number. Who may see the student records can click it: `find` is the filter of the list with these students. */
function Count({ n, of, find }: { n: number; of: string; find?: RecordFind }) {
  const me = useMe(), { search } = useLocation(), program = useContext(Chosen)
  if (!n || !find || !seesRecords(me)) return <>{n}</>
  return <Link className="count-link" to={recordsLink({ program, ...find })} state={{ report: search }} title="See these students" aria-label={`${n}, ${of}: see these students`}>{n}</Link>
}

export default function ReportsPage() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const session = params.get('session') ?? '', program = params.get('program') ?? ''
  const named = isAdmin(me) || me.levels.includes('founder') // Study material has the names of teachers
  const material = named && params.get('tab') === 'material'
  const admission = params.get('tab') === 'admission' // people on the way to the college: another list of sessions and numbers
  const ask = query({ session_id: session, program_id: program })
  const students = useGet<ReportOut>(admission || material ? null : `/reports${ask}`, { keep: true })
  const people = useGet<AdmissionReport>(admission ? `/reports/admission${ask}` : null, { keep: true })
  const study = useGet<MaterialReport>(material ? `/reports/material${query({ session_id: session })}` : null, { keep: true })
  const began = useSessions().sessions.filter((s) => s.status !== 'planned')
  const go = (key: string, v: string) => setParams((old) => { if (v) old.set(key, v); else old.delete(key); return old }, { replace: true })
  const r = material ? undefined : admission ? people.data : students.data
  const save = () => material ? saveBlob(book(materialSheets(study.data!)), 'study-material.xlsx') : saveBlob(book(admission ? admissionSheets(people.data!) : sheets(students.data!)), admission ? 'admission.xlsx' : 'reports.xlsx')
  return (
    <div className="report">
      <PageHead title="Reports" sub={material ? 'What the teachers put in for their classes, and what the students open.' : seesRecords(me) && !admission ? 'Click a number to see these students.' : 'Only numbers. No names, phone numbers or marks.'}>
        {r && r.programs.length > 0 && (
          <Filter label="Program" value={program} onChange={(e) => go('program', e.target.value)}>
            <option value="">All programs</option>
            {r.programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
          </Filter>
        )}
        {r && r.sessions.length > 0 && (
          <Filter label="Session" value={r.session_id ?? ''} onChange={(e) => go('session', e.target.value)}>
            {r.sessions.map((s) => <option key={s.id} value={s.id}>{s.name}{'running' in s && s.running ? ' (now)' : ''}</option>)}
          </Filter>
        )}
        {material && began.length > 0 && (
          <Filter label="Session" value={study.data?.session_id ?? ''} onChange={(e) => go('session', e.target.value)}>
            {began.map((s) => <option key={s.id} value={s.id}>{s.name}{s.status === 'current' ? ' (now)' : ''}</option>)}
          </Filter>
        )}
        <Button icon="save" disabled={material ? !study.data : !r} onClick={save}>Download Excel</Button>
      </PageHead>
      <TabButtons value={material ? 'material' : admission ? 'admission' : 'students'} onChange={(v) => setParams({ ...(program && { program }), ...(v !== 'students' && { tab: v }) }, { replace: true })} items={[['students', 'Students'], ['admission', 'Admission'], ...(named ? [['material', 'Study material'] as ['material', string]] : [])]} />
      {material ? <Load q={study} lines={8}>{(d) => <Material r={d} />}</Load> : admission ? <Load q={people} lines={8}>{(d) => <Admission r={d} />}</Load> : <Load q={students} lines={8}>{(d) => (
        <Chosen.Provider value={d.program_id}><div className="report-grid">
          <Cards r={d} />
          <Who r={d} />
          <Trend r={d} />
          <Addresses r={d} />
          <Programs r={d} />
          <Places key={program} all={d.provinces} total={d.studying.total} />
        </div></Chosen.Provider>
      )}</Load>}
    </div>
  )
}

/** "6 more than the session before". In words, not in percent: from 1 to 2 students would be 100%. */
function compared(list: SessionCounts[], what: 'studying' | What): string {
  if (list.length < 2) return 'The first session'
  const d = list.at(-1)![what] - list.at(-2)![what]
  return d === 0 ? 'Same as the session before' : `${Math.abs(d)} ${d > 0 ? 'more' : 'fewer'} than the session before`
}

/** The four numbers on top, each with small bars of up to five sessions. */
function Cards({ r }: { r: ReportOut }) {
  const list = r.by_session, now = list.at(-1)
  const newest = r.sessions[0]?.id === r.session_id // an older session is chosen: "Studying now" is still today
  const card = (what: 'studying' | What, name: string, icon: IconName, value: number, line: string) => {
    const most = Math.max(1, ...list.map((s) => s[what]))
    return (
      <section key={what} className={`rcard number ${what}`} aria-label={name}>
        <h2><span className="round"><Icon name={icon} size={20} /></span>{name}</h2>
        <p className="value"><Count n={value} of={name} find={what === 'studying' ? {} : { event: what, session: r.session_id }} /></p>
        {list.length > 1 && <ol className="mini">{list.map((s) => (
          <li key={s.id} className={s === now ? 'on' : ''} title={`${s.name}: ${s[what]}`}><b>{s[what]}</b><i style={{ '--share': Math.max(.04, s[what] / most) } as CSSProperties} /><span className="unseen"> in {s.name}</span></li>
        ))}</ol>}
        <p className="mute">{line}</p>
      </section>
    )
  }
  return (
    <div className="four">
      {card('studying', 'Studying now', 'cap', r.studying.total, !now ? 'No session has started yet' : newest ? compared(list, 'studying') : `${now.studying} at the end of ${now.name}`)}
      {WHAT.map(([what, name, icon]) => card(what, name, icon, now?.[what] ?? 0, now ? compared(list, what) : 'No session has started yet'))}
    </div>
  )
}

type Part = { key: string; name: string; n: number; find?: RecordFind }
/** A ring with a number in the middle; the list next to it has the same numbers in words. */
export function Ring({ parts, big, small }: { parts: Part[]; big: string; small: string }) {
  const some = parts.filter((p) => p.n > 0), all = some.reduce((n, p) => n + p.n, 0), gap = some.length > 1 ? 1 : 0
  let from = 0
  return (
    <div className="with-ring">
      <svg className="ring" viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="50" className="none" />
        {some.map((p) => {
          const size = (p.n / all) * 100, at = from
          from += size
          return <circle key={p.key} cx="60" cy="60" r="50" className={p.key} pathLength={100} strokeDasharray={gap ? `${Math.max(size - gap, 0.5)} 100` : undefined} strokeDashoffset={-at} transform="rotate(-90 60 60)"><title>{`${p.name}: ${p.n}`}</title></circle>
        })}
        <text x="60" y="64" className="t1">{big}</text><text x="60" y="79" className="t2">{small}</text>
      </svg>
      <ul className="legend">{parts.map((p) => <li key={p.key}><i className={p.key} />{p.name}<b>{p.find ? <Count n={p.n} of={p.name} find={p.find} /> : p.n}</b><span className="mute">{percent(p.n, all)}</span></li>)}</ul>
    </div>
  )
}

function Who({ r: { studying: s } }: { r: ReportOut }) {
  const parts = WHO.filter(([k]) => s[k] > 0 || k === 'women' || k === 'men').map(([key, name]) => ({ key, name, n: s[key], find: { gender: GENDER[key] } }))
  return (
    <section className="rcard who-now" aria-label="Women and men">
      <h2>Women and men</h2>
      <p className="mute">Who studies now{s.on_break > 0 && <>. <Count n={s.on_break} of="on a study break" find={{ status: 'on_break' }} /> more on a study break</>}</p>
      <Ring parts={parts} big={`${s.total}`} small={s.total === 1 ? 'student' : 'students'} />
    </section>
  )
}

function Addresses({ r }: { r: ReportOut }) {
  const all = r.studying.total, none = r.provinces.find((p) => p.kind === 'unknown')?.count ?? 0
  return (
    <section className="rcard filled" aria-label="Address filled in">
      <h2>Address filled in</h2>
      <p className="mute">{none > 0 ? 'The admin can fill in the rest on the page of the student' : 'The province of the permanent address'}</p>
      <Ring parts={[{ key: 'yes', name: 'Filled in', n: all - none }, { key: 'unknown', name: 'Not yet', n: none, find: { province: 'none' } }]} big={percent(all - none, all)} small="filled in" />
    </section>
  )
}

/** Lines on the scale of the chart: at most five, on round numbers. */
export function scale(most: number): number[] {
  const step = [1, 2, 5].flatMap((x) => [0, 1, 2, 3, 4].map((e) => x * 10 ** e)).sort((a, b) => a - b).find((x) => most / x <= 4) ?? most
  return Array.from({ length: Math.max(1, Math.ceil(most / step)) + 1 }, (_, i) => i * step)
}

/** Drawn in percent of the card, so that it fills any screen without stretching the letters. */
function Trend({ r }: { r: ReportOut }) {
  const list = r.by_session, lines = scale(Math.max(1, ...list.map((s) => s.studying))), top = lines.at(-1)!
  const x = (i: number) => (list.length === 1 ? 50 : 8 + (i * 84) / (list.length - 1)), y = (n: number) => 100 - (n / top) * 100
  const points = list.map((s, i) => `${x(i)},${y(s.studying)}`).join(' ')
  const none = r.studying.no_class
  return (
    <section className="rcard trend" aria-label="Students over time">
      <h2>Students over time</h2>
      <p className="mute">Studying at the end of each session{none > 0 && <> (<Count n={none} of="not in a class yet" find={{ no_class: 1 }} /> more not in a class yet)</>}</p>
      {!list.length ? <Empty>No session has started yet.</Empty> : (
        <div className="plot">
          <div className="field-of" aria-hidden="true">
            {lines.map((n) => <span key={n} className="line" style={{ top: `${y(n)}%` }}><small>{n}</small></span>)}
            {list.length > 1 && <svg viewBox="0 0 100 100" preserveAspectRatio="none"><polygon points={`${x(0)},100 ${points} ${x(list.length - 1)},100`} /><polyline points={points} /></svg>}
          </div>
          <ol>{list.map((s, i) => (
            <li key={s.id} style={{ left: `${x(i)}%` }} className={i === list.length - 1 ? 'on' : ''} title={`${s.name}: ${s.studying}`}>
              <b style={{ top: `${y(s.studying)}%` }}>{s.studying}</b><i style={{ top: `${y(s.studying)}%` }} /><small>{s.name}</small>
            </li>
          ))}</ol>
          {list.length === 1 && <p className="mute hint">From the second session on, a line shows the change.</p>}
        </div>
      )}
    </section>
  )
}

const Places = ({ all, total }: { all: Province[]; total: number }) =>
  <FromWhere all={all} total={total} title="Where students come from" none="Nobody studies here now." unit={['student', 'students']} fix="The admin can fill it in on the page of the student." links />

/** Provinces with bars; a click shows the districts. `links`: the numbers lead to these students. */
export function FromWhere({ all, total, title, none, unit, fix, links }: { all: Province[]; total: number; title: string; none: string; unit: [string, string]; fix: string; links?: boolean }) {
  const [name, setName] = useState<string | null>(null)
  const most = Math.max(1, ...all.map((p) => p.count))
  return (
    <section className="rcard where" aria-label={title}>
      <h2>{title}</h2>
      {!total ? <Empty>{none}</Empty> : (
        <>
          <p className="mute">{links ? 'The permanent address. Click' : 'Click'} a province to see its districts.</p>
          <ul className="hbars">{all.map((p) => {
            const where = { abroad: 'abroad', unknown: 'none' }[p.kind] ?? p.name
            const open = p.name === name, places = p.places.filter((x) => x.count > 0), mostHere = Math.max(1, ...places.map((x) => x.count))
            return (
              <li key={p.name} className={p.kind}>
                <div className="place" title={`${p.name}: ${p.count}, ${percent(p.count, total)}`}>
                  <button type="button" aria-expanded={open} disabled={!p.count} onClick={() => setName(open ? null : p.name)}>
                    <Icon name={open ? 'down' : 'right'} size={16} /><span>{p.name}</span><span className="track"><i style={{ width: `${(p.count / most) * 100}%` }} /></span>
                  </button>
                  <b><Count n={p.count} of={p.name} find={links ? { province: where } : undefined} /></b>
                </div>
                {open && (p.kind === 'unknown' ? <p className="mute inside">{many(p.count, ...unit)} without a province{links && ' in the permanent address'}. {fix}</p> : (
                  <ul className="inside" aria-label={p.name}>{places.map((x) => (
                    <li key={x.name} title={`${x.name}: ${x.count}, ${percent(x.count, p.count)}`}><span>{x.name}</span><span className="track"><i style={{ width: `${(x.count / mostHere) * 100}%` }} /></span><b><Count n={x.count} of={`${p.name}, ${x.name}`} find={links ? { province: where, district: x.name === 'Not filled in' ? 'none' : x.name } : undefined} /></b></li>
                  ))}</ul>
                ))}
              </li>
            )
          })}</ul>
        </>
      )}
    </section>
  )
}

function Programs({ r }: { r: ReportOut }) {
  const [turned, setTurned] = useState<number[]>([]) // opened or closed by hand
  const only = r.by_program.length === 1
  const few = r.by_program.reduce((n, p) => n + p.sections.length, 0) <= FEW
  const session = r.sessions.find((s) => s.id === r.session_id)?.name
  const most = Math.max(1, ...r.by_program.map((p) => sum(p.sections)[0]!))
  const numbers = (rows: SectionCounts[], of: string, find: RecordFind, bar = false) => sum(rows).map((n, i) => {
    const what = COUNTS[i]!
    const count = <Count n={n} of={`${of}, ${what === 'studying' ? 'studying' : WHAT.find(([k]) => k === what)![1].toLowerCase()}`} find={{ ...find, ...(what !== 'studying' && { event: what, session: r.session_id }) }} />
    return (
      <td key={what} className="n">{bar && i === 0 ? <span className="with-bar">{count}<span className="track"><i style={{ width: `${(n / most) * 100}%` }} /></span></span> : count}</td>
    )
  })
  return (
    <section className="rcard by-program" aria-label="Programs and sections">
      <h2>Programs and sections</h2>
      {!r.by_program.length ? <Empty>No programs yet.</Empty> : (
        <>
          <p className="mute">Studying is today{session && `; the others are in ${session}`}. {!only && `Click a program to ${few ? 'close' : 'see'} its sections.`}</p>
          <div className="scroll">
            <table className="table programs">
              <thead><tr><th>Program</th><th className="n">Sections</th><th className="n">Studying</th><th className="n">Added</th><th className="n">Dropped out</th><th className="n">Passed out</th></tr></thead>
              <tbody>{r.by_program.map((p) => {
                const open = only || few !== turned.includes(p.id)
                return (
                  <Fragment key={p.id}>
                    <tr>
                      <td>{only ? <b>{p.code}</b> : <button type="button" className="name" aria-expanded={open} onClick={() => setTurned((old) => (old.includes(p.id) ? old.filter((x) => x !== p.id) : [...old, p.id]))}><Icon name={open ? 'down' : 'right'} size={18} />{p.code}</button>}<small>{p.name}</small></td>
                      <td className="n">{sectionsOf(p)}</td>{numbers(p.sections, p.code, { program: p.id }, true)}
                    </tr>
                    {open && p.sections.map((s) => <tr key={s.name ?? ''} className="sub"><td>{s.name === null ? 'No section yet' : `Section ${s.name}`}</td><td />{numbers([s], `${p.code} ${s.name ?? 'no section yet'}`, { program: p.id, section: s.id ?? '0' })}</tr>)}
                  </Fragment>
                )
              })}</tbody>
              {!only && <tfoot><tr><td>All programs</td><td className="n">{r.by_program.reduce((n, p) => n + sectionsOf(p), 0)}</td>{numbers(r.by_program.flatMap((p) => p.sections), 'all programs', {})}</tr></tfoot>}
            </table>
          </div>
        </>
      )}
    </section>
  )
}

/** The Excel file: the numbers of the page, one sheet for each part. */
export function sheets(r: ReportOut): Sheet[] {
  const s = r.studying, session = r.sessions.find((x) => x.id === r.session_id)?.name ?? 'No session'
  const program = r.programs.find((p) => p.id === r.program_id)?.code ?? 'All programs'
  const rows = (p: ProgramCounts): Cell[][] => p.sections.map((x) => [p.code, x.name ?? 'No section yet', ...COUNTS.map((k) => x[k])])
  return [
    { name: 'Studying now', widths: [28, 16], rows: [['Studying now', program], ['Total', s.total], ...WHO.map(([k, name]): Cell[] => [name, s[k]]), ['On a study break (not in the total)', s.on_break], ['Not in a class yet', s.no_class]] },
    { name: 'Sessions', widths: [24, 22, 12, 14, 14], rows: [['Session', 'Studying at the end', ...WHAT.map(([, name]) => name)], ...r.by_session.map((x): Cell[] => [x.name, ...COUNTS.map((k) => x[k])])] },
    { name: 'Places', widths: [22, 24, 12], rows: [['Province', 'District or country', 'Students'], ...r.provinces.flatMap((p): Cell[][] => (p.places.length ? p.places.map((d) => [p.name, d.name, d.count]) : [[p.name, '', 0]]))] },
    { name: 'Programs', widths: [16, 18, 14, 24, 24, 24], rows: [['Program', 'Section', 'Studying now', ...WHAT.map(([, name]) => `${name}, ${session}`)], ...r.by_program.flatMap(rows), ['All', '', ...sum(r.by_program.flatMap((p) => p.sections))]] },
  ]
}
