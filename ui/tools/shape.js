// 화면을 글로 적는다. 고쳐 그려 온 화면과 같은 상태를 처음부터 그린 화면을 견줄 때 쓴다(regression.py, storm.py).
(() => {
  const VOLATILE = new Set(['keyboard', 'arriving', 'roomy', 'fade-left', 'fade-right']);
  const STYLES = ['--level', '--progress', '--scale'];
  // 두 화면은 같은 때에 그린 것이 아니다. 재는 값은 숫자를 모두 가리고, 사용량처럼 멈춰 있는 값 곁의 시간은 시간만 가린다.
  const NUMBERS = '.metrics,.observations,.stale-time,.job-time,.output-clocks,.age,.countdown,.time,.graph', TIMES = '.agent,.agent-panel,.agents,.agent-list';
  const hide = { all: t => t.replace(/\d+/g, '#'), time: t => t.replace(/(?:\d+\s*(?:일|시간|분|초|[dhms]\b)\s*)+/g, '# ').replace(/\d\d:\d\d/g, '#').replace(/방금 확인|# 전 (?:확인|값)|Just checked|(?:Checked )?# ago/g, '나이'), none: t => t };
  /** 보이는 것만 글로 적는다. 같은 상태를 처음부터 그린 화면과 한 줄씩 견준다. */
  window.shape = root => {
    const out = [];
    (function walk(n, deep, clock) {
      if (n.nodeType === 3) { const t = n.data.replace(/\s+/g, ' ').trim(); if (t) out.push(' '.repeat(deep) + '“' + hide[clock](t) + '”'); return; }
      if (n.nodeType !== 1 || n.matches('.sr,.departure,.toast,.notice,.sheet-notice,.signal-frame:not([data-lit]),.key-result:empty,canvas') && !n.matches('.sr.control,.linked .sr')) return;
      const css = getComputedStyle(n);
      if (n.hidden || css.display === 'none' || n.matches('.key-face') && n.style.opacity === '0') return;
      const time = clock === 'all' || n.matches(NUMBERS) ? 'all' : clock === 'time' || n.matches(TIMES) ? 'time' : 'none';
      const at = [...n.attributes].filter(a => /^(data-(?!obscured|glass|cell$)|aria-|disabled|inert|src|title|role|href|tabindex|value|max|min)/.test(a.name)).map(a => a.name + '=' + hide[time === 'none' && /^(aria-label|title)$/.test(a.name) && /[:초분]|\bs\b/.test(a.value) ? 'all' : time](a.value)).sort();
      const cls = [...n.classList].filter(c => !VOLATILE.has(c) && !(c === 'stale' && 'age' in n.dataset)).sort().join('.');     // 낡았는지도 시간이 정한다
      const own = STYLES.map(k => n.style?.getPropertyValue(k) && k + ':' + n.style.getPropertyValue(k)).filter(Boolean);
      out.push(' '.repeat(deep) + [n.localName + (cls && '.' + cls), ...at, ...own, n.localName === 'input' && 'v=' + n.value, n.localName === 'select' && 'v=' + n.value].filter(Boolean).join(' '));
      if (n.localName === 'svg' && !n.querySelector('use')) return;
      // 표식은 겹치는 차례를 따로 정해 두었다. 언제 붙었는지는 보이는 것과 상관없다.
      const under = [...n.childNodes].sort((a, b) => (a.className === 'signal-frame') - (b.className === 'signal-frame'));
      for (const c of under) walk(c, deep + 1, time);
    })(root, 0, 'none');
    return out;
  };
})();
