/** The departments of the college: a short list. HR and the admin change it (Stage 16). */
import { useState } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { many } from '../../lib/format'
import type { DepartmentOut } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { Button, IconButton, Load } from '../../ui/kit'

export function Departments() {
  const q = useGet<DepartmentOut[]>('/departments')
  return <Load q={q} lines={3}>{(rows) => <Rows key={JSON.stringify(rows)} saved={rows} />}</Load>
}

function Rows({ saved }: { saved: DepartmentOut[] }) {
  const [rows, setRows] = useState<{ id: number | null; name: string; people: number }[]>(saved)
  const changed = JSON.stringify(rows) !== JSON.stringify(saved)
  useUnsaved(changed)
  const save = useSave(() => api('/departments', { method: 'PUT', json: { departments: rows.map((r) => ({ id: r.id, name: r.name.trim() })) } }), { again: ['/departments', '/employees'], done: 'Departments saved' })
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <p className="mute">For example IT, Accounts or Security. Who is in a department that you remove keeps it.</p>
      <ul className="paper-kinds">
        {rows.map((r, i) => (
          <li key={r.id ?? `new ${i}`}>
            <input aria-label={`Department ${i + 1}`} required maxLength={80} value={r.name} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
            <span className="mute nowrap">{r.people ? many(r.people, 'person', 'people') : ''}</span>
            <IconButton icon="trash" label={`Remove ${r.name || 'this line'}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} />
          </li>
        ))}
      </ul>
      <div className="actions left">
        <Button small icon="plus" disabled={rows.length >= 100} onClick={() => setRows([...rows, { id: null, name: '', people: 0 }])}>Add a department</Button>
        <Button small type="submit" kind="main" busy={save.isPending} disabled={!changed}>Save the departments</Button>
      </div>
    </form>
  )
}
