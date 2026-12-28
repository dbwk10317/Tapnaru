// 모든 값은 시험용이다. 사용자 설정, 등록 자료 및 활동 기록을 읽지 않는다.
window.probeState = {
  meta: { product: 'Tapnaru', version: '1.3.0', os: 'macos', window: 'main', view: 'settings', lang: 'ko', skin: 'silver', synced: false, dark: false, contrast: false, material: false, motion: 'reduced' },
  status: { computer: 'Example Mac', control: 'none', reason: null, tablet: null, network: 'ready' },
  permissions: [], devices: [], pairing: { step: 'closed', qr: null, expiresInMs: null, tablet: null, code: null, matched: false, reason: null },
  tablets: [], apps: [], links: [], approvals: [], shortcuts: [], recorder: null, confirm: null,
  agents: [], monitor: { metrics: false, nodes: [] },
  settings: { autostart: false, lang: 'ko', skin: 'silver', appearance: 'preset', showInTray: true, workFolder: null, firewall: null },
  log: [], notice: null
};
window.probeRender = () => window.hostReceive(JSON.stringify({ m: 'state', patch: window.probeState }));
window.probeChoose = (key, value) => {
  const select = document.querySelector(`select[data-pref="${key}"]`);
  if (!select || ![...select.options].some(option => option.value === value)) throw Error('Missing fixture preference');
  select.value = value;
  select.dispatchEvent(new Event('change', { bubbles: true }));
};
window.probeRender();
