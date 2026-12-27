import { glyphs, type Glyph } from './paths.ts';
import { board as large } from './symbols/form.ts';
import { models, shared, tools } from './symbols/index.ts';
import { installModels, modelInstance, svg } from './symbols/paint.ts';

const small = '0 0 24 24';

export function keySymbol(cls = 'symbol') {
  installModels();
  const node = svg('svg', {class: 'icon sculpt ' + cls, viewBox: large, 'aria-hidden': 'true'});
  const instance = modelInstance();
  node.append(instance);
  let last: string | undefined;
  function update(id: string) {
    if (last === id) return;
    last = id;
    if (id === 'plus') {
      node.setAttribute('viewBox', small);
      draw(node, id);
      return;
    }
    if (node.firstChild !== instance) {
      node.setAttribute('viewBox', large);
      node.removeAttribute('data-id');
      node.replaceChildren(instance);
    }
    instance.setAttribute('href', '#sd-model-' + (Object.hasOwn(models, id) ? id : 'key'));
  }
  return {node, update};
}

export function symbol(id: string, cls = '') {
  const view = keySymbol(cls);
  view.update(id);
  return view.node;
}

function drawTool(node: SVGSVGElement, spec: Glyph) {
  if (node.firstElementChild?.localName === 'use') node.replaceChildren();
  let count = 0;
  for (let i = 0; i < spec.length; i++) {
    const d = spec[i];
    if (!d) continue;
    let path = node.children[count++];
    if (!path) {
      path = svg('path');
      node.append(path);
    }
    path.setAttribute('d', d);
    if (path.getAttribute('fill') !== (i ? 'currentColor' : 'none')) {
      path.setAttribute('fill', i ? 'currentColor' : 'none');
      path.setAttribute('stroke', i ? 'none' : 'currentColor');
      path.setAttribute('stroke-width', '2');
      path.setAttribute('stroke-linecap', 'round');
      path.setAttribute('stroke-linejoin', 'round');
      path.setAttribute('fill-rule', 'evenodd');
    }
  }
  while (node.childElementCount > count) node.lastElementChild!.remove();
}

export function draw(node: SVGSVGElement, id: string) {
  if (node.dataset.id === id) return;
  node.dataset.id = id;
  if (Object.hasOwn(glyphs, id)) {
    node.setAttribute('viewBox',small);
    drawTool(node, glyphs[id]!);
    return;
  }
  const ref = Object.hasOwn(tools,id) ? 'tool-' + id : Object.hasOwn(shared,id) ? shared[id] :
    Object.hasOwn(models,id) ? id : undefined;
  if (!ref) {
    node.setAttribute('viewBox',small);
    drawTool(node,glyphs.key!);
    return;
  }
  installModels();
  node.setAttribute('viewBox',large);
  if (node.firstElementChild?.localName !== 'use') node.replaceChildren(modelInstance());
  node.firstElementChild!.setAttribute('href','#sd-model-' + ref);
}

export function icon(id: string, cls = '') {
  const node = svg('svg', {class: 'icon ' + cls, viewBox: small, 'aria-hidden': 'true'});
  draw(node, id);
  return node;
}
