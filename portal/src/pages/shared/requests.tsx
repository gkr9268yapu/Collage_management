/** The small parts of the pages Requests, for the student and for the admin (Stage 12b). */
import { fullDate } from '../../lib/format'
import type { RequestOut } from '../../lib/types'
import { Tag } from '../../ui/kit'

type Kind = RequestOut['kind']
export const REQUEST: Record<Kind, string> = { leave: 'Leave', section_change: 'Section change', study_break: 'Study break' }
const STATUS: Record<RequestOut['status'], [string, 'warn' | 'good' | 'bad' | 'grey']> = {
  waiting: ['Waiting', 'warn'], with_office: ['Waiting', 'warn'], approved: ['Approved', 'good'], refused: ['Refused', 'bad'], taken_back: ['Taken back', 'grey'],
}
export const RequestStatus = ({ r }: { r: RequestOut }) => <Tag kind={STATUS[r.status][1]}>{STATUS[r.status][0]}</Tag>

/** "4 Jan 2027" or "4 Jan 2027 to 6 Jan 2027" */
export const daysOf = (r: RequestOut) => (r.first_day === r.last_day ? fullDate(r.first_day) : `${fullDate(r.first_day)} to ${fullDate(r.last_day)}`)
export const classesOf = (r: RequestOut) => (r.whole_days ? (r.first_day === r.last_day ? 'The whole day' : 'All classes of these days') : `Only ${r.classes.map((c) => c.subject).join(', ')}`)
