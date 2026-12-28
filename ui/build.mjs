/**
 * 화면을 묶는다.
 *
 *   node build.mjs             배포본: dist/deck(안드로이드), dist/host(Windows·macOS), dist/demo(브라우저에서 바로 여는 한 파일)
 *   node build.mjs --dev       개발용 통로(?dev=포트)를 포함한 dist/dev
 *
 * 코드가 부르는 그림은 src/glass/light.webp(빛의 지도) 하나다. JS에 'glass/light.webp'라고 적으면 배포본에 그대로 들어가고 체험판에는 데이터로 들어간다.
 * 배포본에는 외부 주소, 개발용 통로, 소스맵이 들어가지 않는다. 마지막에 스스로 검사하고 어긋나면 실패한다.
 */
import { build } from 'esbuild';
import { gzipSync } from 'node:zlib';
import ids from '../contract/packs.json' with { type: 'json' };
import product from '../contract/product.json' with { type: 'json' };
import { createHash } from 'node:crypto';
import { cp, mkdir, readFile, readdir, rm, stat, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const src = (p) => path.join(here, 'src', p);
const out = (p) => path.join(here, 'dist', p);
const fonts = path.join(here, '..', 'assets', 'fonts');
const dev = process.argv.includes('--dev');
const license = path.join(here, '..', 'LICENSE');
const credits = [await readFile(license, 'utf8'), await readFile(path.join(fonts, 'LICENSE.txt'), 'utf8')].join('\n');
if (credits.includes('-->')) throw new Error('라이선스에 HTML 주석을 닫는 문자열이 있습니다.');

const CSP = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'";
const LIMIT = { deck: 600_000, host: 340_000 };        // js + css, 압축 전 바이트
const PICTURES = { deck: 1_200_000, host: 0 };         // 그림 파일을 모두 더한 바이트

// 체험용 배열 전체를 한 번만 압축한다. APK와 단일 HTML은 같은 데이터를 오프라인으로 연다.
async function previews() {
  const packs = await Promise.all(ids.map(async id => {
    const file = path.join(here, '..', 'contract', 'packs', id + '.json');
    const { format, version, checked, ...pack } = JSON.parse(await readFile(file, 'utf8'));
    return pack;
  }));
  return JSON.stringify(gzipSync(JSON.stringify(packs), { level: 9 }).toString('base64'));
}

async function bundle(entry, target, development) {
  const result = await build({
    entryPoints: [src(entry)], bundle: true, write: false, outdir: out('.'), format: 'esm', target,
    minify: !development, legalComments: 'none', charset: 'utf8', define: { __DEV__: String(development) },
    plugins: [{ name: 'preview', setup(es) {
      es.onLoad({ filter: /[/\\]sim[/\\]pack-data\.ts$/ }, async () => ({ contents: await previews(), loader: 'json' }));
    } }],
    external: ['*.otf', '*.woff2', '*.webp'], logLevel: 'warning', loader: { '.svg': 'text' },
  });
  const pick = (ext) => result.outputFiles.find((f) => f.path.endsWith(ext))?.text ?? '';
  return { js: pick('.js'), css: pick('.css') };
}

/** 코드가 부르는 그림들. 빛의 지도는 한 바이트만 달라져도 못 쓰므로 무손실이 아니거나 사진 정보가 붙은 파일이면 실패한다. */
async function pictures(name, { js, css }) {
  const names = [...new Set([...`${css}\n${js}`.matchAll(/["'`(](?:\.\/)?((?:[\w-]+\/)+[\w-]+\.(?:webp|png|jpg|avif))["'`)]/g)].map((m) => m[1]))].sort();
  const problems = [];
  let bytes = 0;
  for (const n of names) {
    const data = await readFile(src(n)).catch(() => null);
    if (!data) { problems.push(`${n}: 없다`); continue; }
    if (data.toString('latin1', 0, 4) !== 'RIFF' || data.toString('latin1', 8, 16) !== 'WEBPVP8L') problems.push(`${n}: 무손실 WebP가 아니거나 다른 정보가 붙어 있다`);
    bytes += data.length;
  }
  if (bytes > PICTURES[name]) problems.push(`그림이 모두 ${bytes} > ${PICTURES[name]}`);
  if (problems.length) throw new Error(`${name} 그림\n  ${problems.join('\n  ')}`);
  return { names, bytes };
}

async function page(html, name, { js, css }, images, dir) {
  const text = await readFile(src(html), 'utf8');
  if (!text.includes('<!--head-->') || !text.includes('<!--body-->')) throw new Error(`${html}: <!--head-->와 <!--body--> 자리가 필요하다`);
  await rm(dir, { recursive: true, force: true });
  await mkdir(path.join(dir, 'fonts'), { recursive: true });
  await writeFile(path.join(dir, `${name}.js`), js);
  await writeFile(path.join(dir, `${name}.css`), css);
  await cp(fonts, path.join(dir, 'fonts'), { recursive: true });
  await cp(license, path.join(dir, 'LICENSE.txt'));
  for (const n of images) await cp(src(n), path.join(dir, n), { recursive: true });
  const connect = dev ? "; connect-src ws://127.0.0.1:*" : '';
  await writeFile(path.join(dir, 'index.html'), text
    .replace('<!--head-->', `<meta http-equiv="Content-Security-Policy" content="${CSP}${connect}">\n<link rel="stylesheet" href="${name}.css">`)
    .replace('<!--body-->', `<script type="module" src="${name}.js"></script>`));
}

/** 체험판. 글꼴과 그림까지 넣은 한 파일이라 폴더 없이 옮길 수 있다. */
async function single(html, { js, css }, images, file) {
  const text = await readFile(src(html), 'utf8');
  const names = [...new Set([...css.matchAll(/url\("?(?:\.\/)?fonts\/([^")]+)"?\)/g)].map((m) => m[1]))];
  for (const name of names) {
    const data = (await readFile(path.join(fonts, name))).toString('base64');
    css = css.replaceAll(new RegExp(`url\\("?(?:\\./)?fonts/${name.replaceAll('.', '\\.')}"?\\)`, 'g'), `url(data:font/${name.split('.').pop()};base64,${data})`);
  }
  for (const n of images) {
    const data = `data:image/webp;base64,${(await readFile(src(n))).toString('base64')}`;
    css = css.replaceAll(n, data); js = js.replaceAll(n, data);
  }
  const mark = await readFile(path.join(here, 'design', 'windows-32.svg'), 'base64');
  const title = product.name.replaceAll('&', '&amp;').replaceAll('<', '&lt;');
  const script = js.replaceAll('</script', '<\\/script');
  const hash = (s) => `'sha256-${createHash('sha256').update(s).digest('base64')}'`;
  const csp = `default-src 'none'; script-src ${hash(script)}; style-src ${hash(css)}; font-src data:; img-src data:; base-uri 'none'; form-action 'none'`;
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, text
    .replace('</head>', () => '<!--\n' + credits + '\n-->\n</head>')
    .replace('<title></title>', () => '<title>' + title + ' · Demo</title>')
    .replace('href="data:,"', 'href="data:image/svg+xml;base64,' + mark + '"')
    .replace('<!--head-->', () => `<meta http-equiv="Content-Security-Policy" content="${csp}">\n<style>${css}</style>`)
    .replace('<!--body-->', () => `<script type="module">${script}</script>`));
}

function inspect(name, { js, css }) {
  const problems = [];
  for (const [label, text] of [['js', js], ['css', css]]) {
    for (const m of text.matchAll(/(?:https?|wss?):\/\/[^\s"'`)]+/g)) {
      if (!m[0].startsWith('http://www.w3.org/')) problems.push(`${label}: 외부 주소 ${m[0]}`);
    }
    if (/\beval\(|new Function\(/.test(text)) problems.push(`${label}: 문자열 실행`);
    if (/sourceMappingURL/.test(text)) problems.push(`${label}: 소스맵`);
  }
  const bytes = Buffer.byteLength(js) + Buffer.byteLength(css);
  if (LIMIT[name] && bytes > LIMIT[name]) problems.push(`크기 ${bytes} > ${LIMIT[name]}`);
  if (problems.length) throw new Error(`${name}\n  ${problems.join('\n  ')}`);
  return bytes;
}

const entries = new Set(await readdir(src('.')));
for (const [name, target] of [['deck', ['chrome121']], ['host', ['chrome120', 'safari17']]]) {
  if (!entries.has(`${name}.ts`)) { console.log(`${name}: 아직 없음`); continue; }
  const code = await bundle(`${name}.ts`, target, dev);
  const art = await pictures(name, code);
  if (dev) { await page(`${name}.html`, name, code, art.names, out(`dev/${name}`)); console.log(`dev/${name}`); continue; }
  const bytes = inspect(name, code);
  await page(`${name}.html`, name, code, art.names, out(name));
  const file = out(`demo/${name === 'deck' ? 'Tablet' : 'Computer'}.html`);
  await single(`${name}.html`, code, art.names, file);
  console.log(`${name}: ${(bytes / 1024).toFixed(0)} KB, 그림 ${(art.bytes / 1024).toFixed(0)} KB, 체험판 ${((await stat(file)).size / 1048576).toFixed(1)} MB`);
}
