/** A small Excel file, made in the browser: the temporary passwords never go back to
 * the server for it. An .xlsx is a zip with a few XML files; here they are stored without compression. */
const xml = (s: string) => s.replace(/[<>&"]/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;' })[c]!)
// eslint-disable-next-line no-control-regex
const clean = (s: string) => xml(s.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, ''))
const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
const MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
const REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const PKG = 'http://schemas.openxmlformats.org/package/2006'

export type Cell = string | number
export interface Sheet { name: string; rows: Cell[][]; widths: number[] }
export const excel = (rows: Cell[][], widths: number[], name = 'Accounts') => book([{ name, rows, widths }])

/** One file with one or more sheets. The first row of each is bold. */
export function book(sheets: Sheet[]): Blob {
  const each = (f: (s: Sheet, no: number) => string) => sheets.map((s, i) => f(s, i + 1)).join('')
  const col = (i: number): string => (i < 26 ? '' : col(Math.floor(i / 26) - 1)) + String.fromCharCode(65 + (i % 26)) // A … Z, AA …
  const cells = (rows: Cell[][]) => rows.map((r, y) => `<row r="${y + 1}">${r.map((v, x) => typeof v === 'number'
    ? `<c r="${col(x)}${y + 1}"${y === 0 ? ' s="1"' : ''}><v>${v}</v></c>`
    : `<c r="${col(x)}${y + 1}" t="inlineStr"${y === 0 ? ' s="1"' : ''}><is><t xml:space="preserve">${clean(v)}</t></is></c>`).join('')}</row>`).join('')
  return new Blob([zip({
    '[Content_Types].xml': `${HEAD}<Types xmlns="${PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>${each((_, n) => `<Override PartName="/xl/worksheets/sheet${n}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`)}<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`,
    '_rels/.rels': `${HEAD}<Relationships xmlns="${PKG}/relationships"><Relationship Id="rId1" Type="${REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    'xl/workbook.xml': `${HEAD}<workbook xmlns="${MAIN}" xmlns:r="${REL}"><sheets>${each((s, n) => `<sheet name="${clean(s.name)}" sheetId="${n}" r:id="rId${n}"/>`)}</sheets></workbook>`,
    'xl/_rels/workbook.xml.rels': `${HEAD}<Relationships xmlns="${PKG}/relationships">${each((_, n) => `<Relationship Id="rId${n}" Type="${REL}/worksheet" Target="worksheets/sheet${n}.xml"/>`)}<Relationship Id="rId${sheets.length + 1}" Type="${REL}/styles" Target="styles.xml"/></Relationships>`,
    'xl/styles.xml': `${HEAD}<styleSheet xmlns="${MAIN}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>`,
    ...Object.fromEntries(sheets.map(({ rows, widths }, i) => [`xl/worksheets/sheet${i + 1}.xml`, `${HEAD}<worksheet xmlns="${MAIN}">${widths.length ? `<cols>${widths.map((w, x) => `<col min="${x + 1}" max="${x + 1}" width="${w}" customWidth="1"/>`).join('')}</cols>` : ''}<sheetData>${cells(rows)}</sheetData></worksheet>`])),
  })], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
}

const TABLE = Array.from({ length: 256 }, (_, n) => {
  let c = n
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
  return c >>> 0
})
function crc32(data: Uint8Array): number {
  let c = 0xffffffff
  for (const b of data) c = TABLE[(c ^ b) & 255]! ^ (c >>> 8)
  return (c ^ 0xffffffff) >>> 0
}

export function zip(files: Record<string, string>): Uint8Array<ArrayBuffer> {
  const enc = new TextEncoder()
  const parts: Uint8Array[] = []
  const directory: Uint8Array[] = []
  let at = 0
  const record = (size: number, fill: (v: DataView) => void) => {
    const bytes = new Uint8Array(size)
    fill(new DataView(bytes.buffer))
    return bytes
  }
  const entries = Object.entries(files)
  for (const [name, content] of entries) {
    const n = enc.encode(name), data = enc.encode(content), crc = crc32(data)
    const shared = (v: DataView, o: number) => {
      v.setUint16(o, 20, true) // version
      v.setUint16(o + 2, 0x0800, true) // names in UTF-8
      v.setUint16(o + 8, 0x21, true) // 1 January 1980
      v.setUint32(o + 10, crc, true)
      v.setUint32(o + 14, data.length, true)
      v.setUint32(o + 18, data.length, true)
      v.setUint16(o + 22, n.length, true)
    }
    parts.push(record(30, (v) => { v.setUint32(0, 0x04034b50, true); shared(v, 4) }), n, data)
    const start = at
    directory.push(record(46, (v) => { v.setUint32(0, 0x02014b50, true); v.setUint16(4, 20, true); shared(v, 6); v.setUint32(42, start, true) }), n)
    at += 30 + n.length + data.length
  }
  const size = directory.reduce((s, d) => s + d.length, 0)
  const end = record(22, (v) => {
    v.setUint32(0, 0x06054b50, true)
    v.setUint16(8, entries.length, true)
    v.setUint16(10, entries.length, true)
    v.setUint32(12, size, true)
    v.setUint32(16, at, true)
  })
  const all = [...parts, ...directory, end]
  const out = new Uint8Array(all.reduce((s, p) => s + p.length, 0))
  let o = 0
  for (const p of all) { out.set(p, o); o += p.length }
  return out
}
