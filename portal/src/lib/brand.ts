/** The college's name, colour and pictures (colleges/<code>/college.json on the server). */
import { createContext, useContext } from 'react'

export interface Brand {
  name: string
  short_name: string
  full_name: string
  color: string
  motto: string | null
  tagline: string | null
  logo: string | null
  logo_light: string | null
  photo: string | null
}

export const NEUTRAL: Brand = {
  name: 'College portal', short_name: 'College', full_name: 'College portal', color: '#1F3A6E',
  motto: null, tagline: null, logo: null, logo_light: null, photo: null,
}

export const BrandContext = createContext<Brand>(NEUTRAL)
export const useBrand = () => useContext(BrandContext)

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
const hexOf = (c: number[]) => `#${c.map((x) => Math.round(x).toString(16).padStart(2, '0')).join('')}`

/** How well white text can be read on a colour (WCAG; 4.5 is the usual minimum). */
export function contrastWithWhite(hex: string): number {
  const [r, g, b] = rgb(hex).map((x) => {
    const v = x / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  return 1.05 / (0.2126 * r! + 0.7152 * g! + 0.0722 * b! + 0.05)
}

/** A college may have a light colour (yellow, sky blue). White text must stay readable, so it is made darker. */
export function readable(hex: string): string {
  let c = /^#[0-9a-f]{6}$/i.test(hex) ? hex : NEUTRAL.color
  for (let i = 0; i < 40 && contrastWithWhite(c) < 5.5; i++) c = hexOf(rgb(c).map((x) => x * 0.94))
  return c
}

export async function loadBrand(): Promise<Brand> {
  let brand = NEUTRAL
  try {
    const r = await fetch('/portal/brand.json')
    if (r.ok) brand = { ...NEUTRAL, ...(await r.json()) }
  } catch {
    /* the login page shows the connection problem */
  }
  document.documentElement.style.setProperty('--c', readable(brand.color))
  document.title = `${brand.short_name} portal`
  if (brand.logo) {
    document.head.append(Object.assign(document.createElement('link'), { rel: 'icon', href: brand.logo }))
  }
  return brand
}
