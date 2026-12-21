import WORD from '../../../mobile/test/data/word_apa.html?raw' // the same real Word page the app is tested with
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { APA, apaLine, apaPieces, listNumber, paragraphsOf } from '../rich/model'
import { piecesFromHtml } from '../rich/paste'
import { fromEditor, toEditor } from '../rich/RichEditor'
import { RichView } from '../rich/RichView'

const words = (html: string) => piecesFromHtml(html).map((p) => p.insert).join('')
const text = (p: { runs: { text: string }[] }) => p.runs.map((r) => r.text).join('')

describe('pasting', () => {
  it('a page made with the real Word comes in as in the app', () => {
    const got = paragraphsOf(piecesFromHtml(WORD))
    expect(got.map((p) => p.style)).toEqual([
      { align: 'center', 'line-height': 2 }, { 'line-height': 2, 'first-line': true }, { 'line-height': 2, list: 'bullet' }, { 'line-height': 2, list: 'bullet' },
      { 'line-height': 2, list: 'ordered' }, { 'line-height': 2, list: 'ordered' }, {}, { 'line-height': 2 }, { 'line-height': 2 }, { 'line-height': 2, hanging: true },
    ])
    expect(got[0]!.runs.map((r) => r.style)).toEqual([{ bold: true, font: 'Times New Roman' }])
    expect(got[6]!.runs[0]!.style).toEqual({ font: 'Calibri', size: 11, color: '#FF0000' })
    expect(got[7]!.runs[1]!.style).toEqual({ font: 'Times New Roman', script: 'sub' })
    expect(got[8]!.runs[0]!.style).toEqual({ font: 'Calibri', size: 20, color: '#2F5496' })
  })
  it('from Google Docs', () => {
    expect(piecesFromHtml('<meta charset="utf-8"><b style="font-weight:normal;" id="docs-internal-guid-1"><p dir="ltr" style="line-height:2.4;margin-left:36pt;text-indent:-36pt;"><span style="font-size:11pt;font-family:Arial,sans-serif;font-weight:700;">Bold</span></p><ul><li><p style="line-height:1.2"><span style="font-size:12pt;font-weight:400">One</span></p></li><ul><li><p><span>Two</span></p></li></ul></ul></b>')).toEqual([
      { insert: 'Bold', attributes: { bold: true, size: 11, font: 'Arial' } }, { insert: '\n', attributes: { 'line-height': 2, hanging: true } },
      { insert: 'One' }, { insert: '\n', attributes: { list: 'bullet' } }, { insert: 'Two' }, { insert: '\n', attributes: { list: 'bullet', indent: 1 } },
    ])
  })
  it('one line, tables, and no scripts or bad links', () => {
    expect(piecesFromHtml('<span>just words</span>')).toEqual([{ insert: 'just words' }])
    expect(words('<table><tr><td>a</td><td>b</td></tr><tr><td><p>c</p></td></tr></table>')).toBe('a   b\nc')
    expect(piecesFromHtml('<p>x<img src="y"><script>z</script><a href="javascript:1">w</a></p>')).toEqual([{ insert: 'xw' }])
    expect(words('a<br>b')).toBe('a\nb')
  })
})

describe('APA 7', () => {
  it('title, headings, paragraphs, lists and references', () => {
    const got = paragraphsOf(apaPieces([
      { insert: 'Title', attributes: { font: 'Arial', size: 20, color: '#FF0000' } }, { insert: '\n', attributes: { align: 'center' } },
      { insert: '\nMethods', attributes: { bold: true } }, { insert: '\nSome ' }, { insert: 'words', attributes: { italic: true, size: 9 } },
      { insert: '\nItem' }, { insert: '\n', attributes: { list: 'bullet' } }, { insert: 'References\nSmith, J.\n' },
    ]))
    expect(got.map((p) => [text(p), p.style])).toEqual([
      ['Title', apaLine('title')], ['Methods', apaLine('heading2')], ['Some words', apaLine('body')], ['Item', { list: 'bullet', 'line-height': 2 }], ['References', apaLine('title')], ['Smith, J.', apaLine('reference')],
    ])
    expect(got[0]!.runs[0]!.style).toEqual({ bold: true, font: 'Times New Roman' })
    expect(got[2]!.runs[1]!.style).toEqual({ italic: true, font: 'Times New Roman' })
  })
  it('the Word page keeps its heading and its reference', () => {
    const got = paragraphsOf(apaPieces(piecesFromHtml(WORD)))
    expect(got[0]!.style).toEqual(apaLine('title'))
    expect([text(got[8]!), got[8]!.style]).toEqual(['A Word heading', apaLine('heading2')])
    expect(got[9]!.style).toEqual({ ...APA.reference.line, 'line-height': 2 })
  })
})

it('saving and opening again gives the same settings', () => {
  for (const s of [{ size: 10.5, font: 'Arial', bold: true }, { 'line-height': 2, hanging: true }, { 'line-height': 1.15, 'first-line': true, indent: 2 }]) expect(fromEditor(toEditor(s))).toEqual(s)
  expect(fromEditor({ size: '16px' })).toEqual({})
})
it('numbers lists like Word', () => expect([listNumber(3, 0), listNumber(28, 1), listNumber(9, 2)]).toEqual(['3.', 'ab.', 'ix.']))
it('shows text only as text, and only safe links', () => {
  render(<RichView text="x" format={[{ insert: '<img src=x onerror=alert(1)>', attributes: { link: 'javascript:alert(1)' } }, { insert: ' ok', attributes: { link: 'https://a.org' } }, { insert: '\n' }]} />)
  expect(document.querySelector('img')).toBeNull()
  expect(screen.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['https://a.org'])
})
