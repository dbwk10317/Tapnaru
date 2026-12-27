import grid from '../design/grid.json' with { type: 'json' };

// 벽지와 브라우저가 같은 직사각형을 사용한다. 가로·세로 배율은 CSS가 화면에 맞춘다.
export function installGrid(root: HTMLElement) {
  const {width, height, header, sheet, rail, keys} = grid;
  const first = keys[0]!, second = keys[1]!;
  const axes = {
    width, height, gap: second.x - first.x - first.w, key: first.w, radius: first.r,
    head: header.h, 'head-gap': sheet.y - header.y - header.h,
    offset: height - sheet.h - sheet.y - header.y, board: sheet.w, stage: sheet.h,
    rail: rail.capture.w, 'mic-radius': rail.mic1.r, 'capture-radius': rail.capture.r,
    'volume-height': rail.volume.h, 'volume-radius': rail.volume.r,
    'meter-height': rail.metrics.h, 'job-height': rail.job.h, 'output-height': rail.sound.h, 'sheet-radius': sheet.r,
  };
  for (const [key, n] of Object.entries(axes)) root.style.setProperty('--grid-' + key, String(n));
}
