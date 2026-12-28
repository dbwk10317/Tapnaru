import grid from '../design/grid.json' with { type: 'json' };

// 벽지와 브라우저가 같은 직사각형을 사용한다. 가로·세로 배율은 CSS가 화면에 맞춘다.
export function installGrid(root: HTMLElement) {
  const {width, height, header, sheet, keys} = grid;
  const first = keys[0]!, second = keys[1]!;
  const axes = {
    width, height, gap: second.x - first.x - first.w, key: first.h, radius: first.r,
    head: header.h, 'head-gap': sheet.y - header.y - header.h,
    offset: height - sheet.h - sheet.y - header.y, board: grid.edit.board, stage: sheet.h,
    rail: grid.edit.rail, 'sheet-radius': sheet.r,
  };
  for (const [key, n] of Object.entries(axes)) root.style.setProperty('--grid-' + key, String(n));
}
