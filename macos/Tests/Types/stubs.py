"""맥에서만 컴파일되는 코드의 형식을 다른 컴퓨터에서 볼 때 쓴다. scripts/test_macos.py --types가 부른다.

  stubs.py <받아 둔 문서> <만들 파일> <Swift 파일>…     쓴 이름의 선언을 애플의 공개 문서에서 찾아 빈 모듈 하나로 만든다
  stubs.py <받아 둔 문서> --imports <Swift 파일>…      쓴 이름이 든 모듈을 파일마다 들여왔는지 본다

처음에는 문서를 천 쪽 남짓 받는다. 받은 것은 다시 받지 않는다. 가장 낮은 macOS에 없는 것은 넣지 않는다. 문서의 선언은 이 컴퓨터에만 두고 나누지 않는다."""
import json
import os
import re
import sys
import subprocess
import collections
import concurrent.futures as cf
CACHE, out, files = sys.argv[1], sys.argv[2], sys.argv[3:]; DOC = 'https://developer.apple.com/tutorials/data'
for d in ('index', 'pages'): os.makedirs(os.path.join(CACHE, d), exist_ok=True)
MODULES = ['appkit', 'coregraphics', 'applicationservices', 'network', 'security', 'webkit', 'systemconfiguration', 'coreaudio', 'audiotoolbox', 'cryptokit', 'iokit', 'dnssd', 'corefoundation', 'quartzcore', 'coreservices']
TYPES = {'class', 'struct', 'enum', 'protocol'}
KEEP = {'Double', 'Int', 'Float', 'Bool', 'String', 'Data', 'Date', 'URL', 'UUID'}
def curl(url, f):
    if not os.path.exists(f) or os.path.getsize(f) < 50:
        r = subprocess.run(['curl', '-sSL', '--compressed', '-m', '40', '--retry', '2', '-A', 'Mozilla/5.0', '-g', '-w', '\n%{http_code}', url], capture_output=True)
        got, _, code = r.stdout.rpartition(b'\n')
        if code != b'200': return None
        open(f, 'wb').write(got)
    with open(f, encoding='utf8') as h: return json.load(h)
def page(path): return curl(DOC + path + '.json', os.path.join(CACHE, 'pages', re.sub(r'[^A-Za-z0-9_.()-]', '_', path[15:]) + '.json'))


class Node:
    def __init__(s, path, title, kind): s.path, s.title, s.kind = path, title, kind; s.up = path.rsplit('/', 1)[0]; s.kids = []; s.used = False; s.decl = None; s.more = []; s.doc = None; s.late = False
    @property
    def name(s):
        t = s.title
        if s.kind in TYPES or s.kind == 'typealias': return t.split('.')[-1]
        if s.kind == 'init': return 'init'
        m = re.search(r'(?:func|var|let|case|subscript)\s+(\w+)', t); return m.group(1) if m else t.split('(')[0]
nodes = {}
def load(m):
    d = curl(f'{DOC}/index/{m}', os.path.join(CACHE, 'index', m + '.json'))
    def walk(n):
        p, k = n.get('path'), n.get('type')
        if p and k not in ('module', 'collection', 'article', 'sampleCode', 'macro', 'associatedtype', 'groupMarker') and p.split('/')[2] in MODULES and p not in nodes: nodes[p] = Node(p, n['title'], k)
        for c in n.get('children', []): walk(c)
    for n in d['interfaceLanguages'].get('swift', []): walk(n)
for m in MODULES: load(m)
for n in nodes.values():
    if n.up in nodes: nodes[n.up].kids.append(n)
top = collections.defaultdict(list)
for n in nodes.values():
    if n.up not in nodes: top[n.name].append(n)

def code(f):
    """글과 설명을 지운 코드. 글 안의 //와 설명 안의 따옴표에 속지 않도록 한 번에 본다. 글에 끼워 넣은 식은 남긴다."""
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*', lambda m: ' '.join(re.findall(r'\\\((.*?)\)', m.group(0))) if m.group(0)[0] == '"' else '', open(f, encoding='utf8').read())

# ── 들여온 모듈 ──

GIVES = {'AppKit': {'appkit', 'corefoundation', 'coregraphics', 'quartzcore'}, 'Foundation': {'corefoundation'}, 'ApplicationServices': {'applicationservices', 'coregraphics', 'corefoundation', 'coreservices'}, 'Carbon': {'coreservices', 'corefoundation', 'applicationservices', 'coregraphics'},
         'WebKit': {'webkit', 'corefoundation'}, 'CoreGraphics': {'coregraphics', 'corefoundation'}, 'IOKit': {'iokit', 'corefoundation'}, 'Security': {'security', 'corefoundation'}, 'SystemConfiguration': {'systemconfiguration', 'corefoundation'}, 'CoreAudio': {'coreaudio', 'corefoundation'},
         'AudioToolbox': {'audiotoolbox', 'coreaudio', 'corefoundation'}, 'CryptoKit': {'cryptokit'}, 'Network': {'network', 'security'}, 'dnssd': {'dnssd'}, 'CoreFoundation': {'corefoundation'}}
# 문서의 차례에 없는 것은 이름의 앞머리로 안다. 둘에 맞으면 더 길게 맞는 쪽이다.
HAND = {'carbon': ['TIS', 'IsSecureEventInputEnabled', 'LMGetKbdType', 'cmdKey', 'kTIS'], 'iokit.hid': ['IOHID', 'kIOHID'],
        'iokit.hidsystem': ['IOHIDCheckAccess', 'IOHIDRequestAccess', 'kIOHIDRequestType', 'kIOHIDAccessType']}
if out == '--imports':
    bad = 0
    for f in files:
        t = code(f); own = set(re.findall(r'\b(?:class|struct|enum|func|let|var|protocol|typealias)\s+(\w+)', t)); names = set(re.findall(r'(?<![.\w])[A-Za-z_]\w*', t)) - own
        mods = re.findall(r'^import ([\w.]+)$', open(f, encoding='utf8').read(), re.M); have = set().union(*[GIVES.get(m.split('.')[0], set()) for m in mods]); miss = collections.defaultdict(set)
        for w in names:
            where = {n.path.split('/')[2] for n in top.get(w, [])}
            if len(w) > 3 and where and not where & have: miss['/'.join(sorted(where))].add(w)
        for w in names:
            at = max(((len(h), m) for m, heads in HAND.items() for h in heads if w.startswith(h)), default=None)
            if at and not any((x.lower() + '.').startswith(at[1] + '.') for x in mods): miss[at[1]].add(w)
        for m, ws in miss.items(): bad += 1; print(f'{os.path.basename(f)}: {m}를 들여오지 않았다. {" ".join(sorted(ws)[:12])}')
    sys.exit(bad > 0)

# ── 쓴 이름 ──

text = '\n'.join(map(code, files))
words = set(re.findall(r'[A-Za-z_]\w*', text))
# 이 프로그램이 스스로 적은 함수의 이름과 자리 이름. 선택할 수 있는 규약 가운데 무엇을 채웠는지 안다.
def labels(params):
    depth, part, parts = 0, '', []
    for c in params:
        if c in '([<{': depth += 1
        if c in ')]>}': depth -= 1
        if c == ',' and depth == 0: parts.append(part); part = ''
        else: part += c
    if part.strip(): parts.append(part)
    return tuple(p.strip().split(':')[0].split()[0] for p in parts)
def params(s, i):
    depth, j = 0, i
    while j < len(s):
        depth += (s[j] == '(') - (s[j] == ')'); j += 1
        if depth == 0: return s[i + 1:j - 1]
def kinds(ps): return tuple(re.sub(r'\bany\s+|@\w+\s*|\s+', '', p) for p in re.findall(r':\s*([^,()]+)', ps))
mine = {(m.group(1), labels(params(text, m.end() - 1)), kinds(params(text, m.end() - 1))) for m in re.finditer(r'\bfunc\s+(\w+)\(', text)}

HAVE = {'CGPoint', 'CGSize', 'CGRect', 'CGFloat', 'CGRectEdge'}
OWN = set(re.findall(r'\b[A-Z]\w+', ' '.join(re.findall(r'\bclass\s+\w+\s*:\s*([^{]*)\{', text))))   # 이 프로그램의 클래스가 따르는 규약
def swift(d):
    """문서에 적힌 선언들. 플랫폼이 여럿이면 macOS의 것. 끝난 뒤에 알려 주는 함수는 기다리는 모양(async)이 함께 적혀 있다."""
    all = [x for s in d.get('primaryContentSections', []) if s['kind'] == 'declarations' for x in s['declarations'] if 'swift' in x.get('languages', ['swift'])]
    return [x for x in all if 'macOS' in (x.get('platforms') or [])] or all[:1]
LEAST = (14, 0)   # Package.swift에 적은 가장 낮은 macOS
def late(d):
    """그 뒤의 macOS에서 생긴 것. 모듈에 넣지 않으므로 쓰면 형식 오류로 드러난다."""
    at = [x.get('introducedAt') for x in (d.get('metadata') or {}).get('platforms') or [] if x.get('name') == 'macOS']
    return bool(at and at[0]) and tuple(map(int, at[0].split('.')[:2])) > LEAST
pool = cf.ThreadPoolExecutor(8)
def need(ns):
    """쪽을 읽고, 선언에 나온 형식을 더 부른다."""
    todo = [n for n in dict.fromkeys(ns) if not n.used]
    for n in todo: n.used = True
    more = []
    for n, d in zip(todo, pool.map(lambda n: page(n.path), todo)):
        n.doc = d
        if d is None: print('문서 없음', n.path, file=sys.stderr); continue
        if late(d): n.late = True; continue
        found = swift(d); n.decl = found[0] if found else None; n.more = found[1:]
        refs = [t.get('identifier') for x in found for t in x.get('tokens', []) if t.get('identifier')]
        for r in d.get('relationshipsSections', []):
            if r.get('type') in ('inheritsFrom', 'conformsTo'): refs += r['identifiers']
        for r in refs:
            u = (d['references'].get(r) or {}).get('url')
            if not u: continue
            if u in nodes: more.append(nodes[u])
        if n.up in nodes: more.append(nodes[n.up])
    if more: need(more)
    return todo
def want(n):
    if n.kind == 'init': return True
    return n.name in words
need([n for name in words for n in top.get(name, [])])
while True:
    more = [k for n in nodes.values() if n.used and n.kind in TYPES for k in n.kids if not k.used and want(k) and k.kind != 'init']
    # 만드는 함수는 이 프로그램이 부르는 것만: 이름 뒤에 괄호가 오거나 .init을 쓰는 형식
    more += [k for n in nodes.values() if n.used and n.kind in TYPES for k in n.kids if not k.used and k.kind == 'init' and n.name in words]
    if not more: break
    need(more)

def rel(n, kind):
    r = []
    for s in (n.doc or {}).get('relationshipsSections', []):
        if s.get('type') == kind: r += [(n.doc['references'].get(i) or {}).get('title') or i.split('/')[-1] for i in s['identifiers']]
    return r
def ancestors(n):
    r = []
    while True:
        up = [x for x in (n.doc or {}).get('relationshipsSections', []) if x.get('type') == 'inheritsFrom']
        if not up: return r
        u = (n.doc['references'].get(up[0]['identifiers'][0]) or {}).get('url'); n = nodes.get(u)
        if n is None: return r
        r.append(n)
def key(n, t=None):
    t = t or (''.join(x['text'] for x in n.decl['tokens']) if n.decl else n.title)
    m = re.search(r'(?:func\s+(\w+)|(init)[?!]?)\s*(?:<[^>]*>)?\(', t)
    if m: return (m.group(1) or 'init', labels(params(t, m.end() - 1) or ''))
    return (n.name,)
def tidy(t):
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'@(?:nonobjc|objc(?:\([^)]*\))?|IBOutlet|IBInspectable|IBAction|discardableResult|NSCopying|NSManaged|UIApplicationMain|frozen|available\([^)]*\)|preconcurrency|warn_unqualified_access|inlinable|backDeployed\([^)]*\))\s*', lambda m: '@discardableResult ' if m.group(0).startswith('@discardableResult') else '', t)
    return defaults(t)
def defaults(t):
    """자리의 기본값을 뜻 없는 값으로 바꾼다. 문서의 기본값은 고르지 않은 이름일 수 있다."""
    m = re.search(r'(?:func\s+[^(]*|init[?!]?\s*(?:<[^>]*>)?)\(', t)
    if not m: return t
    i = m.end() - 1; inside = params(t, i); end = i + len(inside) + 2
    out, depth, cut = '', 0, False
    for c in inside:
        if c in '([<{': depth += 1
        if c in ')]>}': depth -= 1
        if c == ',' and depth == 0: cut = False
        if c == '=' and depth == 0: out += '= _any()'; cut = True
        if not cut: out += c
    return t[:i + 1] + out + ')' + t[end:]
def body(n, decl, up, proto):
    d = decl
    optional = re.search(r'\boptional\b', d) is not None; d = re.sub(r'\boptional\s+', '', d)
    if proto:
        if re.search(r'static func main\(\)', d): return None
        f = re.search(r'func\s+\w+\(', d); p = params(d, f.end() - 1) if f else ''
        if optional and (*key(n, decl), kinds(p or '')) not in mine: return None
        return d
    d = re.sub(r'\b(?:open|public|dynamic|weak|unowned\(unsafe\)|unowned|override|convenience|required|final|lazy|package)\s+', '', d)
    over = any(key(k) == key(n) and (k.kind == n.kind) for a in up for k in a.kids if k.used)
    if over and n.kind != 'init': return None
    if n.kind == 'init':
        if over or (key(n) == ('init', ()) and root(n)): d = 'override ' + d
        return 'public ' + d + ' { fatalError() }'
    static = re.search(r'\b(static|class)\s+(?=func|var|let|subscript)', d) is not None
    m = re.search(r'\b(?:var|let)\s+(\w+)\s*:\s*(.*)$', d)
    pre = 'override ' if over else ''
    if m and n.kind in ('property', 'var'):
        kind = m.group(2); setter = '{ get }' not in kind and not re.search(r'\blet\s', d)
        kind = re.sub(r'\{.*$', '', kind).strip(); head = d[:m.start()].strip()
        attr = ' '.join(re.findall(r'@\w+', head)).replace('@MainActor', '@preconcurrency @MainActor'); st = 'static ' if static else ''
        return f"{attr} public {pre}{st}var {m.group(1)}: {kind} {{ get {{ fatalError() }}{' set { fatalError() }' if setter and not kind.startswith('some ') else ''} }}".strip()
    return re.sub(r'(?:\b(static|class)\s+)?\b(func|subscript)\b', lambda m: f"public {pre}{(m.group(1) + ' ') if m.group(1) else ''}{m.group(2)}", d, count=1) + ' { fatalError() }'

def root(n):
    """NSObject에서 내려온 클래스인가"""
    c = nodes.get(n.up); return c is not None and c.kind == 'class' and any('NSObject' in rel(a, 'inheritsFrom') for a in [c] + ancestors(c))
FOREIGN = re.compile(r'\b(?:CIImage|CIColor|SKNode|FileWrapper|NSAppleEventDescriptor|CVImageSize|ColorResource|ImageResource|Color|CVPixelBuffer|CMTime)\b')
def emit(n, depth=0):
    pad = '    ' * depth
    raw = tidy(''.join(t['text'] for t in n.decl['tokens'])) if n.decl else None
    if raw is None: print('선언 없음', n.path, n.title, file=sys.stderr); return []
    if n.kind == 'typealias': return [pad + 'public ' + re.sub(r'^public\s+', '', raw)]
    if n.kind in ('func', 'var') and n.up not in nodes:
        t = body(n, raw, [], False)
        if n.kind == 'func' and '->' in t and '@discardableResult' not in t: t = '@discardableResult ' + t   # C의 함수는 돌려준 값을 버려도 된다.
        return [pad + t]
    if n.kind not in TYPES: return []
    conf = [c for c in rel(n, 'conformsTo')]; base = rel(n, 'inheritsFrom'); actor = '@preconcurrency @MainActor ' if '@MainActor' in raw else ''   # C에서 온 것은 화면 스레드 규칙을 아직 따르지 않는 코드에서도 부를 수 있다.
    kids = [k for k in n.kids if k.used and not k.late]
    lines = []; name = n.name
    raws = {k.path: tidy(''.join(t['text'] for t in k.decl['tokens'])) for k in kids if k.decl}
    seen = set()
    def members(proto):
        for k in sorted(kids, key=lambda k: k.path):
            if k.kind in TYPES or k.kind == 'typealias':
                lines.extend(emit(k, depth + 1)); continue
            if k.path not in raws: continue
            if k.kind == 'case' or k.name in ('hash', 'hashValue') or re.search(r'func\s*==', raws[k.path]): continue
            for raw in [raws[k.path]] + [tidy(''.join(t['text'] for t in x['tokens'])) for x in k.more]:
              if (k.kind, raw) in seen: continue
              seen.add((k.kind, raw))
              t = body(k, raw, ancestors(n) if n.kind == 'class' else [], proto)
              if t and FOREIGN.search(t): continue
              # 오브젝티브C의 함수는 돌려준 값을 버려도 된다.
              if t and n.kind == 'class' and ' func ' in t and '->' in t and '@discardableResult' not in t and n.path.split('/')[2] not in ('network', 'cryptokit'): t = '@discardableResult ' + t
              # 오브젝티브C의 클래스는 바깥에서 덮어쓸 수 있다.
              if t and n.kind == 'class' and k.kind != 'init' and n.path.split('/')[2] not in ('network', 'cryptokit') and ' static ' not in t and ' class ' not in t: t = t.replace('public ', 'open ', 1)
              if t: lines.append(pad + '    ' + t)
    if n.kind == 'protocol':
        known = [c for c in conf if c in used]
        members(True)
        return [pad + f"{actor}public protocol {name}{': ' + ', '.join(base_ for base_ in known) if known else ': AnyObject' if 'NSObjectProtocol' in base + conf or 'class' in raw else ''} {{"] + lines + [pad + '}']
    if n.kind == 'class':
        up = base[0] if base else None
        sup = [up] if up and (up in used or up in ('NSObject', 'NSResponder')) else ['NSObject'] if up else []
        sup += [c for c in conf if c in used and nodes_by_name[c].kind == 'protocol' and not any(c in rel(a, 'conformsTo') for a in ancestors(n))]
        members(False)
        if not sup and re.match(r'(?:CF|CG|AX|Sec|IO|MD)[A-Z]', name) and '.' not in n.title: sup = ['_CFObject']
        inits = any('init(' in l or 'init?(' in l for l in lines)
        if inits and (('NSObject' in base) or any('NSObject' in rel(a, 'inheritsFrom') for a in ancestors(n))) and not any('init()' in l for l in lines): lines.append(pad + '    public override init() { fatalError() }')
        extra = [] if inits else [pad + '    ' + ('public override init() { super.init() }' if sup and sup[0] == 'NSObject' else 'internal init(_stub: Void) {}' if not sup or sup == ['_CFObject'] else '')]
        return [pad + f"{actor}open class {name}{': ' + ', '.join(sup) if sup else ''} {{"] + [e for e in extra if e.strip()] + lines + [pad + '}']
    if n.kind == 'enum':
        m = re.search(r'enum\s+[\w.]+\s*:\s*(\w+)', raw); cases = [raws[k.path] for k in sorted(kids, key=lambda k: k.path) if k.kind == 'case' and k.path in raws]
        rk = next((k for k in n.kids if k.kind == 'init' and 'rawvalue' in (k.path + k.title).lower()), None)
        rt = m.group(1) if m else (re.search(r'rawValue:\s*(\w+)', rk.title).group(1) if rk else None)
        error = 'Error' in conf
        kids[:] = [k for k in kids if not (k.kind == 'init' and 'rawvalue' in (k.path + k.title).lower()) and k.name != 'rawValue']
        members(False)
        con = ([rt] if rt else []) + (['Error'] if error else []) + ([] if rt else [c for c in ('Equatable', 'Hashable') if c in conf])
        uniq = list(dict.fromkeys(cases)) or (['case _nothing'] if rt else [])
        if any('(' in c for c in uniq) and any(c in con for c in ('Equatable', 'Hashable')):
            lines.append(pad + '    public static func == (a: Self, b: Self) -> Bool { fatalError() }'); lines.append(pad + '    public func hash(into h: inout Hasher) {}')
        return [pad + f"public enum {name}{': ' + ', '.join(con) if con else ''} {{"] + [pad + '    ' + c for c in uniq] + lines + [pad + '}']
    # struct
    option = 'OptionSet' in conf; rk = next((k for k in n.kids if k.kind == 'init' and 'rawvalue' in (k.path + k.title).lower()), None)
    con = ['OptionSet'] if option else (['RawRepresentable', 'Hashable'] if rk and 'RawRepresentable' in conf else [c for c in ('Hashable', 'Equatable') if c in conf][:1])
    con += [c for c in ('ExpressibleByStringLiteral', 'ExpressibleByIntegerLiteral', 'CustomStringConvertible') if c in conf and False]
    head = []
    if rk and (option or 'RawRepresentable' in conf):
        rt = re.search(r'rawValue:\s*([\w.]+)', rk.title).group(1); opt = '?' if 'init?' in rk.title else ''
        head = [pad + f'    public let rawValue: {rt}', pad + f'    public init{opt}(rawValue: {rt}) {{ self.rawValue = rawValue }}']
        kids[:] = [k for k in kids if not (k.kind == 'init' and 'rawvalue' in (k.path + k.title).lower() and k.title.count(':') < 2) and k.name != 'rawValue']
    members(False)
    if not head and con: lines.append(pad + '    public static func == (a: Self, b: Self) -> Bool { fatalError() }'); ('Hashable' in con) and lines.append(pad + '    public func hash(into h: inout Hasher) {}')
    return [pad + f"public struct {name}{': ' + ', '.join(con) if con else ''} {{"] + head + lines + [pad + '}']

nodes_by_name = {}
for n in nodes.values():
    if n.used and not n.late and n.kind in TYPES: nodes_by_name.setdefault(n.title, n); nodes_by_name.setdefault(n.name, n)
used = set(nodes_by_name)
print(f'쓴 이름 {len(words)}, 고른 선언 {sum(n.used for n in nodes.values())}', file=sys.stderr)
with open(out, 'w', encoding='utf8', newline='\n') as f:
    f.write('// 애플의 공개 문서에 적힌 선언에서 만든 빈 모듈. 형식을 볼 때만 쓴다.\nimport Foundation\nimport Dispatch\n\n')
    met = {c for n in nodes.values() if n.used and n.kind == 'class' for c in rel(n, 'conformsTo')}
    for n in sorted((n for n in nodes.values() if n.used and not n.late and n.up not in nodes), key=lambda n: n.path):
        if n.name in HAVE: continue
        ls = emit(n); f.write('\n'.join(ls) + '\n')
        if n.kind == 'protocol' and n.name in met and n.name not in OWN:
            inner = [l for l in ls[1:-1] if re.match(r'    (?:@\w+ )*(?:mutating )?(?:static )?(?:func|var) ', l)]
            if inner:
                f.write(f'extension {n.name} {{\n')
                for l in inner:
                    l = re.sub(r'\b(func|var|static)\b', r'public \1', l, count=1)
                    f.write((re.sub(r'\{ get set \}', '{ get { fatalError() } set { fatalError() } }', l) if '{ get set }' in l else re.sub(r'\{ get \}', '{ fatalError() }', l) if '{ get }' in l else l + ' { fatalError() }') + '\n')
                f.write('}\n')
