/** Windows used on several admin pages. */
import { useRef, useState, type ReactNode } from 'react'
import { api, formOf, saveBlob, type ApiError } from '../../lib/api'
import { useSave } from '../../lib/data'
import { isoDay, when, whenIn } from '../../lib/format'
import { excel } from '../../lib/xlsx'
import { useToast } from '../../ui/feedback'
import { Area, Button, Dialog, FileButton, Note } from '../../ui/kit'

export interface Account {
  name: string
  login: string
  password: string
  until: string
}

/** The Excel file the office sends to the new students or teachers. */
export function saveAccounts(accounts: Account[], what: string) {
  const rows = accounts.map((a) => [a.name, a.login, a.password, when(a.until)])
  saveBlob(excel([['Name', 'Login ID', 'Temporary password', 'Valid until'], ...rows], [28, 16, 22, 26]), `${what}-passwords-${isoDay(new Date())}.xlsx`)
}

/** A temporary password is shown once: here, and never again. */
export function PasswordDialog({ account, onClose }: { account: Account; onClose: () => void }) {
  const toast = useToast()
  const copy = () => navigator.clipboard
    ? navigator.clipboard.writeText(`${account.name}\nLogin ID: ${account.login}\nTemporary password: ${account.password}`).then(() => toast('Copied'), () => toast('Copying did not work. Select the text instead.', 'bad'))
    : toast('Copying needs https. Select the text instead.', 'bad')
  return (
    <Dialog title="Temporary password" onClose={onClose} narrow>
      <p>Give this to {account.name}. It is shown only now.</p>
      <dl className="secret">
        <div><dt>Login ID</dt><dd>{account.login}</dd></div>
        <div><dt>Password</dt><dd>{account.password}</dd></div>
      </dl>
      <p className="mute">Valid until {whenIn(account.until)}. At the first login they choose their own.</p>
      <div className="dialog-actions">
        <Button onClick={copy}>Copy</Button>
        <Button icon="save" onClick={() => saveAccounts([account], account.login)}>Excel file</Button>
        <Button kind="main" onClick={onClose}>Done</Button>
      </div>
    </Dialog>
  )
}

interface ImportProps<T> {
  title: string
  path: string
  columns: string
  example: string
  help: ReactNode
  more?: ReactNode // below the example
  /** What the file will do (from the check), before anything is saved. */
  preview: (r: T) => ReactNode
  /** What was done. Without it the window closes. */
  result?: (r: T) => ReactNode
  onDone: (r: T) => void
  onClose: () => void
}

/** Excel or pasted rows. The server first only checks everything; the admin sees the result, then imports. */
export function ImportDialog<T extends { columns: Record<string, string> }>({ title, path, columns, example, help, more, preview, result, onDone, onClose }: ImportProps<T>) {
  const [paste, setPaste] = useState(false)
  const [text, setText] = useState('')
  const [checked, setChecked] = useState<T | null>(null)
  const [done, setDone] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const file = useRef<File | null>(null)
  const send = (check: boolean) => api<T>(`${path}?preview=${check}`, { form: formOf({ file: file.current }) })
  const options = { quiet: true }
  const check = useSave(() => send(true), { ...options, then: setChecked })
  const save = useSave(() => send(false), { ...options, then: (r) => { onDone(r); if (result) setDone(r); else onClose() } })
  const run = (m: typeof check) => { setError(null); m.mutate(undefined, { onError: setError }) }
  const choose = (f: File) => { file.current = f; run(check) }

  return (
    <Dialog title={title} onClose={onClose} wide>
      {done ? result!(done) : checked ? (
        <>
          <p><b>{file.current!.name}</b> is fine. Nothing is saved yet.</p>
          <p className="mute">Columns read: {Object.entries(checked.columns).map(([k, v]) => (k === v ? k : `${v} as ${k}`)).join(', ')}</p>
          {preview(checked)}
        </>
      ) : (
        <>
          {help}
          <p>Columns: <code>{columns}</code></p>
          <p>Example: <code>{example}</code></p>
          {more}
          {paste && <Area label="Rows copied from Excel or Google Sheets, with the header row" rows={7} value={text} autoFocus onChange={(e) => setText(e.target.value)} />}
        </>
      )}
      {error && (
        <Note kind="bad">
          <b>{error.message}</b>
          {error.details.length > 0 && <ul className="problems">{error.details.slice(0, 50).map((d, i) => <li key={i}>{d}</li>)}{error.details.length > 50 && <li>and {error.details.length - 50} more</li>}</ul>}
        </Note>
      )}
      <div className="dialog-actions">
        {done ? <Button kind="main" onClick={onClose}>Done</Button> : checked ? (
          <><Button onClick={() => { setChecked(null); setError(null) }}>Back</Button><Button kind="main" busy={save.isPending} onClick={() => run(save)}>Import</Button></>
        ) : (
          <>
            <Button onClick={() => { setPaste(!paste); setError(null) }}>{paste ? 'Use a file' : 'Paste rows'}</Button>
            {paste
              ? <Button kind="main" busy={check.isPending} disabled={!text.trim()} onClick={() => choose(new File([text], 'pasted.tsv', { type: 'text/plain' }))}>Check rows</Button>
              : <FileButton kind="main" icon="up" busy={check.isPending} accept=".csv,.xlsx,.xls,.ods,.tsv,.txt" onFiles={([f]) => choose(f!)}>Choose Excel or CSV file</FileButton>}
          </>
        )}
      </div>
    </Dialog>
  )
}
