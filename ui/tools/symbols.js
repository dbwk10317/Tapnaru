import {offGrid,toolbar} from './symbols-grid.ts'
import {draw,icon,symbol,keySymbol} from '../src/icons.ts'
import {models,tools,shared} from '../src/symbols/index.ts'
import {symbolName} from '../src/words/symbols.ts'
import registry from '../../contract/icons.json'

const ids = Object.keys(registry.icons)
const first = 'prev-cut play-reverse play-forward next-cut mark-in marker mark-out split undo ripple-cut fullscreen play-stop move rotate scale duplicate add hide frame edit-mode redo frame-all save extrude back forward find new-tab close-tab reload prev-tab next-tab reopen-tab address select-all emoji new-window copy paste cut window-last folder lock windows volume-up dictation capture library clock edit settings micOff micUnknown mute sequence frame-back frame-forward studio-mode timer speed-blade replay pause stop'.split(' ')
const sample = 'play-forward play-reverse prev-cut next-cut mark-in mark-out split undo redo save copy paste move rotate scale extrude bevel knife node-add still find window-left folder lock sequence play-stop studio-mode timer clock speed-blade'.split(' ')
const pairs = 'prev-cut play-reverse mark-in mark-out undo redo move rotate scale'.split(' ')
const original = 'prev-cut next-cut play-reverse play-forward play-pause mark-in mark-out marker split ripple-cut fullscreen frame frame-all undo redo move rotate scale duplicate add edit-mode hide save back forward find new-tab close-tab prev-tab next-tab reopen-tab reload address volume-up dictation capture windows copy select-all emoji new-window paste cut window-last folder lock'.split(' ')
const additions = [
  'gradient dodge-burn select-brush refine-edge marquee eyedropper paint-bucket brush-softer brush-harder',
  'path-node pen pencil shapes shape-builder corner-round stroke-thinner stroke-thicker colors-default',
  'layer-clip layer-unclip layer-merge layer-flatten group ungroup fit-screen sequence timer',
  'play-stop extend gap range-select speed-blade retime subtitles color-match export',
  'solo audio-expand crossfade dialogue studio-mode desktop-audio tab-search clear-move clear-rotate',
].map(row=>row.split(' '))
const families = [
  'frame-back prev-cut track-prev play-reverse',
  'ripple-start trim ripple-cut ripple-end',
  'still page-photo still-prev still-next',
  'node-add node-layer node-parallel node-next',
  'record broadcast screen-record replay',
  'layer-up folder-up step-out extrude',
  'undo back reload reopen-tab',
  'paste paste-plain clipboard transform-paste',
  'open folder-new folder-up folder',
  'move rotate scale maximize',
  'view-front view-right view-top edit-mode',
  'vertex edge face fill',
  'brush-draw brush-inflate brush-pinch brush-crease',
  'brush-clay brush-grab brush-smooth brush-scrape',
  'brush-snake mask mask-clear mask-invert',
  'find zoom-in zoom-out search-all',
  'new-tab prev-tab next-tab reopen-tab',
  'select-all select-invert deselect object-select',
  'layer-copy layer-new transform-copy transform-paste',
  'view-pie shading-pie mode-pie usage',
  'volume-up volume-down sound-off micOff',
  'play-pause play-stop pause stop',
  'clear-move clear-rotate clear-transform rotate',
  'brush select-brush refine-edge marquee',
  'gradient fill hue paint-bucket',
  'vertex path-node pen pencil',
  'brush-softer brush-harder stroke-thinner stroke-thicker',
  'shapes shape-builder group ungroup',
  'layer-clip layer-unclip layer-merge layer-flatten',
  'fit-screen fit window-last fullscreen',
  'extend gap range-select split',
  'solo audio-expand crossfade dialogue',
  'subtitles speed-blade retime export',
  'scene studio-mode desktop-audio color-match',
  'find file-find search-all tab-search',
  'sequence play-stop frame-forward studio-mode',
  'timer clock speed-blade replay',
]
const grid = document.querySelector('main')
const tag = (kind,cls='') => Object.assign(document.createElement(kind),{className:cls})
const view = (id,tool=false) => tool || !Object.hasOwn(models,id) ? icon(id) : symbol(id)
const label = id => Object.hasOwn(models,id) ? symbolName(id,'ko') : id
const surfaces = ['dark','light']
const samples = ['dark','light','silhouettes','pairs']
const list = (kind) => kind==='new' ? additions.flat() : kind==='pairs' ? pairs : samples.includes(kind) ? sample : kind==='compare' ? original : kind==='all' ? ids.concat(toolbar) :
  kind==='tools' ? toolbar : kind==='families' ? families.join(' ').split(' ') : first
window.show = ({kind,group}) => {
  grid.replaceChildren()
  grid.className = kind
  const names = group || list(kind)
  const ratio = kind==='compare'?1.4:kind==='large'?1.9:1
  function cell(id,theme,i,sizes){
    const box = tag('article',theme)
    const x = 20 + 238*(i%4) + 38, y = 78 + 238*(Math.floor(i/4)%3) + 38
    box.style.backgroundPosition = `${-x*ratio}px ${-y*ratio}px`
    box.style.backgroundSize = `${1280*ratio}px ${800*ratio}px`
    const tool = kind==='tools' || (kind==='all' && i>=ids.length)
    for (const size of sizes) {
      const art = view(id,tool)
      art.style.width = art.style.height = size + 'px'
      box.append(art)
    }
    if (['all','tools','new'].includes(kind)){
      const name=tag('span')
      name.textContent = tool ? id : label(id)
      box.append(name)
    }
    return box
  }
  if (kind==='new') {
    if (!group && (new Set(names).size!==45 || names.length!==45 || names.some(id=>!Object.hasOwn(models,id)))) {
      throw Error('추가 기호 45개 누락 또는 중복')
    }
    const rows = group ? Array.from({length:Math.ceil(group.length/9)},(_,i)=>group.slice(i*9,i*9+9)) : additions
    for (const theme of surfaces) {
      let index=0
      for (const row of rows) {
        const block=tag('section',theme)
        for (const id of row) block.append(cell(id,theme,index++,[72]))
        grid.append(block)
      }
    }
  } else if(samples.includes(kind)) {
    grid.className = 'sample ' + kind
    for(const [i,id] of names.entries()) {
      const item=cell(id,'',i,kind==='silhouettes'?[84,28]:[84])
      const name=tag('span')
      name.textContent=label(id)
      item.append(name)
      grid.append(item)
    }
  } else if(kind==='compare'){
    for(let i=0;i<names.length;i++){
      const item=tag('section')
      const old=tag('article','original')
      old.style.backgroundPosition=`${-210*(i%9)}px ${-182*Math.floor(i/9)}px`
      item.append(old,cell(names[i],'dark',i,[134.4]))
      grid.append(item)
    }
    const key=tag('aside')
    key.textContent='각 짝의 왼쪽은 본보기, 오른쪽은 새 기호입니다.'
    grid.append(key)
  } else {
    for (const theme of surfaces) {
      const block=tag('section',theme)
      for(const [i,id] of names.entries()) {
        const sizes = kind==='large'?[216]:kind==='small'?[28,32,46]:kind==='tools'?[28]:
          kind==='families'?[theme==='dark'?72:28]:kind==='all' && i>=ids.length?[32]:[72]
        block.append(cell(id,theme,i,sizes))
      }
      grid.append(block)
    }
  }
  return names.length
}
window.masks = () => {
  const key=keySymbol()
  key.update('grid')
  if(key.node.firstElementChild?.getAttribute('href')!=='#sd-model-grid' ||
     icon('grid').getAttribute('viewBox')!=='0 0 24 24') throw Error('grid')
  key.update('plus')
  key.update('constructor')
  if(key.node.firstElementChild?.getAttribute('href')!=='#sd-model-key' ||
     key.node.getAttribute('viewBox')!=='-4 -4 108 108') throw Error('fallback')
  const tool=icon('mic')
  for(const id of ['micOff','grid','micUnknown','play-forward','mute','__proto__','mic','plus','capture','check']){
    draw(tool,id)
    if(!tool.isEqualNode(icon(id))) throw Error('redraw '+id)
  }
  grid.className='masks'
  grid.replaceChildren(...ids.map(id=>symbol(id)),...toolbar.map(id=>icon(id)))
  return grid.childElementCount
}
window.bench = (initial) => {
  const keys=Array.from({length:12},()=>keySymbol())
  grid.replaceChildren(...keys.map(k=>k.node))
  grid.className='bench dark'
  const names=initial ? first.slice(0,47) : ids
  const runs=[]
  for(let j=0;j<42;j++){
    const start=performance.now()
    keys.forEach((k,i)=>k.update(names[(j*12+i)%names.length]))
    const end=performance.now()
    document.body.getBoundingClientRect()
    const layout=performance.now()
    if(j>=5)runs.push([end-start,layout-start])
  }
  return runs
}
window.entries = initial => initial ? first : ids.concat(Object.keys(tools))
window.measure = id => {
  const model = tools[id] || models[shared[id] || id]
  if (!model) throw Error('108 격자의 기호가 없음 ' + id)
  const axes = model.flatMap(([ink,d,w])=>offGrid(d,!!w || ink==='edge'))
  const img = tag('canvas')
  img.width = img.height = 480
  const ctx = img.getContext('2d')
  ctx.setTransform(4,0,0,4,40,40)
  ctx.lineCap=ctx.lineJoin='round'
  function part([ink,d,w,cut], color){
    ctx.save()
    if(cut) ctx.clip(new Path2D('M-150 -150H250V250H-150Z'+cut),'evenodd')
    ctx.fillStyle=ctx.strokeStyle=color
    const path = new Path2D(d)
    if (!w && ink!=='edge') ctx.fill(path,'evenodd')
    if (w || ink==='pane' || ink==='edge'){
      ctx.lineWidth = w || 2
      ctx.stroke(path)
    }
    ctx.restore()
  }
  for(const p of model) part(p,p[0]==='light'?'white':'#4d4d4d')
  const mass=img.toDataURL()
  let gap=null
  if(model.some(p=>p[3])){
    ctx.clearRect(-10,-10,120,120)
    for(const p of model) if(p[3]) part(p,'red')
    ctx.globalCompositeOperation='lighter'
    for(const p of model) if(!p[3]) part(p,'lime')
    gap=img.toDataURL()
  }
  return {mass,gap,axes,parts:model.length+(gap?2:0)}
}
