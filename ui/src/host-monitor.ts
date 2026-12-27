import { HOST_LIMITS, webAddress, type HostIntent, type HostState } from '../../contract/host-ui.ts';
import { btn, check, div, el, field, heading, named, note, put, row, span, stack, tool } from './dom.ts';
import { refreshBody } from './focus.ts';
import { keyed } from './fresh.ts';
import { icon } from './icons.ts';
import { tr } from './strings.ts';

type Send = (intent: HostIntent) => void;

// 입력 중인 폼은 장비 목록의 수신 주기와 관계없이 한 자리에 둔다.
export function mountMonitor(body: HTMLElement, s: HostState, send: Send) {
  const privacy = note('');
  const metrics = div('line metrics-setting', privacy);
  const title = heading(''), list = div('node-list');
  const folder = btn('', () => send({ t: 'node.add', kind: 'folder' }), 'folder');
  const web = btn('', open, 'plus', 'web-add');
  const folderLabel = span(), webLabel = span();
  folder.append(folderLabel); web.append(webLabel);
  const buttons = row(folder, web), limit = note('');
  limit.setAttribute('role', 'status');
  const header = div('pair', title, buttons);
  title.tabIndex = -1;
  const form = el('form', 'web-form');
  const label = el('label'), input = el('input');
  input.id = label.htmlFor = 'web-address';
  input.autocomplete = 'off'; input.spellcheck = false; input.inputMode = 'url';
  input.autocapitalize = 'off'; input.placeholder = '192.168.0.10';
  const error = note('');
  error.id = 'web-error'; error.setAttribute('role', 'alert');
  input.setAttribute('aria-describedby', error.id);
  const add = el('button', 'solid'), cancel = btn('', close);
  add.type = 'submit';
  form.append(label, row(input, add, cancel), error);
  const main = stack(metrics, header, limit, list);
  body.append(main);

  function open() {
    if (web.disabled) return;
    buttons.hidden = true;
    header.after(form);
    input.focus();
  }
  function close() {
    form.remove();
    input.value = '';
    clearError();
    buttons.hidden = false;
    (web.disabled ? title : web).focus();
  }
  function clearError() {
    input.removeAttribute('aria-invalid');
    put(error, '');
  }
  input.oninput = clearError;
  form.onkeydown = event => {
    if (event.isComposing || event.keyCode === 229) return;
    if (event.key === 'Escape') { event.preventDefault(); close(); }
  };
  form.onsubmit = event => {
    event.preventDefault();
    if (add.disabled) return;
    const url = webAddress(input.value);
    if (!url) {
      input.setAttribute('aria-invalid', 'true');
      put(error, tr('invalidAddress'));
      input.focus();
      return;
    }
    close();
    send({ t: 'node.add', kind: 'web', url });
  };

  let lastNodes = '', lastToggle = '';
  return () => {
    const { nodes, metrics: on } = s.monitor;
    const full = nodes.length >= HOST_LIMITS.nodes;
    const key = s.meta.lang + on;
    if (lastToggle !== key) {
      const focused = metrics.contains(document.activeElement);
      const toggle = check(tr('sendMetrics'), on, value => send({ t: 'monitor.metrics', on: value }));
      put(privacy, tr('metricsPrivacy'));
      metrics.querySelector('button')?.remove();
      metrics.prepend(toggle);
      if (focused) toggle.focus({ preventScroll: true });
      lastToggle = key;
    }
    put(title, tr('nodes'));
    put(folderLabel, tr('folderAdd')); put(webLabel, tr('webAdd'));
    put(label, tr('webAddress')); named(input, tr('webAddress'));
    put(add, tr('add')); put(cancel, tr('cancel'));
    if (input.hasAttribute('aria-invalid')) put(error, tr('invalidAddress'));
    if (full && buttons.contains(document.activeElement)) title.focus({ preventScroll: true });
    folder.disabled = web.disabled = add.disabled = full;
    put(limit, full ? tr('nodeLimit').replace('{n}', String(HOST_LIMITS.nodes)) : '');

    // 상태만 갱신될 때는 누르는 중인 이름 변경, 삭제 단추까지 유지한다.
    const signature = JSON.stringify([s.meta.lang, nodes.map(n => [n.id, n.kind, n.name])]);
    if (lastNodes === signature) {
      list.querySelectorAll('.reading').forEach((el, i) => put(el, tr(nodes[i]!.state)));
      return;
    }
    lastNodes = signature;
    const rows = stack();
    if (!nodes.length) rows.append(note(tr('none')));
    for (const n of nodes) {
      const name = field(tr('name'), n.name, HOST_LIMITS.name);
      const rename = () => {
        if (name.value.trim()) send({ t: 'node.rename', id: n.id, name: name.value.trim() });
      };
      name.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) rename(); };
      rows.append(keyed(div('line', icon(n.kind === 'folder' ? 'folder' : 'signal'), name, span('reading', tr(n.state)),
        btn(tr('rename'), rename), tool('close', tr('remove') + ' ' + n.name, () => send({ t: 'node.remove', id: n.id }))), 'node', n.id));
    }
    refreshBody(list, rows, false);
  };
}
