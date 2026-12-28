/** Reports: how many students study, came and left, and where they come from (Stage 13). The server sends only counts.
 * For the founder, management with the tick for reports, the admin and Level 1. */
import { Fragment, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { query, saveBlob } from '../../lib/api'
import { useGet } from '../../lib/data'
import { many } from '../../lib/format'
import type { ProgramCounts, Province, ReportOut, SectionCounts } from '../../lib/types'
import { book, type Cell, type Sheet } from '../../lib/xlsx'
import { Button, Empty, Filter, Load, PageHead } from '../../ui/kit'
import { Icon } from '../../ui/icons'

type What = 'added' | 'dropped_out' | 'passed_out'
const WHAT: [What, string][] = [['added', 'Added'], ['dropped_out', 'Dropped out'], ['passed_out', 'Passed out']]
const COUNTS: ('studying' | What)[] = ['studying', 'added', 'dropped_out', 'passed_out']
const WHO = [['women', 'Women'], ['men', 'Men'], ['other', 'Other'], ['unknown', 'Not filled in']] as const
const percent = (n: number, all: number) => (all ? `${Math.round((n / all) * 100)}%` : '0%')
const sum = (rows: SectionCounts[]) => COUNTS.map((k) => rows.reduce((n, r) => n + r[k], 0))
const sectionsOf = (p: ProgramCounts) => p.sections.filter((s) => s.name !== null).length

export default function ReportsPage() {
  const [params, setParams] = useSearchParams()
  const session = params.get('session') ?? '', program = params.get('program') ?? ''
  const q = useGet<ReportOut>(`/reports${query({ session_id: session, program_id: program })}`, { keep: true })
  const go = (key: string, v: string) => setParams((old) => { if (v) old.set(key, v); else old.delete(key); return old }, { replace: true })
  const r = q.data
  return (
    <>
      <PageHead title="Reports" sub="Only numbers. No names, phone numbers or marks.">
        {r && r.programs.length > 0 && (
          <Filter label="Program" value={program} onChange={(e) => go('program', e.target.value)}>
            <option value="">All programs</option>
            {r.programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
          </Filter>
        )}
        {r && r.sessions.length > 0 && (
          <Filter label="Session" value={r.session_id ?? ''} onChange={(e) => go('session', e.target.value)}>
            {r.sessions.map((s) => <option key={s.id} value={s.id}>{s.name}{s.running ? ' (now)' : ''}</option>)}
          </Filter>
        )}
        <Button icon="save" disabled={!r} onClick={() => saveBlob(book(sheets(r!)), 'reports.xlsx')}>Download Excel</Button>
      </PageHead>
      <Load q={q} lines={8}>{(d) => (
        <>
          <div className="tiles">
            <StudyingNow r={d} />
            {WHAT.map(([what, name]) => <Bars key={what} r={d} what={what} name={name} />)}
          </div>
          <Places key={program} all={d.provinces} total={d.studying.total} />
          <Programs r={d} />
        </>
      )}</Load>
    </>
  )
}

function StudyingNow({ r: { studying: s } }: { r: ReportOut }) {
  const shown = WHO.filter(([k]) => s[k] > 0 || k === 'women' || k === 'men')
  return (
    <section className="tile" aria-label="Studying now">
      <h2>Studying now</h2>
      <p className="big">{s.total}</p>
      <div className="split-bar" aria-hidden="true">{shown.filter(([k]) => s[k] > 0).map(([k, name]) => <i key={k} className={k} style={{ flexGrow: s[k] }} title={`${name}: ${s[k]}, ${percent(s[k], s.total)}`} />)}</div>
      <ul className="legend">{shown.map(([k, name]) => <li key={k}><i className={k} />{name}<b>{s[k]}</b><span className="mute">{percent(s[k], s.total)}</span></li>)}</ul>
      {s.on_break > 0 && <p className="mute">{s.on_break} more on a study break.</p>}
      {s.no_class > 0 && <p className="mute">{s.no_class === 1 ? '1 is not in a class yet, and is not counted as added.' : `${s.no_class} are not in a class yet, and are not counted as added.`}</p>}
    </section>
  )
}

/** The number of the chosen session (the last bar), and the sessions before it. */
function Bars({ r, what, name }: { r: ReportOut; what: What; name: string }) {
  const list = r.by_session, now = list.at(-1), most = Math.max(1, ...list.map((s) => s[what]))
  return (
    <section className="tile" aria-label={name}>
      <h2>{name}</h2>
      {!now ? <p className="mute">No session has started yet.</p> : (
        <>
          <p className="chosen"><b>{now[what]}</b> <span className="mute">in {now.name}</span></p>
          <ol className="bars">{list.map((s) => (
            <li key={s.id} className={s === now ? 'on' : ''} title={`${s.name}: ${s[what]}`}>
              <div><b>{s[what]}</b><i style={{ height: `calc((100% - 24px) * ${s[what] / most})` }} /></div><small>{s.name}</small>
            </li>
          ))}</ol>
        </>
      )}
    </section>
  )
}

function Places({ all, total }: { all: Province[]; total: number }) {
  const [name, setName] = useState<string | null>(null)
  const open = all.find((p) => p.name === name) ?? all.find((p) => p.count > 0)
  const most = Math.max(1, ...all.map((p) => p.count)), mostHere = Math.max(1, ...(open?.places ?? []).map((p) => p.count))
  if (!total || !open) return <section className="block"><h2>Where students come from</h2><Empty>Nobody studies here now.</Empty></section>
  return (
    <div className="places">
      <section className="block">
        <h2>Where students come from</h2>
        <p className="mute">The permanent address of the students who study now. Click a province to see its districts.</p>
        <ul className="hbars">{all.map((p) => (
          <li key={p.name}>
            <button type="button" aria-pressed={p === open} title={`${p.name}: ${p.count}, ${percent(p.count, total)}`} onClick={() => setName(p.name)}>
              <span>{p.name}</span><span className="track"><i style={{ width: `${(p.count / most) * 100}%` }} /></span><b>{p.count}</b>
            </button>
          </li>
        ))}</ul>
      </section>
      <section className="block" aria-label={open.name} aria-live="polite">
        <h2>{open.kind === 'unknown' ? 'Address not filled in' : open.name}</h2>
        {open.kind === 'unknown' ? <p className="mute">{many(open.count, 'student')} without a province in the permanent address. The admin can fill it in on the page of the student.</p> : (
          <>
            <p className="mute">{many(open.count, 'student')}{open.count > 0 && (open.kind === 'abroad' ? ', by country' : ', by district')}</p>
            <ul className="hbars here">{open.places.map((p) => (
              <li key={p.name} title={`${p.name}: ${p.count}, ${percent(p.count, open.count)}`}><span>{p.name}</span><span className="track"><i style={{ width: `${(p.count / mostHere) * 100}%` }} /></span><b>{p.count}</b></li>
            ))}</ul>
          </>
        )}
      </section>
    </div>
  )
}

function Programs({ r }: { r: ReportOut }) {
  const [opened, setOpened] = useState<number[]>([])
  const only = r.by_program.length === 1
  const session = r.sessions.find((s) => s.id === r.session_id)?.name
  if (!r.by_program.length) return <section className="block"><h2>Programs and sections</h2><Empty>No programs yet.</Empty></section>
  const Numbers = ({ rows }: { rows: SectionCounts[] }) => <>{sum(rows).map((n, i) => <td key={i} className="n">{n}</td>)}</>
  return (
    <section className="block">
      <h2>Programs and sections</h2>
      <p className="mute">Studying is today{session && `; added, dropped out and passed out are in ${session}`}. {!only && 'Click a program to see its sections.'}</p>
      <div className="scroll">
        <table className="table programs">
          <thead><tr><th>Program</th><th className="n">Sections</th><th className="n">Studying</th><th className="n">Added</th><th className="n">Dropped out</th><th className="n">Passed out</th></tr></thead>
          <tbody>{r.by_program.map((p) => {
            const open = only || opened.includes(p.id)
            return (
              <Fragment key={p.id}>
                <tr>
                  <td>{only ? <b>{p.code}</b> : <button type="button" className="name" aria-expanded={open} onClick={() => setOpened((old) => (open ? old.filter((x) => x !== p.id) : [...old, p.id]))}><Icon name={open ? 'down' : 'right'} size={18} />{p.code}</button>}<small>{p.name}</small></td>
                  <td className="n">{sectionsOf(p)}</td><Numbers rows={p.sections} />
                </tr>
                {open && p.sections.map((s) => <tr key={s.name ?? ''} className="sub"><td>{s.name === null ? 'No section yet' : `Section ${s.name}`}</td><td /><Numbers rows={[s]} /></tr>)}
              </Fragment>
            )
          })}</tbody>
          {!only && <tfoot><tr><td>All programs</td><td className="n">{r.by_program.reduce((n, p) => n + sectionsOf(p), 0)}</td><Numbers rows={r.by_program.flatMap((p) => p.sections)} /></tr></tfoot>}
        </table>
      </div>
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
    { name: 'Sessions', widths: [24, 12, 14, 14], rows: [['Session', ...WHAT.map(([, name]) => name)], ...r.by_session.map((x): Cell[] => [x.name, ...WHAT.map(([k]) => x[k])])] },
    { name: 'Places', widths: [22, 24, 12], rows: [['Province', 'District or country', 'Students'], ...r.provinces.flatMap((p): Cell[][] => (p.places.length ? p.places.map((d) => [p.name, d.name, d.count]) : [[p.name, '', 0]]))] },
    { name: 'Programs', widths: [16, 18, 14, 24, 24, 24], rows: [['Program', 'Section', 'Studying now', ...WHAT.map(([, name]) => `${name}, ${session}`)], ...r.by_program.flatMap(rows), ['All', '', ...sum(r.by_program.flatMap((p) => p.sections))]] },
  ]
}
