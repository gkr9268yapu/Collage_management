import { useEffect, useState } from 'react'
import { blob, saveBlob, type ApiError } from '../lib/api'
import { fileSize, many } from '../lib/format'
import type { FileOut } from '../lib/types'
import { useToast } from './feedback'
import { Icon } from './icons'
import { Button, Dialog, useBlobUrl } from './kit'

export const FILE_KINDS = '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt,.jpg,.jpeg,.png,.heic,.zip'
export const MAX_BYTES = 10 * 1024 * 1024
export const canShow = (type: string) => type === 'application/pdf' || type === 'text/plain' || ['image/jpeg', 'image/png'].includes(type)

/** PDFs, photos and text open here; other files (Word, Excel...) are downloaded. `at`: where the file is, for files with rules of their own. */
export function useFileViewer(at = (f: FileOut) => `/files/${f.id}`) {
  const [open, setOpen] = useState<FileOut | null>(null)
  const toast = useToast()
  const show = (f: FileOut) =>
    canShow(f.mime_type)
      ? setOpen(f)
      : void blob(at(f)).then((r) => saveBlob(r.blob, f.name)).catch((e: ApiError) => toast(e.message, 'bad'))
  return { show, viewer: open && <Viewer file={open} path={at(open)} onClose={() => setOpen(null)} /> }
}

function Viewer({ file, path, onClose }: { file: FileOut; path: string; onClose: () => void }) {
  const { url, data, error } = useBlobUrl(path)
  const [text, setText] = useState<string | null>(null)
  useEffect(() => {
    if (data && file.mime_type === 'text/plain') void data.text().then(setText)
  }, [data, file.mime_type])
  return (
    <Dialog title={file.name} onClose={onClose} wide>
      <div className="viewer">
        {error ? <p>{error.message}</p>
          : !url ? <span className="spin" />
          : file.mime_type === 'application/pdf' ? <iframe src={url} title={file.name} />
          : file.mime_type === 'text/plain' ? <pre>{text}</pre>
          : <img src={url} alt={file.name} />}
      </div>
      <div className="dialog-actions">
        <Button icon="save" disabled={!data} onClick={() => saveBlob(data!, file.name)}>Download</Button>
      </div>
    </Dialog>
  )
}

const KIND_NAMES: Record<string, string> = { pdf: 'PDF', doc: 'Word', docx: 'Word', xls: 'Excel', xlsx: 'Excel', ppt: 'PowerPoint', pptx: 'PowerPoint', txt: 'Text', zip: 'ZIP' }

/** A document in a message: the top of its first page (only a PDF has one), its kind, pages and size. */
export function DocCard({ file }: { file: FileOut }) {
  const { show, viewer } = useFileViewer()
  const pdf = file.mime_type === 'application/pdf'
  const { url, pages, error } = useBlobUrl(pdf ? `/files/${file.id}/preview` : null)
  const kind = KIND_NAMES[file.name.split('.').pop()!.toLowerCase()] ?? 'Photo'
  const act = canShow(file.mime_type) ? 'Open' : 'Download'
  const facts = [kind, pages ? many(pages, 'page') : '', fileSize(file.size_bytes)].filter(Boolean).join(', ')
  return (
    <>
      <button type="button" className="doc-card" aria-label={`${act} ${file.name}, ${facts}`} onClick={() => show(file)}>
        {/* the place is kept while the picture loads, so the messages don't jump */}
        {pdf && !error && <span className="doc-page">{url && <img src={url} alt="" />}</span>}
        <span className="doc-foot">
          <Icon name="doc" size={24} />
          <span>
            <b>{file.name}</b>
            <small>{facts}</small>
          </span>
          <span className="doc-do">{act === 'Download' && <Icon name="save" size={16} />}{act}</span>
        </span>
      </button>
      {viewer}
    </>
  )
}

/** A photo in a message. */
export function ChatPhoto({ file }: { file: FileOut }) {
  const { url } = useBlobUrl(`/files/${file.id}`)
  return url ? <img className="chat-photo" src={url} alt={file.name} /> : null
}

/** Addresses in a message become links. */
export function Linked({ text }: { text: string }) {
  return text.split(/(https?:\/\/[^\s<>"]+)/g).map((part, i) => (i % 2 ? <a key={i} href={part} target="_blank" rel="noopener noreferrer">{part}</a> : part))
}

export function FileList({ files, onRemove }: { files: FileOut[]; onRemove?: (f: FileOut) => void }) {
  const { show, viewer } = useFileViewer()
  if (!files.length) return null
  return (
    <ul className="files">
      {files.map((f) => (
        <li key={f.id}>
          <button type="button" className="file" onClick={() => show(f)}>
            <Icon name="doc" size={18} />
            <span>{f.name}</span>
            <small>{fileSize(f.size_bytes)}</small>
          </button>
          {onRemove && <Button small kind="quiet" onClick={() => onRemove(f)}>Remove</Button>}
        </li>
      ))}
      {viewer}
    </ul>
  )
}
