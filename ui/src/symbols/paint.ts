import type { Model } from './form.ts';
import { models, tools } from './index.ts';

export function svg<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Record<string, string | number> = {}) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, String(value));
  return el;
}

// 색은 정의가 놓인 문서에서, 어떤 테를 쓸지는 개별 use에서 정한다.
function gradient(id: string, color: string, values: number[], bottom = color) {
  const paint = svg('linearGradient', {id: 'sd-' + id, x1:0, y1:0, x2:1, y2:1});
  values.forEach((alpha,i) => paint.append(svg('stop', {
    offset:i/(values.length-1), 'stop-color':i === values.length-1 ? bottom : color, 'stop-opacity':alpha,
  })));
  return paint;
}
function rim(name: string, ink: string, values: number[]) {
  return gradient('rim-'+name, `var(--rim-${name}-ink,var(--${ink},currentColor))`, values);
}

// 판과 테의 변수를 이름이 바뀔 때마다 새로 해석하지 않도록 use에서 한 번 정한다.
// 유리는 그대로 물려받고, 빛과 모서리만 자기 획을 덮어쓴다.
export function modelInstance() {
  return svg('use', {
    fill:'var(--pane,color-mix(in srgb,currentColor 20%,transparent))',
    stroke:'var(--rim,currentColor)', 'stroke-width':2,
    'fill-rule':'evenodd', 'stroke-linecap':'round', 'stroke-linejoin':'round'});
}

function master(shapes: SVGDefsElement, paints: SVGDefsElement, id: string, model: Model) {
  const ref = 'sd-model-' + id;
  const group = model.length > 1 ? svg('g', {id:ref}) : undefined;
  const cutId = 'sd-gap-' + id;
  let hasCut = false;
  for (const [ink,d,w,cut] of model) {
    const path = svg('path', {d});
    if (ink === 'edge' || w) {
      path.setAttribute('fill','none');
      path.setAttribute('stroke','currentColor');
      if (w) path.setAttribute('stroke-width', String(w));
      else path.setAttribute('stroke-opacity','.55');
    } else if (ink !== 'pane') {
      path.setAttribute('fill', ink === 'light' ? 'currentColor' : 'var(--sheen,color-mix(in srgb,currentColor 17%,transparent))');
      path.setAttribute('stroke','none');
    }
    if (cut) {
      if (!hasCut) {
        const clip = svg('clipPath',{id:cutId});
        clip.append(svg('path', {'clip-rule':'evenodd', d:'M-150 -150H250V250H-150Z'+cut}));
        paints.append(clip);
        hasCut = true;
      }
      path.setAttribute('clip-path',`url(#${cutId})`);
    }
    if (group) group.append(path);
    else {
      path.id = ref;
      shapes.append(path);
    }
  }
  if (group) shapes.append(group);
}

// 모양은 use가 베껴 갈 뿐이므로 배치하지 않는다. 천 개가 넘어 그냥 두면 웹 엔진이 문서를 훑을 때마다 짐이 된다.
// 색과 오려 낸 틈은 배치된 자리에 있어야 쓸 수 있다.
let banks: SVGSVGElement[] = [];
export function installModels() {
  if (banks[0]?.isConnected) return;
  const paints = svg('defs'), shapes = svg('defs');
  paints.append(rim('dark','ink',[1,.62,.72]),rim('light','ink',[.99,.85,.95]),
    rim('lead','hue-ink',[.95,.60,.70]),rim('muted','ink-2',[1,.62,.72]),
    gradient('pane-dark','white',[.30,.20,.12]),
    gradient('pane-light','white',[.90,.66,.35],'color-mix(in srgb,var(--rim-light-ink,currentColor) 24%,white)'),
    gradient('pane-lead','var(--rim-lead-ink,currentColor)',[.26,.16,.09]),
    gradient('pane-muted','white',[.22,.14,.08]));
  for (const [id,shape] of Object.entries(models)) master(shapes,paints,id,shape);
  for (const [id,shape] of Object.entries(tools)) master(shapes,paints,'tool-'+id,shape);
  banks = [paints, shapes].map(defs => {
    const bank = svg('svg', {width: 0, height: 0, 'aria-hidden': 'true', focusable: 'false'});
    bank.append(defs);
    return bank;
  });
  banks[0]!.style.position = 'absolute';
  banks[1]!.style.display = 'none';
  document.body.append(...banks);
}
