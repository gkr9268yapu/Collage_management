/** A QR code as one drawing. Always dark on white, also in dark mode: cameras need that. */
import qrcode from 'qrcode-generator'
import { useMemo } from 'react'

export function Qr({ text, label }: { text: string; label: string }) {
  const { path, size } = useMemo(() => {
    const q = qrcode(0, 'M')
    q.addData(text)
    q.make()
    const n = q.getModuleCount()
    let d = ''
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x)) d += `M${x} ${y}h1v1h-1z`
    return { path: d, size: n }
  }, [text])
  return (
    <svg className="qr" role="img" aria-label={label} viewBox={`-3 -3 ${size + 6} ${size + 6}`} shapeRendering="crispEdges">
      <rect x="-3" y="-3" width={size + 6} height={size + 6} fill="#fff" /><path d={path} fill="#000" />
    </svg>
  )
}
