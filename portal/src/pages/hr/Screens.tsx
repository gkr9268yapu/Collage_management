/** The page QR screen: the tablets at the doors that show the code (Stage 17). HR works here, the founder looks. */
import { useState, type FormEvent } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { when } from '../../lib/format'
import type { ScreenLinkOut, ScreenOut, ScreensOut } from '../../lib/types'
import { useConfirm, useToast } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Button, Dialog, Empty, IconButton, Load, Note, PageHead, Tag } from '../../ui/kit'
import { Qr } from '../../ui/Qr'

const AFTER = ['/qr-screens', '/changes']
const STATE = {
  on: <Tag kind="good">Shows the code</Tag>, link: <Tag kind="warn">Waits for its tablet</Tag>, silent: <Tag kind="bad">Not connected</Tag>, off: <Tag kind="grey">Switched off</Tag>,
}
const address = (link: string) => `${location.origin}${import.meta.env.BASE_URL}door#${link}`

export default function ScreensPage() {
  const q = useGet<ScreensOut>('/qr-screens', { every: 15_000 })
  const [adding, setAdding] = useState(false), [link, setLink] = useState<ScreenLinkOut | null>(null)
  const add = useSave((name: string) => api<ScreenLinkOut>('/qr-screens', { json: { name } }), { again: AFTER, quiet: true, then: setLink })
  return (
    <>
      <PageHead title="QR screen" sub="A tablet or computer at the door shows a code that changes every 2 seconds. The employees scan it with the app.">
        {q.data?.may_change && <Button kind="main" icon="plus" onClick={() => setAdding(true)}>Add a screen</Button>}
      </PageHead>
      <Load q={q} lines={4}>
        {(d) => (
          <>
            {d.screens.length === 0 ? <Empty>No screen yet.{d.may_change && ' Add one, then open its link on the tablet at the door.'}</Empty> : (
              <ul className="requests screens">{d.screens.map((s) => <Row key={s.id} s={s} mayChange={d.may_change} onLink={setLink} />)}</ul>
            )}
            <Networks key={d.networks.join()} saved={d.networks} mayChange={d.may_change} />
          </>
        )}
      </Load>
      {adding && <FormDialog title="Add a screen" save="Add" fields={[{ name: 'name', label: 'Where does it stand?', required: true, maxLength: 80, hint: 'For example: Main door' }]} onClose={() => setAdding(false)} onSave={(v) => add.mutateAsync(String(v.name))} />}
      {link && <LinkDialog l={link} onClose={() => setLink(null)} />}
    </>
  )
}

function Row({ s, mayChange, onLink }: { s: ScreenOut; mayChange: boolean; onLink: (l: ScreenLinkOut) => void }) {
  const confirm = useConfirm()
  const [renaming, setRenaming] = useState(false)
  const change = useSave((v: { name?: string; is_active?: boolean }) => api(`/qr-screens/${s.id}`, { method: 'PATCH', json: v }), { again: AFTER, done: (_, v) => (v.is_active === undefined ? 'Saved' : v.is_active ? 'Switched on' : 'Switched off') })
  const again = useSave(() => api<ScreenLinkOut>(`/qr-screens/${s.id}/link`, { method: 'POST' }), { again: AFTER, then: onLink })
  const askLink = async () => { if (s.state === 'link' || (await confirm({ title: `Make a new link for ${s.name}?`, text: 'The tablet that shows the code now stops at once. Open the new link on the tablet at the door.', yes: 'Make a new link' }))) again.mutate() }
  const askOff = async () => { if (await confirm({ title: `Switch ${s.name} off?`, text: 'It shows no code until you switch it on again.', yes: 'Switch off' })) change.mutate({ is_active: false }) }
  return (
    <li>
      <div className="spread"><h2>{s.name}</h2>{STATE[s.state]}</div>
      <p className="mute">{s.last_seen_at ? `Last connected: ${when(s.last_seen_at)}${s.network ? `. Network: ${s.network}` : ''}` : 'Its link was not opened yet.'}</p>
      {s.state === 'silent' && <p>Is the tablet on, and is it connected to the internet?</p>}
      {mayChange && (
        <div className="actions left">
          <Button small icon="link" busy={again.isPending} onClick={() => void askLink()}>New link</Button>
          <Button small onClick={() => setRenaming(true)}>Rename</Button>
          {s.is_active ? <Button small busy={change.isPending} onClick={() => void askOff()}>Switch off</Button> : <Button small busy={change.isPending} onClick={() => change.mutate({ is_active: true })}>Switch on</Button>}
        </div>
      )}
      {renaming && <FormDialog title="Rename the screen" fields={[{ name: 'name', label: 'Name', required: true, maxLength: 80, value: s.name }]} onClose={() => setRenaming(false)} onSave={(v) => change.mutateAsync({ name: String(v.name) })} />}
    </li>
  )
}

function LinkDialog({ l, onClose }: { l: ScreenLinkOut; onClose: () => void }) {
  const toast = useToast()
  const url = address(l.link)
  const copy = () => navigator.clipboard
    ? navigator.clipboard.writeText(url).then(() => toast('Copied'), () => toast('Copying did not work. Select the link instead.', 'bad'))
    : toast('Copying needs https. Select the link instead.', 'bad')
  return (
    <Dialog title={`Link for ${l.screen.name}`} onClose={onClose}>
      <p className="intro">Open this link on the tablet at the door. Read the picture with the camera of the tablet, or copy the link.</p>
      <div className="door-link"><Qr text={url} label="The link as a QR code" /><p className="link-text">{url}</p><Button icon="link" onClick={() => void copy()}>Copy the link</Button></div>
      <Note>The link is shown only now, and it works once, on one tablet. When it was opened on the wrong device, make a new link.</Note>
      <div className="dialog-actions"><Button kind="main" onClick={onClose}>Done</Button></div>
    </Dialog>
  )
}

/** Only needed when the phones use another internet line than the screen. */
function Networks({ saved, mayChange }: { saved: string[]; mayChange: boolean }) {
  const [rows, setRows] = useState(saved)
  const changed = JSON.stringify(rows) !== JSON.stringify(saved)
  const save = useSave(() => api('/qr-screens/networks', { method: 'PUT', json: { networks: rows.map((x) => x.trim()) } }), { again: AFTER, done: 'Saved' })
  if (!mayChange && saved.length === 0) return null
  return (
    <section className="block">
      <h2>More networks</h2>
      <p className="mute part-hint">A phone must be on the same network as the screen, so nobody can scan from home. Usually nothing is needed here. Only when the Wi-Fi of the employees uses another internet line than the screen, write its address here.</p>
      <form className="networks" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        {rows.map((x, i) => (
          <div key={i}><input aria-label={`Network ${i + 1}`} required maxLength={49} placeholder="202.51.74.10" readOnly={!mayChange} value={x} onChange={(e) => setRows(rows.map((y, j) => (j === i ? e.target.value : y)))} />
            {mayChange && <IconButton icon="trash" label={`Remove ${x || 'this line'}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} />}</div>
        ))}
        {mayChange && <div className="actions left"><Button small icon="plus" disabled={rows.length >= 5} onClick={() => setRows([...rows, ''])}>Add a network</Button>{changed && <Button small type="submit" kind="main" busy={save.isPending}>Save</Button>}</div>}
      </form>
    </section>
  )
}
