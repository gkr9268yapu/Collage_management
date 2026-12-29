/** One scale for all sizes of the website. The style files are written in px, as they look on a phone; the build turns them into
 * rem, and `html { font-size }` in styles.css says how large 16 of them are on each screen. So the whole website gets smaller or
 * larger in one place. Lines of 1 or 2 px stay sharp. The paper of an answer keeps the sizes of Word (it uses --paper). */
import type { Plugin } from 'postcss'

const SMALLEST = 12 // px: no letter gets smaller than this
const rem = (text: string) => text.replace(/(?<![\w.#-])(-?)(\d*\.?\d+)px/g, (all, minus: string, n: string) => (Number(n) <= 2 ? all : `${minus}${+(Number(n) / 16).toFixed(4)}rem`))

export const oneScale = (): Plugin => ({
  postcssPlugin: 'one-scale',
  Once(root) {
    if (root.source?.input.file?.includes('node_modules')) return
    root.walkAtRules('container', (rule) => { rule.params = rem(rule.params) })
    root.walkDecls((d) => {
      const selector = d.parent?.type === 'rule' ? (d.parent as unknown as { selector: string }).selector : ''
      if (selector === 'html' || /\.answer|\.ql-/.test(selector) || d.value.includes('url(') || !d.value.includes('px')) return
      const px = /^([\d.]+)px$/.exec(d.value)
      d.value = d.prop === 'font-size' ? `max(${Math.min(SMALLEST, px ? Number(px[1]) : SMALLEST)}px, ${rem(d.value)})` : rem(d.value)
    })
  },
})
