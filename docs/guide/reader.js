// 문서 자체의 목차·현재 장과 그림 확대만 담당한다.
(() => {
  const one = s => document.querySelector(s);
  const toc = one('#contents'), toggle = one('.bar button'), locationName = one('#where');
  const links = [...toc.querySelectorAll('a')];
  const sections = links.map(a => one(a.hash));
  const names = sections.map(s => s.querySelector('h2')?.lastChild.textContent || one('h1 small').textContent);
  const apps = [...document.querySelectorAll('.pack[id]')];
  const narrow = matchMedia('(max-width:999px)');
  let last = -1, queued = false;
  function current() {
    queued = false;
    let i = sections.findLastIndex(s => s.getBoundingClientRect().top <= Math.min(200,innerHeight*.25));
    if (i < 0) i = 0;
    const app = i===sections.length-1 && apps.findLast(p=>p.getBoundingClientRect().top<=155);
    const name = app ? names[i]+' · '+app.querySelector('h3').textContent : names[i];
    if (locationName.textContent!==name) locationName.textContent=name;
    if (last === i) return;
    last = i;
    links.forEach((a,j) => i===j ? a.setAttribute('aria-current','location') : a.removeAttribute('aria-current'));
    const r = links[i].getBoundingClientRect();
    if (!narrow.matches && (r.bottom > innerHeight || r.top < 0)) toc.scrollTop += r.top - innerHeight/2;
  }
  function update() { if (!queued) { queued = true; requestAnimationFrame(current); } }
  addEventListener('scroll',update,{passive:true});
  addEventListener('resize',update);
  document.fonts.ready.then(update);
  function menu(open) {
    toc.classList.toggle('open',open);
    toggle.setAttribute('aria-expanded',String(open));
    toggle.textContent = open ? '닫기' : '차례';
    if (open) {
      const active = toc.querySelector('a[aria-current]:not(.start)') || links[1];
      toc.scrollTop = Math.max(0,active.offsetTop - innerHeight*.28);
      active.focus({preventScroll:true});
    }
  }
  toggle.onclick = () => menu(!toc.classList.contains('open'));
  toc.onclick = e => { if (e.target.closest('a')) menu(false); };
  one('.bar a').onclick = () => menu(false);
  document.addEventListener('keydown', e => {
    if (e.key==='Escape' && toc.classList.contains('open')) { menu(false); toggle.focus(); }
  });
  narrow.addEventListener('change', () => menu(false));
  const modal = one('dialog'), area = one('.viewport'), fit = one('#fit');
  function scale(full) {
    const photo = area.firstElementChild;
    if (!photo) return;
    const im = photo.querySelector('img');
    const w = im.naturalWidth*(photo.classList.contains('map') ? 1480/1280 : 1);
    const h = im.naturalHeight*(photo.classList.contains('map') ? 910/800 : 1);
    const size = Math.min(w,area.clientWidth-28,(area.clientHeight-6)*w/h);
    photo.style.width = (full ? w : size) + 'px';
    area.classList.toggle('full',full);
    fit.textContent = full ? '화면에 맞추기' : '원래 크기';
    fit.hidden = size >= w-1;
    area.scrollTo((area.scrollWidth-area.clientWidth)/2,0);
  }
  for (const el of document.querySelectorAll('.shot,.map')) {
    el.addEventListener('click',() => {
      const photo = el.cloneNode(true);
      area.replaceChildren(photo);
      photo.setAttribute('aria-label',photo.querySelector('img').alt);
      modal.showModal();
      scale(false);
      photo.onclick = () => fit.click();
      photo.querySelector('img').decode().then(() => scale(false)).catch(()=>{});
    });
  }
  fit.onclick = () => scale(!area.classList.contains('full'));
  one('#close').onclick = () => modal.close();
  area.onclick = e => { if(e.target===area) modal.close(); };
  modal.onclose = () => area.replaceChildren();
  addEventListener('resize',() => { if(modal.open) scale(area.classList.contains('full')); });
})();
