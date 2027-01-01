/** The Resources of a class: its documents (notes, slides) and its links (videos, online tools).
 * Students open them; the class's teachers and the admin also add, change and remove them. */
import { useState, type FormEvent } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { api, blob, formOf, saveBlob, type ApiError } from '../../lib/api'
import { useQueryClient } from '@tanstack/react-query'
import { keyOf, useGet, useSave } from '../../lib/data'
import { day, fileSize, isoDay, toDate } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { OfferingOut, ResourceOut, ResourcesOut } from '../../lib/types'
import { useConfirm, useToast } from '../../ui/feedback'
import { canShow, FILE_KINDS, useFileViewer } from '../../ui/files'
import { FormDialog, orNull, type FieldSpec } from '../../ui/form'
import { Icon } from '../../ui/icons'
import { Area, Button, Check, Dialog, Empty, FileButton, IconButton, Input, Load, Note, PageHead } from '../../ui/kit'
import { ClassCrumb } from '../staff/Classes'
import { ClassHead, ClassTabs } from '../student/Work'
import { Feet, OpenedDialog, QuestionsDialog } from './Material'

type Kind = 'document' | 'link'
const added = (r: ResourceOut) => day(isoDay(toDate(r.created_at)))
const kindOf = (name: string) => (/\.([a-z0-9]+)$/i.exec(name)?.[1] ?? 'file').toUpperCase()
const host = (url: string) => new URL(url).hostname.replace(/^www\./, '')

export function ResourcesPage() {
  const { id } = useParams()
  const student = useMe().role === 'student'
  const q = useGet<OfferingOut>(`/offerings/${id}`)
  return (
    <Load q={q}>
      {(o) => (
        <>
          {student ? <><ClassHead o={o} /><ClassTabs id={o.id} /></> : <PageHead crumb={<ClassCrumb o={o} />} title="Resources" />}
          <Resources o={o} />
        </>
      )}
    </Load>
  )
}

function Resources({ o }: { o: OfferingOut }) {
  const path = `/offerings/${o.id}/resources`
  const q = useGet<ResourcesOut>(path)
  const cache = useQueryClient()
  const student = useMe().role === 'student'
  const [who, setWho] = useState<number | null>(null)
  const [params, setParams] = useSearchParams()
  const asked = Number(params.get('questions')) || null // the questions of this document are open
  const show = (id: number | null) => setParams(id ? { questions: String(id) } : {}, { replace: true })
  // the server writes down that I opened a file; the tick shows at once
  const opened = (r: ResourceOut) => {
    if (!student) return
    const mark = (list: ResourceOut[]) => list.map((x) => (x.id === r.id ? { ...x, i_opened: true } : x))
    cache.setQueryData<ResourcesOut>(keyOf(path), (d) => d && { ...d, documents: mark(d.documents), links: mark(d.links) })
    if (r.url) void api(`/resources/${r.id}/opened`, { method: 'POST' }).catch(() => {})
  }
  const confirm = useConfirm()
  const [adding, setAdding] = useState<Kind | null>(null)
  const [editing, setEditing] = useState<ResourceOut | null>(null)
  const save = useSave((v: { id: number; json: unknown }) => api(`/resources/${v.id}`, { method: 'PUT', json: v.json }), { again: [path], done: 'Saved', quiet: true })
  const remove = useSave((r: ResourceOut) => api(`/resources/${r.id}`, { method: 'DELETE' }), { again: [path], done: 'Removed' })
  async function ask(r: ResourceOut) {
    if (await confirm({ title: `Remove ${r.title}?`, text: 'The students of this class can no longer open it. If you added it to other sections too, it stays there. You can get it back in the change history of the class.', yes: 'Remove', danger: true })) remove.mutate(r)
  }
  return (
    <Load q={q}>
      {(d) => {
        const change = d.can_edit
          ? (r: ResourceOut) => <><IconButton icon="edit" label={`Change ${r.title}`} onClick={() => setEditing(r)} /><IconButton icon="trash" label={`Remove ${r.title}`} disabled={remove.isPending} onClick={() => void ask(r)} /></>
          : null
        const feet = (r: ResourceOut) => <Feet r={r} canReact={d.can_react} onWho={() => setWho(r.id)} onQuestions={() => show(r.id)} />
        return (
          <>
            {student && <p className="mute told">Your teacher sees which documents and links you have opened.</p>}
            <section className="block">
              <div className="block-head"><h2>Documents</h2>{d.can_edit && <Button small icon="plus" onClick={() => setAdding('document')}>Add a document</Button>}</div>
              {d.documents.length ? <Documents rows={d.documents} change={change} feet={feet} opened={opened} /> : <Empty>{d.can_edit ? 'No documents yet. Add your notes, slides or question papers here.' : 'Your teacher has not added any documents yet.'}</Empty>}
            </section>
            <section className="block">
              <div className="block-head"><h2>Links and tools</h2>{d.can_edit && <Button small icon="plus" onClick={() => setAdding('link')}>Add a link</Button>}</div>
              {d.links.length ? <Links rows={d.links} change={change} feet={feet} opened={opened} /> : <Empty>{d.can_edit ? 'No links yet. Add a video, a website or an online tool here.' : 'Your teacher has not added any links yet.'}</Empty>}
            </section>
            {who !== null && <OpenedDialog id={who} onClose={() => setWho(null)} />}
            {asked !== null && <QuestionsDialog key={asked} id={asked} offering={o.id} onClose={() => show(null)} />}
            {adding && <AddDialog kind={adding} o={o} d={d} onClose={() => setAdding(null)} />}
            {editing && (
              <FormDialog title={editing.file ? 'Change document' : 'Change link'} fields={fieldsOf(editing)} onClose={() => setEditing(null)}
                onSave={(v) => save.mutateAsync({ id: editing.id, json: { title: v.title, description: orNull(v.description), url: editing.url === null ? null : v.url } })} />
            )}
          </>
        )
      }}
    </Load>
  )
}
const fieldsOf = (r: ResourceOut): FieldSpec[] => [
  { name: 'title', label: 'Name', value: r.title, required: true, maxLength: 200 },
  ...(r.url === null ? [] : [{ name: 'url', label: 'Web address', value: r.url, required: true, maxLength: 2000 }]),
  { name: 'description', label: 'Description (optional)', type: 'area', value: r.description, maxLength: 500 },
]

type Change = ((r: ResourceOut) => React.ReactNode) | null
interface Rows { rows: ResourceOut[]; change: Change; feet: (r: ResourceOut) => React.ReactNode; opened: (r: ResourceOut) => void }
function Documents({ rows, change, feet, opened }: Rows) {
  const { show, viewer } = useFileViewer()
  const toast = useToast()
  const [busy, setBusy] = useState<number | null>(null)
  async function get(r: ResourceOut) {
    setBusy(r.id)
    try {
      saveBlob((await blob(`/files/${r.file!.id}`)).blob, r.file!.name)
      opened(r)
    } catch (e) {
      toast((e as ApiError).message, 'bad')
    } finally {
      setBusy(null)
    }
  }
  return (
    <div className="scroll">
      <table className="table resources">
        <thead><tr><th>Document</th><th className="wide">Type</th><th className="wide n">Size</th><th className="wide">Added</th><th /></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td><button type="button" className="as-link" onClick={() => { if (canShow(r.file!.mime_type)) { show(r.file!); opened(r) } else void get(r) }}>{r.title}</button><small className="phone">{kindOf(r.file!.name)}, {fileSize(r.file!.size_bytes)}</small>{r.description && <small className="pre">{r.description}</small>}{feet(r)}</td>
              <td className="wide">{kindOf(r.file!.name)}</td>
              <td className="wide n nowrap">{fileSize(r.file!.size_bytes)}</td>
              <td className="wide nowrap">{added(r)}</td>
              <td className="end"><span className="row-actions"><Button small icon="save" aria-label={`Download ${r.title}`} busy={busy === r.id} disabled={busy !== null} onClick={() => void get(r)}><span className="wide">Download</span></Button>{change?.(r)}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      {viewer}
    </div>
  )
}

function Links({ rows, change, feet, opened }: Rows) {
  return (
    <div className="scroll">
      <table className="table resources">
        <thead><tr><th>Name</th><th className="wide">Website</th><th className="wide">Added</th><th /></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td><a href={r.url!} target="_blank" rel="noopener noreferrer" onClick={() => opened(r)}><b>{r.title}</b></a><small className="phone">{host(r.url!)}</small>{r.description && <small className="pre">{r.description}</small>}{feet(r)}</td>
              <td className="wide">{host(r.url!)}</td>
              <td className="wide nowrap">{added(r)}</td>
              <td className="end"><span className="row-actions"><a className="btn small" href={r.url!} target="_blank" rel="noopener noreferrer" onClick={() => opened(r)} aria-label={`Open ${r.title} in a new tab`}><Icon name="link" size={18} /><span className="wide">Open</span></a>{change?.(r)}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function AddDialog({ kind, o, d, onClose }: { kind: Kind; o: OfferingOut; d: ResourcesOut; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [url, setUrl] = useState('')
  const [description, setDescription] = useState('')
  const [also, setAlso] = useState<number[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const doc = kind === 'document'
  const add = useSave(
    () => api(`/offerings/${o.id}/resources`, { form: formOf({ title: title.trim(), description: description.trim(), ...(doc ? { file } : { url: url.trim() }), also_in: also.join(',') }) }),
    { again: [o.id, ...also].map((id) => `/offerings/${id}/resources`), done: doc ? 'Document added' : 'Link added', quiet: true, then: onClose },
  )
  function choose(f: File | undefined) {
    if (!f) return
    const allowed = FILE_KINDS.split(',').some((end) => f.name.toLowerCase().endsWith(end))
    const wrong = !allowed ? `${f.name}: this kind of file is not allowed (use PDF, PowerPoint, Word, Excel, text, photos or zip).`
      : f.size > d.max_file_mb * 1024 * 1024 ? `${f.name} is bigger than ${d.max_file_mb} MB.` : null
    setProblem(wrong)
    if (wrong) return
    const plain = (name: string) => name.replace(/\.[^.]+$/, '').slice(0, 200)
    if (!title.trim() || (file && title === plain(file.name))) setTitle(plain(f.name)) // keep a name that was typed
    setFile(f)
  }
  function submit(e: FormEvent) {
    e.preventDefault()
    if (doc && !file) return setProblem('Choose a file first.')
    setProblem(null)
    add.mutate()
  }
  return (
    <Dialog title={doc ? 'Add a document' : 'Add a link'} onClose={() => !add.isPending && onClose()}>
      <form onSubmit={submit}>
        {doc && (
          <div className="attach pick" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); choose(e.dataTransfer.files[0]) }}>
            <div className="spread">
              <span>{file ? <><b>{file.name}</b> <small>{fileSize(file.size)}</small></> : <><b>File</b> <small>PDF, PowerPoint, Word, Excel, photo, text or zip, up to {d.max_file_mb} MB. You can also drop it here.</small></>}</span>
              <FileButton small icon="clip" accept={FILE_KINDS} disabled={add.isPending} onFiles={(f) => choose(f[0])}>{file ? 'Choose another' : 'Choose a file'}</FileButton>
            </div>
          </div>
        )}
        <Input label="Name" required maxLength={200} placeholder={doc ? 'Week 1 slides' : 'Online C compiler'} value={title} onChange={(e) => setTitle(e.target.value)} />
        {!doc && <Input label="Web address" required maxLength={2000} inputMode="url" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} />}
        <Area label="Description (optional)" rows={2} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
        {d.other_classes.length > 0 && (
          <fieldset className="also">
            <legend>Add it to these sections too</legend>
            {d.other_classes.map((c) => <Check key={c.id} label={`Section ${c.section}`} checked={also.includes(c.id)} onChange={(e) => setAlso(e.target.checked ? [...also, c.id] : also.filter((x) => x !== c.id))} />)}
          </fieldset>
        )}
        {(problem ?? add.error) && <Note kind="bad">{problem ?? add.error!.message}</Note>}
        <div className="dialog-actions"><Button disabled={add.isPending} onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={add.isPending}>{add.isPending && doc ? 'Uploading' : 'Add'}</Button></div>
      </form>
    </Dialog>
  )
}
