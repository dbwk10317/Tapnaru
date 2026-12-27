import { Engine } from './engine.ts';
import { loadMap, type LightMap } from './map.ts';
import { build, Painter } from './shader.ts';

/** 유리가 이보다 늦으면 평면 모습으로 먼저 보인다(ms). */
const WAIT = 1200;

/**
 * 벽지와 유리를 켠다. 화면은 평면 모습(<html class="flat">)으로 먼저 나오고 첫 그림이 준비되면 유리(<html class="glass">)로 바뀐다.
 * 그래픽 칩을 못 쓰거나 끊기면, 또는 사용자가 높은 대비를 원하면 평면 모습으로 남거나 돌아온다.
 * 처음에 어느 쪽으로 보일지 정해지면 decided를 한 번 부른다.
 */
export function startGlass(decided: () => void = () => {}) {
  const root = document.documentElement;
  const plain = matchMedia('(prefers-contrast: more), (forced-colors: active)');
  let canvas: HTMLCanvasElement | null = null, engine: Engine | null = null, map: Promise<LightMap> | null = null;
  const wear = (glass: boolean) => {
    root.classList.toggle('glass', glass);
    root.classList.toggle('flat', !glass);
  };
  let undecided = true;
  const decide = () => { if (undecided) { undecided = false; clearTimeout(late); queueMicrotask(decided); } };
  const late = setTimeout(decide, WAIT);
  const off = () => { engine?.stop(); engine = null; wear(false); decide(); };

  const fail = (e: unknown) => { off(); console.info('유리를 켜지 못해 평면으로 그립니다.', e); };

  async function light(made: HTMLCanvasElement) {
    const gl = made.getContext('webgl2', {
      alpha: false, antialias: false, depth: false, stencil: false, powerPreference: 'low-power',
      preserveDrawingBuffer: true,      // 누른 키 하나만 다시 그리려면 지난 그림이 남아 있어야 한다
    });
    if (!gl) return decide();
    const [built, drawn] = await Promise.all([build(gl), map ??= loadMap()]);
    if (canvas !== made || gl.isContextLost()) return;
    engine?.stop();
    engine = new Engine(made, new Painter(gl, drawn, built), () => { wear(true); decide(); });
  }
  function start() {
    if (plain.matches || root.dataset.skin === 'solid') { off(); canvas?.remove(); canvas = null; return; }
    if (canvas) return;
    const made = canvas = document.createElement('canvas');
    made.ariaHidden = 'true';
    Object.assign(made.style, { position: 'fixed', inset: '0', width: '100%', height: '100%', zIndex: '-1', pointerEvents: 'none' });
    made.addEventListener('webglcontextlost', e => { e.preventDefault(); if (made === canvas) off(); });
    made.addEventListener('webglcontextrestored', () => void light(made).catch(fail));
    document.body.append(made);
    light(made).catch(e => { if (made === canvas) fail(e); });
  }
  plain.addEventListener('change', start);
  start();
  return { refresh: () => engine?.touch(), style: start };
}
