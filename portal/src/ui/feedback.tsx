import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react'
import { Button, Dialog } from './kit'

type Toast = (text: string, kind?: 'good' | 'bad') => void
interface Question {
  title: string
  text?: ReactNode
  yes: string
  danger?: boolean
}

const ToastContext = createContext<Toast>(() => {})
const ConfirmContext = createContext<(q: Question) => Promise<boolean>>(async () => false)
/** A short message at the bottom of the screen: toast('Saved'), toast('...', 'bad'). */
export const useToast = () => useContext(ToastContext)
/** Asks before something important: if (await confirm({title, text, yes: 'Delete'})) ... */
export const useConfirm = () => useContext(ConfirmContext)

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: number; text: string; bad: boolean }[]>([])
  const [question, setQuestion] = useState<(Question & { answer: (yes: boolean) => void }) | null>(null)
  const next = useRef(1)

  const toast = useCallback<Toast>((text, kind) => {
    const id = next.current++
    setToasts((all) => [...all.slice(-2), { id, text, bad: kind === 'bad' }])
    setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), kind === 'bad' ? 7000 : 3500)
  }, [])
  const confirm = useCallback(
    (q: Question) => new Promise<boolean>((resolve) => setQuestion({ ...q, answer: (yes) => (setQuestion(null), resolve(yes)) })),
    [],
  )

  return (
    <ToastContext.Provider value={toast}>
      <ConfirmContext.Provider value={confirm}>
        {children}
        {question && (
          <Dialog title={question.title} onClose={() => question.answer(false)} narrow>
            {question.text && <div className="ask">{question.text}</div>}
            <div className="dialog-actions">
              <Button onClick={() => question.answer(false)}>Cancel</Button>
              <Button kind={question.danger ? 'danger' : 'main'} onClick={() => question.answer(true)}>
                {question.yes}
              </Button>
            </div>
          </Dialog>
        )}
        <div className="toasts" role="status">
          {toasts.map((t) => (
            <div key={t.id} className={t.bad ? 'toast bad' : 'toast'}>
              {t.text}
            </div>
          ))}
        </div>
      </ConfirmContext.Provider>
    </ToastContext.Provider>
  )
}
