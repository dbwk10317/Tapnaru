import { CORNER, KINDS, SUN, type Look } from './look.ts';
import type { LightMap } from './map.ts';

/** 한 몸에 들어가는 수: 네모 4, 모양 4, 채움 4, 닿은 자리 4, 잘리는 네모 4 */
export const STRIDE = 20;
export const RAMP = 256;
/** 한꺼번에 비칠 수 있는 색의 수. 물결 셋이 서로 뒤쫓을 수 있다. */
export const ROWS = 4;
const row = (back: number) => ((ROWS - back - .5) / ROWS).toFixed(3);

// 자리는 highp, 빛과 색은 mediump로 셈한다. 태블릿의 칩은 반정밀도에서 훨씬 빠르다.
const common = `#version 300 es
precision mediump float;
precision mediump sampler2D;
uniform sampler2D uMap, uRamp;
uniform highp vec4 uView;   // 화면 픽셀을 지도의 0~1로: 배율, 옮김
uniform vec4 uTone;         // 어두운 끝, 너비, 굽음, 사다리의 끝
uniform highp vec4 uFlow;   // 색이 바뀌는 정도, 물결의 너비, 화면 크기의 역수
uniform vec3 uSky[3];       // 왼쪽 위, 오른쪽 위, 아래에서 유리에 비치는 테마의 색
uniform float uWash;
uniform highp vec2 uPast;   // 다 바뀌기 전에 또 바뀌었을 때, 앞서 간 두 물결이 바꾼 정도. 1이면 없다

// 3차 B-스플라인. 지도를 두 배로 늘려도 격자가 비치지 않는다. 선형 표본 네 번으로 열여섯 점을 읽는다.
float cubic(highp vec2 at, float lod) {
  highp vec2 size = vec2(textureSize(uMap, int(lod))), p = at * size - .5, i = floor(p);
  vec2 f = p - i, r = 1. - f, a = r * r * r / 6., d = f * f * f / 6., b = 2. / 3. - f * f * (1. - .5 * f), c = 1. - a - b - d;
  vec2 g = a + b, k = c + d;
  highp vec2 u = (i - .5 + b / g) / size, v = (i + 1.5 + d / k) / size;
  return g.y * (g.x * textureLod(uMap, u, lod).r + k.x * textureLod(uMap, vec2(v.x, u.y), lod).r)
       + k.y * (g.x * textureLod(uMap, vec2(u.x, v.y), lod).r + k.x * textureLod(uMap, v, lod).r);
}
float room(highp vec2 at, float blur) {
  highp vec2 uv = at * uView.xy + uView.zw;
  float low = floor(blur), rest = blur - low, v = cubic(uv, low);
  if (rest > .01) v = mix(v, cubic(uv, low + 1.), rest);
  // 무늬가 서로 다른 키를 가로질러 묶지 않도록 왼쪽 위의 넓은 빛을 우선한다.
  highp vec2 delta = uv - vec2(.14, .02);
  v = mix(v, .15 + .85 * max(0., 1. - dot(delta, delta) * 1.55), .55);
  return uTone.x + uTone.y * pow(clamp(v, 0., 1.), uTone.z);
}
float wave(highp float gone, float way) { return smoothstep(0., 1., (gone * (1. + uFlow.y) - way) / uFlow.y); }
vec3 tint(float g, highp vec2 at) {
  highp float u = clamp(g * uTone.w, 0., 1.) * ${(1 - 1 / RAMP).toFixed(6)} + ${(.5 / RAMP).toFixed(6)};
  vec3 c = textureLod(uRamp, vec2(u, ${row(0)}), 0.).rgb;
  if (uFlow.x < 1.) {
    float way = dot(at * uFlow.zw, vec2(.62, .38));
    vec3 under = textureLod(uRamp, vec2(u, ${row(1)}), 0.).rgb;
    if (uPast.x < 1.) {
      vec3 first = textureLod(uRamp, vec2(u, ${row(2)}), 0.).rgb;
      if (uPast.y < 1.) first = mix(textureLod(uRamp, vec2(u, ${row(3)}), 0.).rgb, first, wave(uPast.y, way));
      under = mix(first, under, wave(uPast.x, way));
    }
    c = mix(under, c, wave(uFlow.x, way));
  }
  // 같은 빛이 배경과 굴절된 유리를 함께 통과한다. 움직임이 멈추면 다시 그리지 않는다.
  if (uWash > .0) {
    vec2 p = clamp(at * uFlow.zw, 0., 1.);
    float x = p.x + (p.y - .5) * .24;
    float bend = p.y + .39 * p.x + .22 * (1. - 4. * (x - .5) * (x - .5));
    vec3 sky = mix(uSky[0], uSky[1], smoothstep(.02, .88, x));
    sky = mix(sky, uSky[2], smoothstep(.62, 1.48, bend));
    float veil = 1. - .52 * smoothstep(.02, .42, abs(bend - .78));
    // 어두운 유리는 재질의 명암을 지키고 색만 더한다. 불투명하게 덮으면 가장자리가 사라진다.
    if (uTone.x < .3) sky += (c - .17) * .95;
    c = mix(c, sky, uWash * veil * (1. - smoothstep(.64, 1.16, g)));
  }
  return c;
}
// 넓고 옅은 빛에서 띠가 보이지 않게 한 단계 안에서 흩는다. 시간과 무관해 멈춘 화면은 멈춰 있다.
float grain(highp vec2 at) { return (fract(52.9829189 * fract(dot(floor(at), vec2(.06711056, .00583715)))) - .5) / 255.; }
`;

const wallVertex = `#version 300 es
uniform highp vec4 uFlow;
out highp vec2 vAt;
void main() {
  vec2 c = vec2(gl_VertexID == 1 ? 2. : 0., gl_VertexID == 2 ? 2. : 0.);
  vAt = c / uFlow.zw;
  gl_Position = vec4(c * vec2(2, -2) + vec2(-1, 1), 0, 1);
}`;
const wallFragment = `${common}
in highp vec2 vAt;
out vec4 paint;
void main() { paint = vec4(tint(room(vAt, 0.), vAt) + grain(vAt), 1); }`;

const bodyVertex = `#version 300 es
precision highp float;
layout(location = 0) in vec4 aRect;
layout(location = 1) in vec4 aForm;    // 반지름, 종류, 맺힌 정도, 눌림
layout(location = 2) in vec4 aFill;    // 충전, 우윳빛, 높이, 켜짐
layout(location = 3) in vec4 aTouch;   // 가운데에서 닿은 자리까지, 번짐, 그늘이 번질 자리
layout(location = 4) in vec4 aClip;
uniform highp vec4 uFlow;
out highp vec2 vAt, vP;
flat out highp vec4 fBox, fForm, fFill, fTouch, fClip;
void main() {
  vec2 c = vec2(gl_VertexID & 1, gl_VertexID >> 1);
  vAt = aRect.xy - aTouch.w + c * (aRect.zw + 2. * aTouch.w);
  vP = vAt - aRect.xy - aRect.zw * .5;
  fBox = vec4(aRect.zw * .5, aForm.x, 0); fForm = aForm; fFill = aFill; fTouch = aTouch; fClip = aClip;
  gl_Position = vec4(vAt * uFlow.zw * vec2(2, -2) + vec2(-1, 1), 0, 1);
}`;
const bodyFragment = `${common}
in highp vec2 vAt, vP;
flat in highp vec4 fBox, fForm, fFill, fTouch, fClip;
uniform vec4 uGlass[${KINDS.length * 4}];
uniform vec4 uPress;    // 번지는 빛, 판 전체의 빛, 우윳빛이 어두워지는 비율, 충전의 빛
uniform vec4 uMilky;    // 진하기 위, 아래, 충전 때 기호 색의 비율, 빈 막대의 빛
uniform vec3 uMilk, uPill, uLive, uInk;
out vec4 paint;
const vec2 SUN = vec2(${normal(SUN).map(n => n.toFixed(6)).join(', ')});
const float N = ${CORNER.toFixed(2)};
void main() {
  int kind = int(fForm.y + .5) * 4;
  vec4 k = uGlass[kind], m = uGlass[kind + 1], e = uGlass[kind + 2], o = uGlass[kind + 3];
  highp vec2 body = fBox.xy, q = abs(vP) - body + fBox.z;
  highp float r = fBox.z, d;
  vec2 n;
  float on = fForm.z, press = fForm.w;
  if (q.x > 0. && q.y > 0.) {
    // 모서리는 초타원이다. 거리는 기울기로 나눠 어림한다.
    highp vec2 u = max(q / r, 1e-4), w = pow(u, vec2(N - 1.));
    highp float len = pow(dot(w, u), 1. / N), slope = length(w);
    n = w / slope;
    d = (1. - len) * r * pow(len, N - 1.) / slope;
  } else if (q.x > q.y) { n = vec2(1, 0); d = r - q.x; }
  else { n = vec2(0, 1); d = r - q.y; }
  n *= sign(vP);
  float cover = clamp(d + .5, 0., 1.), shade = 0.;
  if (d < .5 && o.x > 0.) shade = exp(-pow(max(-d, 0.) / o.y, o.w)) * o.x * on;
  if (cover <= 0. && shade < .003) discard;

  float f = dot(n, SUN) * (kind == 0 ? -1. : 1.), near = max(f, 0.), far = max(-f, 0.);
  highp float t = clamp(1. - d / k.x, 0., 1.), bent = k.y * on * (1. - sqrt(1. - t * t));
  highp vec2 from = vAt - n * bent - vP * k.z * on;
  float g = room(from, k.w * on);
  g = mix(g, g * m.x + m.y, on);
  float lid = o.z * .86;
  if (g > lid) g = mix(g, lid + (o.z - lid) * (1. - exp((lid - g) / (o.z - lid))), on);
  g += on * m.z * exp(-min(max(d, 0.) / m.w, 9.)) * (.55 + .45 * near + .25 * far);
  float rim = clamp(1. - abs(d - e.x * .5) / (e.x * .5 + .35), 0., 1.);
  g += on * rim * (e.y + e.z * near * sqrt(near) + e.w * far * far);

  highp vec2 away = (vP - fTouch.xy) / fTouch.z;
  float glow = press * exp(-min(dot(away, away), 9.));
  highp float up = (vP.y + body.y) / (2. * body.y);                          // 위 0, 아래 1
  highp float rise = (up - 1. + fFill.x) * 2. * body.y;
  float poured = smoothstep(0., 1., rise / 9. + .5) * step(1e-4, fFill.x);   // 길게 누르는 동안 아래에서 찬다
  float filled = kind == 12 ? clamp((fFill.z - (vP.x + body.x) / (2. * body.x)) * 2. * body.x + .5, 0., 1.) : 0.;
  g += on * (glow * uPress.x + press * uPress.y + poured * uPress.w);
  if (kind == 12) g += on * (1. - filled) * uMilky.w;
  vec3 c = tint(max(g, 0.), from);

  float milk = fFill.y * mix(uMilky.x, uMilky.y, clamp(up, 0., 1.));
  c = mix(c, mix(uMilk, uInk, poured * uMilky.z) * (1. - press * uPress.z - glow * uPress.z * .5), milk);
  c = mix(c, uPill, filled * on * .95);
  if (kind == 16) c = mix(c, uPill, on);
  float lit = clamp((up - 1. + fFill.w) * 2. * body.y + .5, 0., 1.) * on;
  c = mix(c, uLive * (1. - press * uPress.z), lit * .94);

  vec2 inside = clamp(min(vAt - fClip.xy, fClip.zw - vAt) + .5, 0., 1.);
  float seen = inside.x * inside.y;
  if (kind == 16) cover *= on;
  paint = vec4((c + grain(vAt)) * cover, cover + shade * (1. - cover)) * seen;
}`;

function normal([x, y]: [number, number]) { const l = Math.hypot(x, y); return [x / l, y / l]; }

type Uniforms = Record<string, WebGLUniformLocation | null>;
interface Program { it: WebGLProgram; at: Uniforms }
const names = ['uMap', 'uRamp', 'uView', 'uTone', 'uFlow', 'uPast', 'uSky[0]', 'uWash', 'uGlass', 'uPress', 'uMilky', 'uMilk', 'uPill', 'uLive', 'uInk'];

export interface Scene {
  view: [number, number, number, number];
  /** 색이 바뀐 정도(0~1). 새 물결부터 */
  flow: [number, number, number];
  sky: Float32Array; wash: number;
  milk: number[]; pill: number[]; live: number[]; ink: number[];
}

interface Built { it: WebGLProgram; parts: WebGLShader[] }
/** 셰이더를 드라이버에 넘기고 다 될 때까지 화면을 막지 않고 기다린다. */
export async function build(gl: WebGL2RenderingContext): Promise<Built[]> {
  const built = [[wallVertex, wallFragment], [bodyVertex, bodyFragment]].map(sources => {
    const it = gl.createProgram();
    const parts = sources.map((source, i) => {
      const s = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER)!;
      gl.shaderSource(s, source);
      gl.compileShader(s);
      gl.attachShader(it, s);
      return s;
    });
    gl.linkProgram(it);
    return { it, parts };
  });
  const apart = gl.getExtension('KHR_parallel_shader_compile');
  if (apart) for (const { it } of built)
    while (!gl.isContextLost() && !gl.getProgramParameter(it, apart.COMPLETION_STATUS_KHR)) await new Promise(done => setTimeout(done, 8));
  return built;
}
function finish(gl: WebGL2RenderingContext, { it, parts }: Built): Program {
  if (!gl.getProgramParameter(it, gl.LINK_STATUS))
    throw new Error(parts.map(s => gl.getShaderInfoLog(s)).join('\n') + gl.getProgramInfoLog(it));
  for (const s of parts) gl.deleteShader(s);
  return { it, at: Object.fromEntries(names.map(n => [n, gl.getUniformLocation(it, n)])) };
}

/** 그래픽 칩과 주고받는 일만 한다. 무엇을 언제 그릴지는 engine이 정한다. */
export class Painter {
  private gl: WebGL2RenderingContext;
  private wall!: Program;
  private body!: Program;
  private rows = new Float32Array(RAMP * ROWS * 4);
  private ramp: WebGLTexture;
  private store: WebGLBuffer;
  private room = 0;
  private look: Look | null = null;
  private scale = 1;
  /** 화면 전체를 그린 마지막 그림이 끝나면 켜지는 표시 */
  private done: WebGLSync | null = null;

  constructor(gl: WebGL2RenderingContext, map: LightMap, built: Built[]) {
    this.gl = gl;
    [this.wall, this.body] = built.map(b => finish(gl, b)) as [Program, Program];
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texStorage2D(gl.TEXTURE_2D, map.levels.length, gl.R16F, map.w, map.h);
    map.levels.forEach((data, i) =>
      gl.texSubImage2D(gl.TEXTURE_2D, i, 0, 0, Math.max(1, map.w >> i), Math.max(1, map.h >> i), gl.RED, gl.FLOAT, data));
    this.sampling(gl.LINEAR_MIPMAP_NEAREST);
    gl.activeTexture(gl.TEXTURE1);
    this.ramp = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.ramp);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA16F, RAMP, ROWS);
    this.sampling(gl.LINEAR);
    this.store = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.store);
    for (let i = 0; i < 5; i++) {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, 4, gl.FLOAT, false, STRIDE * 4, i * 16);
      gl.vertexAttribDivisor(i, 1);
    }
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    for (const p of [this.wall, this.body]) {
      gl.useProgram(p.it);
      gl.uniform1i(p.at.uMap!, 0);
      gl.uniform1i(p.at.uRamp!, 1);
    }
  }

  private sampling(min: number) {
    const { gl } = this;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, min);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }
  /** 색의 사다리들. 새 색이 맨 뒤에 있다. 값은 화면의 0~1(감마)이다. */
  ramps(tints: Float32Array[]) {
    const { gl, rows } = this;
    tints.forEach((tint, n) => {
      const at = (ROWS - tints.length + n) * RAMP;
      for (let i = 0; i < RAMP; i++) for (let c = 0; c < 3; c++) rows[(at + i) * 4 + c] = tint[i * 3 + c]!;
    });
    gl.activeTexture(gl.TEXTURE1);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, RAMP, ROWS, gl.RGBA, gl.FLOAT, rows);
  }
  size(width: number, height: number) { this.gl.viewport(0, 0, width, height); }

  /** 화면 전체를 그린 마지막 그림을 칩이 아직 그리고 있는가. 기다리지 않고 묻기만 한다. */
  busy(): boolean { return !!this.done && this.gl.getSyncParameter(this.done, this.gl.SYNC_STATUS) === this.gl.UNSIGNALED; }

  /** 화면의 수치. 테마나 배율이 바뀔 때만 다시 넣는다. */
  style(look: Look, scale: number, top: number) {
    if (this.look === look && this.scale === scale) return;
    this.look = look; this.scale = scale;
    const { gl } = this, glass = new Float32Array(KINDS.length * 16);
    KINDS.forEach((name, i) => {
      const g = look.glass[name];
      glass.set([g.bevel * scale, g.lens * scale, g.zoom, g.blur, g.mul, g.add, g.haze, g.depth * scale,
        g.line * scale, ...g.rim, g.shade, g.spread * scale, g.cap, g.fall], i * 16);
    });
    for (const p of [this.wall, this.body]) {
      gl.useProgram(p.it);
      gl.uniform4f(p.at.uTone!, look.tone[0], look.tone[1] - look.tone[0], look.tone[2], 1 / top);
    }
    const { at } = this.body;
    gl.uniform4fv(at.uGlass!, glass);
    gl.uniform4f(at.uPress!, look.press.glow, look.press.whole, look.press.milk, look.charge.light);
    gl.uniform4f(at.uMilky!, look.milk[0], look.milk[1], look.charge.milk, look.empty);
  }

  /** area(왼쪽, 위, 오른쪽, 아래)를 주면 그 안만 다시 그린다. 나머지는 지난 그림이 남아 있다. */
  draw(scene: Scene, bodies: Float32Array, count: number, area: [number, number, number, number] | null) {
    const { gl } = this, w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
    if (area) {
      const x = Math.max(0, Math.floor(area[0])), y = Math.max(0, Math.floor(area[1]));
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(x, h - Math.min(h, Math.ceil(area[3])), Math.max(0, Math.min(w, Math.ceil(area[2])) - x), Math.max(0, Math.min(h, Math.ceil(area[3])) - y));
    } else gl.disable(gl.SCISSOR_TEST);
    for (const p of [this.wall, this.body]) {
      gl.useProgram(p.it);
      gl.uniform4f(p.at.uView!, ...scene.view);
      gl.uniform4f(p.at.uFlow!, scene.flow[0], .9, 1 / w, 1 / h);
      gl.uniform3fv(p.at['uSky[0]']!, scene.sky);
      gl.uniform1f(p.at.uWash!, scene.wash);
      gl.uniform2f(p.at.uPast!, scene.flow[1], scene.flow[2]);
      if (p === this.wall) { gl.disable(gl.BLEND); gl.drawArrays(gl.TRIANGLES, 0, 3); }
    }
    if (count) this.bodies(scene, bodies, count);
    if (area) return;
    if (this.done) gl.deleteSync(this.done);
    this.done = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
    gl.flush();                                      // 여기까지 칩에 넘겨야 표시가 켜진다.
  }

  private bodies(scene: Scene, bodies: Float32Array, count: number) {
    const { gl } = this, { at } = this.body, [milk, pill, live, ink] = [scene.milk, scene.pill, scene.live, scene.ink];
    gl.uniform3f(at.uMilk!, milk[0]!, milk[1]!, milk[2]!);
    gl.uniform3f(at.uPill!, pill[0]!, pill[1]!, pill[2]!);
    gl.uniform3f(at.uLive!, live[0]!, live[1]!, live[2]!);
    gl.uniform3f(at.uInk!, ink[0]!, ink[1]!, ink[2]!);
    if (count > this.room) {
      this.room = count + 8;
      gl.bufferData(gl.ARRAY_BUFFER, this.room * STRIDE * 4, gl.DYNAMIC_DRAW);
    }
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, bodies, 0, count * STRIDE);
    gl.enable(gl.BLEND);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
  }
}
