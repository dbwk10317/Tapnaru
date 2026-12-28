registry => {
  const root = document.documentElement, probe = document.createElement('span');
  document.body.append(probe);
  const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const roles = ['base','panel','fill','track','fill-down','ink','ink-2','ink-3','hue-ink','good','warn','bad','busy','hue','on-hue','live','on-live'];
  // 변수 우선순위와 color-mix를 브라우저에서 해석한 뒤 sRGB 선형 밝기를 계산한다.
  function light(role) {
    const value = getComputedStyle(root).getPropertyValue('--' + role).trim();
    if (!CSS.supports('color', value)) throw Error(role + ' ' + value);
    probe.style.color = value;
    c.clearRect(0,0,1,1); c.fillStyle = getComputedStyle(probe).color; c.fillRect(0,0,1,1);
    const [r,g,b,a] = Array.from(c.getImageData(0,0,1,1).data, x => x / 255);
    if (a!==1) throw Error(role + ' alpha ' + a);
    const f = x => x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4;
    return .05 + .2126*f(r) + .7152*f(g) + .0722*f(b);
  }
  const failures = {}, minimum = {};
  const palette = ['silver','amber','coral','rose','violet','blue','cyan','green'];
  let pairs=0;
  for (const [skin, spec] of Object.entries(registry.skins)) for (const theme of ['light','dark']) {
    Object.assign(root.dataset,{skin,theme});
    for (const [key,value] of Object.entries(spec.paper)) root.style.setProperty('--paper-'+key,value);
    for (const mode of ['flat','glass']) for (const accent of palette) {
      root.className = mode;
      root.dataset.palette = accent;
      const y = Object.fromEntries(roles.map(k=>[k,light(k)]));
      const check = (fg,bg,limit=4.5) => {
        const ratio = Math.max(y[fg]/y[bg],y[bg]/y[fg]);
        const key = skin+'/'+theme, info = key+'/'+mode+'/'+accent+' '+fg+' on '+bg;
        pairs++;
        if (ratio < limit) failures[info] = +ratio.toFixed(2);
        minimum[key] = Math.min(minimum[key]??Infinity,ratio);
      };
      for (const bg of ['base','panel','fill','track','fill-down']) {
        for (const fg of ['ink','ink-2','ink-3','good','warn','bad','busy','hue-ink']) check(fg,bg);
      }
      check('on-hue','hue');
      check('on-live','live');
    }
  }
  return {failures,minimum,pairs};
}
