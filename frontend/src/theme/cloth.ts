import type { Theme } from './themes'
import { rgbOf } from './themes'

/**
 * Silk, lying in soft folds with light on it. A small shader paints it: a height for every point,
 * the slope from that, and the light from the slope.
 */
const PAINT = `precision highp float;
uniform vec2 size; uniform float time; uniform vec3 deep, own, light, second; uniform float dark, calm;
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6. - 15.) + 10.);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y);
}
float height(vec2 p) {
  vec2 q = p + .6 * vec2(noise(p * .85 + vec2(time * .03, 3.)), noise(p * .85 + vec2(9., time * .025)));
  float along = q.x * .8 + q.y * 1.3;
  float fold = sin(along * 3.4 + 2.8 * noise(q * .8 + 4.));
  // A crease is where the slope turns at once instead of slowly.
  float crease = 1. - sqrt(.012 + pow(sin(along * 2.6 - q.x * .9 + 3.6 * noise(q * .95 + 11.)), 2.));
  float ply = sin(along * 9. - q.x * 2.4 + 4. * noise(q * 1.3 + 21.));
  return fold * .5 + crease * .62 + ply * .085;
}
void main() {
  vec2 uv = gl_FragCoord.xy / size;
  vec2 p = (gl_FragCoord.xy - .5 * size) / min(size.x * .62, size.y) * 1.3 + vec2(2.3, 1.7);
  float e = .008, h = height(p);
  vec3 n = normalize(vec3(h - height(p + vec2(e, 0)), h - height(p + vec2(0, e)), e * 2.6));
  float lit = dot(n, normalize(vec3(-.45, .62, .62)));
  float sheen = pow(max(dot(n, normalize(vec3(-.22, .52, .82))), 0.), 11.);
  float woven = smoothstep(.36, .82, noise(p * .7 + vec2(1.5, time * .02)) + .3 * (uv.x - .5));
  vec3 base = mix(own, second, woven);
  vec3 c = mix(deep, base, smoothstep(-.45, .8, lit));
  c = mix(c, light, sheen * mix(.8, .62, dark) * (1. - .3 * woven));
  c = mix(c, mix(deep, second, .6), pow(1. - n.z, 3.) * .35);
  // Quieter behind the words and the bar at the top, so they can be read. On a narrow window that's all the way across.
  vec2 off = (uv - vec2(.5, .7)) * vec2(1.7 * clamp(size.x / size.y, .3, 1.), 2.6);
  float quiet = max(exp(-dot(off, off) * 2.2), smoothstep(.84, .97, uv.y) * mix(.6, .85, dark));
  c = mix(c, mix(mix(own, light, .62), mix(deep, own, .28), dark), quiet * calm);
  c += (hash(gl_FragCoord.xy + fract(time)) - .5) / 128.;
  gl_FragColor = vec4(c, 1.);
}`

interface Loom {
  canvas: HTMLCanvasElement
  gl: WebGLRenderingContext
  at: (name: string) => WebGLUniformLocation | null
}

let loom: Loom | null | undefined

/** One for the whole app: browsers only allow a few. Null where there's no WebGL. */
function theLoom(): Loom | null {
  if (loom !== undefined) return loom
  const canvas = document.createElement('canvas')
  const gl = canvas.getContext('webgl', { antialias: false, preserveDrawingBuffer: true, powerPreference: 'low-power' })
  const program = gl?.createProgram()
  if (!gl || !program) return (loom = null)
  const sources: [number, string][] = [
    [gl.VERTEX_SHADER, 'attribute vec2 a; void main() { gl_Position = vec4(a, 0, 1); }'],
    [gl.FRAGMENT_SHADER, PAINT],
  ]
  for (const [kind, source] of sources) {
    const shader = gl.createShader(kind)
    if (!shader) return (loom = null)
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return (loom = null)
  gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  const a = gl.getAttribLocation(program, 'a')
  gl.enableVertexAttribArray(a)
  gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0)
  canvas.addEventListener('webglcontextlost', () => (loom = undefined))
  return (loom = { canvas, gl, at: (name) => gl.getUniformLocation(program, name) })
}

/** Paints a theme's cloth on a canvas, at the canvas's own size. False when it can't. */
export function drape(on: HTMLCanvasElement, theme: Theme, time = 0, calm = 0): boolean {
  const made = theLoom()
  const flat = on.getContext('2d')
  if (!made || !flat || !on.width || !on.height) return false
  const { canvas, gl, at } = made
  if (canvas.width !== on.width || canvas.height !== on.height) {
    canvas.width = on.width
    canvas.height = on.height
  }
  gl.viewport(0, 0, canvas.width, canvas.height)
  gl.uniform2f(at('size'), canvas.width, canvas.height)
  gl.uniform1f(at('time'), time)
  gl.uniform1f(at('dark'), theme.dark ? 1 : 0)
  gl.uniform1f(at('calm'), calm)
  ;(['deep', 'own', 'light', 'second'] as const).forEach((name, i) => gl.uniform3fv(at(name), rgbOf(theme.silk[i])))
  gl.drawArrays(gl.TRIANGLES, 0, 3)
  flat.drawImage(canvas, 0, 0)
  return true
}
