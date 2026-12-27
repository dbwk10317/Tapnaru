// 체험판 전용. 제품명과 상관없이 각 작업을 나타내는 도형으로 그린다. 겹친 도형의 가장자리가 비치지 않게, 덮이는 쪽을 덮는 쪽보다 안으로 들인다.
const tiles: Record<string, [string, string, string]> = {
  blender: ['#fff7e6', '#ffd4a0', '#ff982b'], resolve: ['#fbf8ff', '#cebcff', '#7655d6'],
  finalcut: ['#ffadc7', '#df2d70', '#ffeff4'], chrome: ['#effff5', '#a5ffd5', '#168561'],
  spotify: ['#e5fff0', '#a4f9bb', '#116d3f'],
  vscode: ['#f4f9ff', '#aae2ff', '#2273d3'],
  files: ['#aaf5ff', '#1d68b7', '#eff9ff'],
  hwp: ['#84e3ff', '#2b6ac9', ''], word: ['#a9baff', '#503cbf', '#fcfbff'], excel: ['#a6e6bd', '#1f8a52', '#fbfffc'], powerpoint: ['#ffc2a6', '#c9502a', '#fffcfb'],
  outlook: ['#7febef', '#2384b5', '#0e2133'], olk: ['#9fd4ff', '#2b6fd0', '#f7fbff'], outlookmac: ['#7febef', '#2384b5', '#0e2133'],
  affinity: ['#ebc6ff', '#9549be', ''], krita: ['#ffd48e', '#df5464', '#1b1523'],
  hancell: ['#a2ebc8', '#15947e', '#effff7'], chromium: ['#64ecff', '#4367c2', ''],
  terminal: ['#82e6ca', '#328aa3', '#0f1921'], console: ['#c8d3ea', '#8196c6', '#121725'],
  safari: ['#8ecfff', '#5b50e4', '#151838'], obs: ['#b6dafa', '#486595', '#111722'],
};
const saved = new Map<string, string>();
export function tile(id: string) {
  if (!Object.hasOwn(tiles, id) || typeof document === 'undefined') return null;
  if (saved.has(id)) return saved.get(id)!;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 192;
  const c = canvas.getContext('2d')!;
  c.scale(2, 2);
  const [light, deep, ground] = tiles[id]!;
  if (ground) {
    c.fillStyle = ground;
    c.beginPath(); c.roundRect(0, 0, 96, 96, 21); c.fill();
  }
  c.translate(48, 48);
  const size = ground ? .78 : 1;
  c.scale(size, size);

  function shape(d: string, ink: string) {
    c.fillStyle = ink;
    c.fill(new Path2D(d), 'evenodd');
  }
  if (id === 'spotify') {
    shape('M-16 -22L28 -32V16C28 34 3 39 3 24C3 16 11 11 20 13V-14L-8 -8V25C-8 40 -34 44 -34 30C-34 21 -25 17 -16 18Z',light);
  } else if (id === 'resolve') {
    shape('M-36 -29H17Q25 -29 25 -21V-8H-36Z M-36 -4H-18V29H-28Q-36 29 -36 21Z',deep);
    shape('M-10 -12Q-10 -20 -3 -16L33 5Q39 9 33 13L-3 34Q-10 38 -10 30Z',light);
  } else if (id === 'chrome') {
    shape('M-35 35Q-35 -35 35 -35Z', deep);
    shape('M-35 35L35 -35Q35 35 -35 35Z', light);
  } else if (id === 'vscode') {
    shape('M-33 -25L-4 0L-33 25V10L-20 0L-33 -10Z M7 -33H20L-1 33H-14Z',light);
    shape('M34 -25L8 0L34 25V10L23 0L34 -10Z',deep);
  } else if (id === 'obs') {
    shape('M-45 3L-18 -38H15L42 3L14 41H-17Z', deep);
    shape('M-45 3L-18 -38L0 0L-17 41Z', '#fff');
    shape('M0 0L15 -38L42 3L14 41Z', '#5f78a2');
    shape('M0 -15L17 0L0 17L-16 0Z', '#112038');
  } else if (id === 'affinity') {
    shape('M-44 7L-18 -36H38L13 7Z', '#fff');
    shape('M-44 7H13L38 -36L46 -5L27 35H-28Z', deep);
  } else if (id === 'krita') {
    shape('M-37 35Q-44 -5 32 -42Q43 12 7 35Z', deep);
    shape('M-37 35Q-23 -12 32 -42L-8 10Z', '#fff');
    shape('M-37 35L-8 10L7 35Z', '#91285a');
  } else if (id === 'hancell') {
    shape('M-42 -35H42V35H-42Z', deep);
    shape('M-42 -35H42V-19H-42Z M-42 -19H-20V35H-42Z', '#087064');
    shape('M-12 -10H5V4H-12Z M12 -10H33V4H12Z M-12 11H5V25H-12Z M12 11H33V25H12Z', '#fff');
  } else if (id === 'chromium') {
    shape('M-43 -14L0 -41L43 -14L0 13Z', '#fff');
    shape('M-43 -14L0 13V43L-43 15Z', deep);
    shape('M0 13L43 -14V15L0 43Z', '#253a7e');
    shape('M-18 -15L0 -26L18 -15L0 -4Z', deep);
  } else if (id === 'terminal') {
    shape('M-42 -31L0 0L-42 31V12L-25 0L-42 -12Z M4 16H42V31H4Z', light);
    shape('M-42 31V12L-25 0H0Z M4 26H42V31H4Z', deep);
  } else if (id === 'console') {
    shape('M-39 -33H-21L-38 33H-56Z M-7 -33H11L-6 33H-24Z', '#fff');
    shape('M12 15H44V33H12Z', deep);
  } else if (id === 'hwp') {
    shape('M-35 -42H12L35 -19V42H-35Z', deep);
    shape('M12 -42V-19H35Z M-20 -3H18V3H-20Z M-20 12H9V18H-20Z', '#fff');
  } else if (['word', 'excel', 'powerpoint'].includes(id)) {
    shape('M-40 -21L6 -40L31 -27L-11 -7V41.7L-14 43L-40 31Z', deep);
    shape('M-14 -9L31 -27V24L-14 43Z', light);
    shape('M-30 -22L12 -39L22 -34L-20 -16Z', '#fff');
  } else if (['outlook', 'olk', 'outlookmac'].includes(id)) {
    shape('M-45 -22L0 -30L45 -22V27L0 43L-45 27Z', deep);
    shape('M-45 -22L0 -39L45 -22L11 4.4L0 -3L-11 4.4Z', id === 'olk' ? light : '#fff');        // 밝은 바탕에서는 흰 데가 사라진다
  } else if (id === 'files') {
    shape('M-43 -29H-13L0 -17H41V29H-43Z', deep);
    shape('M-34 -10H37V24H-34Z', light);
    shape('M-29 -3H46L32 34H-43Z', '#3da2ea');
  } else if (id === 'blender') {
    shape('M-38 -17L0 -38L38 -17L0 4Z',light);
    shape('M-38 -10L-3 10V39L-38 19Z',deep);
    shape('M3 10L38 -10V19L3 39Z','#7e3c06');
  } else {
    if (id === 'finalcut') c.rotate(Math.PI);
    shape('M-40 8L0 -43L40 8L0 43Z', deep);
    shape('M-40 8L-14 -10L0 43Z', id === 'finalcut' ? light : '#fff');
  }
  const src = canvas.toDataURL();
  saved.set(id, src);
  return src;
}
