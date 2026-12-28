// 체험판 전용. 제품명과 상관없이 각 작업을 나타내는 도형으로 그린다. 겹친 도형의 가장자리가 비치지 않게, 덮이는 쪽을 덮는 쪽보다 안으로 들인다.
const tiles: Record<string, [string, string, string]> = {
  zoom: ['#fff', '#a8e3ff', '#1355bc'], teams: ['#f6f8ff', '#aea5ff', '#4542a9'],
  discord: ['#fbfaff', '#aaa7fc', '#5351cf'], slack: ['#fff', '#f6b35e', '#5b264d'],
  firefox: ['#fff7d6', '#ffab54', '#74236a'], vlc: ['#fff', '#ffdb98', '#b3440c'],
  winword: ['#f1f6ff', '#8ecbff', '#1c58ac'], msexcel: ['#fff', '#78ebb6', '#12623e'], slides: ['#fff', '#ffceaa', '#a13b18'],
  photoshop: ['#92deff', '#3896ef', '#072755'], illustrator: ['#ffd781', '#ffa02a', '#50220c'],
  indesign: ['#ffb7de', '#ff4896', '#550f38'], lightroom: ['#86e9ff', '#479dec', '#09304d'],
  premiere: ['#dcd5ff', '#a399ff', '#2c1859'], aftereffects: ['#e9d6ff', '#c08bff', '#391a66'],
  audition: ['#b6ffef', '#14e2b5', '#003d3b'], autocad: ['#fff', '#ffbdae', '#a12a39'],
  figma: ['#fff', '#6ce5ce', '#202431'], notion: ['#fff', '#bbc5dc', '#262834'],
  blender: ['#fff7e6', '#ffd4a0', '#ff982b'], resolve: ['#fbf8ff', '#cebcff', '#7655d6'],
  finalcut: ['#ffadc7', '#df2d70', '#ffeff4'], chrome: ['#effff5', '#a5ffd5', '#168561'],
  spotify: ['#e5fff0', '#a4f9bb', '#116d3f'],
  orca: ['#fff', '#88caff', '#14345f'], chatgpt: ['#fff', '#94eddc', '#076655'],
  claude: ['#fff6eb', '#ffd3b2', '#a3442b'], gemini: ['#fff', '#90e6ff', '#2846ad'],
  antigravity: ['#fff', '#ccb5ff', '#443783'], cursor: ['#fff', '#a9c3e6', '#192028'],
  lmstudio: ['#fff', '#d3c4ff', '#55379e'],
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
  if (id === 'orca') {
    shape('M-44 4Q-23 -3 -17 -24Q-8 -39 16 -33Q6 -22 14 -8Q-16 -17 -19 6Z', light);
    shape('M-44 13Q-21 -3 3 8T44 0Q33 28 3 22T-44 24Z', deep);
  } else if (id === 'chatgpt') {
    shape('M-39 -15Q-39 -34 -19 -34H17Q37 -34 37 -14V5Q37 23 17 23H-5L-26 39V22Q-39 19 -39 6Z', light);
    shape('M-24 -13H22V-6H-24Z M-24 1H6V8H-24Z', ground);
  } else if (id === 'claude') {
    shape('M-38 -25Q-17 -31 0 -17Q17 -31 38 -25V28Q17 22 0 34Q-17 22 -38 28Z', deep);
    shape('M-28 -36Q-9 -32 -4 -18V20Q-12 7 -28 5Z M28 -36Q9 -32 4 -18V20Q12 7 28 5Z',light);
  } else if (id === 'gemini') {
    shape('M-7 -42Q-3 -10 27 -6Q-3 -1 -7 32Q-12 -1 -43 -6Q-12 -10 -7 -42Z',light);
    shape('M27 -2Q29 15 44 18Q29 21 27 39Q24 21 9 18Q24 15 27 -2Z',deep);
  } else if (id === 'antigravity') {
    shape('M-39 24L0 1L39 24L0 45Z M-24 24L0 37L24 24L0 11Z',deep);
    shape('M-29 -12L0 -43L29 -12H10V14H-10V-12Z',light);
  } else if (id === 'cursor') {
    shape('M-34 -39L37 -5L9 4L-2 32Z',light);
    shape('M13 10L21 7L38 29L27 38L9 19Z',deep);
  } else if (id === 'lmstudio') {
    shape('M-44 19L-10 -37L7 -9L-9 19Z M-41 27H39V34H-41Z',light);
    shape('M1 19L22 -17L42 19Z',deep);
  } else if (id === 'zoom') {
    shape('M-41 -22H-3Q9 -22 9 -10V23H-28Q-41 23 -41 10Z', light);
    shape('M16 -9L40 -24V24L16 10Z', deep);
  } else if (id === 'teams') {
    shape('M4 26Q6 1 21 1T39 26Z M36 -14A12 12 0 1 1 12 -14A12 12 0 1 1 36 -14', deep);
    shape('M-39 31Q-37 4 -15 4T9 31Z M1 -17A16 16 0 1 1 -31 -17A16 16 0 1 1 1 -17', light);
  } else if (id === 'discord') {
    shape('M-41 20V-1A41 37 0 0 1 41 -1V20H30V-2A30 26 0 0 0 -30 -2V20Z', deep);
    shape('M-41 -4H-22V26H-35Q-41 26 -41 20Z M41 -4H22V26H35Q41 26 41 20Z', light);
  } else if (id === 'slack') {
    shape('M-38 -33H21V7H-16L-30 20V7H-38Z', light);
    shape('M-10 14H28V-15H40V26H29V38L15 26H-10Z', deep);
  } else if (id === 'firefox') {
    shape('M39 0A39 39 0 1 1 -39 0A39 39 0 1 1 39 0M32 0A32 32 0 1 0 -32 0A32 32 0 1 0 32 0', deep);
    shape('M24 -23L6 5L-22 23L-4 -5Z',light);
  } else if (id === 'vlc' || id === 'premiere') {
    shape('M-18 -26L25 0L-18 26Z', light);
    shape(id === 'vlc' ? 'M-38 33H38V40H-38Z' : 'M-40 -36H40V-27H-40Z M-40 27H40V36H-40Z', deep);
  } else if (id === 'msexcel') {
    shape('M-38 -33H38V-18H-38Z M-38 -12H-21V34H-38Z', light);
    shape('M-15 -12H9V8H-15Z M15 -12H38V8H15Z M-15 14H9V34H-15Z M15 14H38V34H15Z', deep);
  } else if (id === 'winword' || id === 'notion' || id === 'indesign') {
    shape('M-29 -38H29V38H-29Z M-22 -30H22V30H-22Z', light);
    shape(id === 'indesign' ? 'M-16 -24H16V-3H-16Z M-16 3H-3V24H-16Z M3 3H16V24H3Z' :
      id === 'notion' ? 'M-16 -9L-6 -2L14 -22L17 -15L-5 7Z M-16 16H16V23H-16Z' :
      'M-15 -20H14V-13H-15Z M-15 -4H14V3H-15Z M-15 12H7V19H-15Z', deep);
  } else if (id === 'slides') {
    shape('M-41 -30H41V21H-41Z M-33 -22H33V14H-33Z M-5 25H5V39H-5Z', light);
    shape('M-10 -16L12 -4L-10 9Z', deep);
  } else if (id === 'photoshop') {
    shape('M-39 32L-12 -8L4 9L19 -17L42 32Z',deep);
    shape('M-4 -23A12 12 0 1 1 -28 -23A12 12 0 1 1 -4 -23 M-39 32L-12 -8L23 32Z',light);
  } else if (id === 'illustrator') {
    shape('M-31 15L-35 -36L15 -29L29 5L4 29Z M-12 -2A9 9 0 1 0 6 -2A9 9 0 1 0 -12 -2',light);
    shape('M8 34L34 8L42 16L16 42Z M-35 -36L-8 -4L-3 -10Z',deep);
  } else if (id === 'lightroom') {
    shape('M40 0A40 40 0 1 1 -40 0A40 40 0 1 1 40 0 M31 0A31 31 0 1 0 -31 0A31 31 0 1 0 31 0',light);
    shape('M-22 0A22 22 0 0 1 22 0A22 22 0 0 1 -22 0M-13 -6A7 7 0 0 1 1 -6A7 7 0 0 1 -13 -6',deep);
  } else if (id === 'aftereffects') {
    shape('M-9 -42Q-7 -7 24 -4Q-8 0 -9 37Q-12 1 -42 -4Q-12 -7 -9 -42Z',light);
    shape('M24 0Q25 17 42 20Q25 22 24 40Q21 22 5 20Q21 17 24 0Z',deep);
  } else if (id === 'audition') {
    shape('M-38 -8H-30V8H-38Z M-21 -25H-13V25H-21Z M13 -20H21V20H13Z M30 -6H38V6H30Z',deep);
    shape('M-5 -39H5V39H-5Z',light);
  } else if (id === 'autocad') {
    shape('M-40 32L-14 -25H-4L-29 32Z M4 -25H14L40 32H29Z M-6 -40H6V-30H-6Z',light);
    shape('M-34 -2H34V6H-34Z',deep);
  } else if (id === 'figma') {
    shape('M-38 -37H-6V-5H-38Z M38 -21A16 16 0 1 1 6 -21A16 16 0 1 1 38 -21',deep);
    shape('M-39 35L-22 4L-5 35Z M21 3L39 20L21 38L4 20Z',light);
  } else if (id === 'spotify') {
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
