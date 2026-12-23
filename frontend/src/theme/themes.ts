/**
 * A theme is a cloth: a tint for the app, a colour for the main buttons, and silk for the front page.
 * Every other colour is worked out from those here, so a new theme is one line and always readable.
 */
export interface Theme {
  id: string
  name: string
  dark: boolean
  /** Hue and strength of the tint in greys and surfaces. */
  tint: [hue: number, strength: number]
  /** Hue and strength of the main buttons. Never the red that is you or the blue that is the agent. */
  act: [hue: number, strength: number]
  /** The cloth: in the folds, its own colour, where light falls, and the second colour woven through it. */
  silk: [deep: string, own: string, light: string, second: string]
}

export const THEMES: Theme[] = [
  { id: 'daybreak', name: 'Daybreak', dark: false, tint: [50, 0.5], act: [350, 0.09], silk: ['#e58a78', '#f9c3a6', '#fff1dd', '#c9a8ea'] },
  { id: 'nightfall', name: 'Nightfall', dark: true, tint: [285, 0.9], act: [75, 0.11], silk: ['#0b0a24', '#3a2a7c', '#f0a58c', '#1f6f9c'] },
  { id: 'capulana', name: 'Capulana', dark: false, tint: [85, 0.8], act: [150, 0.08], silk: ['#d9591f', '#f6a823', '#ffe9a8', '#e8445a'] },
  { id: 'lagoon', name: 'Lagoon', dark: false, tint: [195, 0.8], act: [195, 0.07], silk: ['#1f93a0', '#7fd6cf', '#f4fbe6', '#5fb2ea'] },
  { id: 'orchard', name: 'Orchard', dark: false, tint: [130, 0.7], act: [145, 0.09], silk: ['#5d9c4a', '#b9d977', '#fbf8cf', '#f3b562'] },
  { id: 'orchid', name: 'Orchid', dark: false, tint: [335, 0.8], act: [330, 0.12], silk: ['#c64b9b', '#f3a6cf', '#fff0f4', '#a48bf0'] },
  { id: 'linen', name: 'Linen', dark: false, tint: [80, 0.6], act: [70, 0.05], silk: ['#b8a58c', '#ded2bf', '#fbf7ee', '#c5cbb9'] },
  { id: 'frost', name: 'Frost', dark: false, tint: [240, 0.7], act: [215, 0.06], silk: ['#7f9fc6', '#c3d6ea', '#fbfdff', '#c7bfe8'] },
  { id: 'paper', name: 'Paper', dark: false, tint: [0, 0], act: [0, 0], silk: ['#a9a9ab', '#dcdcdd', '#ffffff', '#c6c6c9'] },
  { id: 'aurora', name: 'Aurora', dark: true, tint: [175, 0.8], act: [160, 0.13], silk: ['#04151c', '#0d5a58', '#a6f3c4', '#5b4bc4'] },
  { id: 'ember', name: 'Ember', dark: true, tint: [35, 0.8], act: [60, 0.13], silk: ['#1c0708', '#7c1f1c', '#ffb066', '#6a1f52'] },
  { id: 'moss', name: 'Moss', dark: true, tint: [140, 0.7], act: [120, 0.12], silk: ['#08140c', '#2c5a34', '#dbe88f', '#1c6660'] },
  { id: 'deep-sea', name: 'Deep sea', dark: true, tint: [225, 0.9], act: [195, 0.1], silk: ['#03101f', '#0f4a78', '#8fe3ea', '#28309a'] },
  { id: 'fig', name: 'Fig', dark: true, tint: [330, 0.8], act: [345, 0.1], silk: ['#170716', '#5e1d55', '#f7a3b4', '#33277e'] },
  { id: 'copper', name: 'Copper', dark: true, tint: [60, 0.6], act: [70, 0.1], silk: ['#120d0a', '#5f3a24', '#f6c799', '#24505a'] },
  { id: 'ink', name: 'Ink', dark: true, tint: [0, 0], act: [0, 0], silk: ['#050505', '#2b2b2b', '#e2e2e2', '#474747'] },
]

export const themeOf = (id: string | null | undefined): Theme | undefined => THEMES.find((t) => t.id === id)

export type Rgb = [number, number, number]

export const rgbOf = (hex: string): Rgb => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as Rgb
const hexOf = (c: number[]): string => '#' + c.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, '0')).join('')

/** Lightness, strength and hue, as the eye sees them. Weaker when a screen can't show it that strong. */
export function colour(light: number, strength: number, hue: number): string {
  const a = Math.cos((hue * Math.PI) / 180)
  const b = Math.sin((hue * Math.PI) / 180)
  for (let c = strength; ; c -= 0.004) {
    const k = Math.max(0, c)
    const l = (light + 0.3963377774 * k * a + 0.2158037573 * k * b) ** 3
    const m = (light - 0.1055613458 * k * a - 0.0638541728 * k * b) ** 3
    const s = (light - 0.0894841775 * k * a - 1.291485548 * k * b) ** 3
    const linear = [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ]
    if (k === 0 || linear.every((v) => v >= -0.0005 && v <= 1.0005))
      return hexOf(linear.map((v) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055)))
  }
}

export function contrast(one: string, other: string): number {
  const [a, b] = [one, other].map((hex) => {
    const [r, g, bl] = rgbOf(hex).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl + 0.05
  })
  return a > b ? a / b : b / a
}

export function tokensOf({ dark, tint: [hue, much], act: [actHue, actStrength], silk }: Theme): Record<string, string> {
  const grey = (light: number, strength: number) => colour(light, strength * much, hue)
  const [deep, own, light, second] = silk
  // Without WebGL the front page is plain cloth.
  const shared = { '--silk-flat': dark ? `linear-gradient(120deg, ${deep}, ${own})` : `linear-gradient(120deg, ${own}, ${light} 45%, ${second})` }
  // Red is you and blue is the agent in every theme. Only how light they are changes.
  if (dark)
    return {
      ...shared,
      '--bg-app': grey(0.19, 0.02),
      '--bg-surface': grey(0.225, 0.022),
      '--bg-subtle': grey(0.275, 0.026),
      '--bg-canvas': grey(0.155, 0.018),
      '--border': grey(0.34, 0.026),
      '--border-strong': grey(0.47, 0.03),
      '--text': grey(0.945, 0.008),
      '--text-secondary': grey(0.8, 0.018),
      '--text-muted': grey(0.7, 0.02),
      '--text-inverse': grey(0.18, 0.02),
      '--primary': colour(0.86, actStrength, actHue),
      '--primary-hover': colour(0.93, actStrength * 0.6, actHue),
      '--you': '#ff8087',
      '--you-soft': '#40222a',
      '--agent': '#8fabff',
      '--agent-soft': '#222d52',
      '--good': '#5cc796',
      '--warn': '#e7b04d',
      '--bad': '#ff8087',
      '--shadow-pop': '0 0 0 1px var(--border), 0 16px 40px rgb(0 0 0 / 0.5)',
      '--shadow-sheet': '0 6px 24px rgb(0 0 0 / 0.4)',
      '--veil': 'rgb(5 6 10 / 0.66)',
      '--on-silk': '#ffffff',
      '--silk-pill': 'rgb(12 10 20 / 0.42)',
    }
  return {
    ...shared,
    '--bg-app': grey(0.988, 0.006),
    '--bg-surface': '#ffffff',
    '--bg-subtle': grey(0.96, 0.012),
    '--bg-canvas': grey(0.932, 0.018),
    '--border': grey(0.885, 0.018),
    '--border-strong': grey(0.78, 0.024),
    '--text': grey(0.225, 0.02),
    '--text-secondary': grey(0.42, 0.025),
    '--text-muted': grey(0.505, 0.025),
    '--text-inverse': '#ffffff',
    '--primary': colour(0.34, actStrength, actHue),
    '--primary-hover': colour(0.27, actStrength, actHue),
    '--you': '#b4232f',
    '--you-soft': '#fbe7e7',
    '--agent': '#1f49d6',
    '--agent-soft': '#e5ebfd',
    '--good': '#17734a',
    '--warn': '#8a5300',
    '--bad': '#b4232f',
    '--shadow-pop': '0 1px 2px rgb(20 20 40 / 0.08), 0 12px 32px rgb(20 20 40 / 0.16)',
    '--shadow-sheet': '0 1px 2px rgb(20 20 40 / 0.12), 0 6px 18px rgb(20 20 40 / 0.08)',
    '--veil': 'rgb(20 18 34 / 0.5)',
    '--on-silk': grey(0.225, 0.02),
    '--silk-pill': 'rgb(255 255 255 / 0.55)',
  }
}

const KEPT = 'openstitch-theme'

export function firstTheme(): string {
  const kept = localStorage.getItem(KEPT)
  const known = kept === 'light' ? 'daybreak' : kept === 'dark' ? 'nightfall' : kept
  if (known && themeOf(known)) return known
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'nightfall' : 'daybreak'
}

/** Puts a theme on the whole page. */
export function wear(id: string, keep = false): void {
  const theme = themeOf(id) ?? THEMES[0]
  const tokens = tokensOf(theme)
  const root = document.documentElement
  root.dataset.theme = theme.id
  root.style.colorScheme = theme.dark ? 'dark' : 'light'
  for (const [name, value] of Object.entries(tokens)) root.style.setProperty(name, value)
  root.style.background = tokens['--bg-app']
  // index.html reads this before anything else has loaded, so there's no flash of another colour.
  localStorage.setItem('openstitch-ground', tokens['--bg-app'])
  if (keep) localStorage.setItem(KEPT, theme.id)
}
