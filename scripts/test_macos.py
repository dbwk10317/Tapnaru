"""맥 프로그램을 Windows에서 시험한다. 맥에서는 bash macos/build.sh test를 쓴다.

    python scripts/test_macos.py              판단과 연동을 만들고 모두 시험한다
    python scripts/test_macos.py 이름 …        이름에 그 글이 든 시험만 돌린다
    python scripts/test_macos.py --crowd 3    모두 세 벌을 한꺼번에 돌려 붐빌 때만 떨어지는 것을 찾는다
    python scripts/test_macos.py --net        태블릿의 연결 시험을 이 서버에 한다
    python scripts/test_macos.py --types      맥에서만 컴파일되는 부분의 형식을 본다

Swift와 Microsoft의 C++ 도구, Windows SDK를 쓴다. 작업 공간의 tools/apps에 풀어 둔 것을 먼저 쓰고, 없으면 설치된 것을 쓴다.

--net은 태블릿 앱과 같은 연결 코드(Kotlin)를 TLS로 붙인다. 서버와 판단은 맥의 것 그대로이고, 맥에서는 운영체제가 하는 소켓과 TLS를 macos/Tests/Net/front.py가 맡는다. 자바 21이 필요하다.

--types는 이렇게 본다. 맥의 SDK는 맥에서만 쓸 수 있어 여기에 없다. 그래서 쓴 이름의 선언을 애플의 공개 문서에서 찾아 빈 모듈을 만들고, 그것으로 형식을 검사한다. macOS 14에 없는 기능을 쓰면 여기서 드러난다.
문서에 없는 선언은 macos/Tests/Types/Extra.swift에 적어 둔다. Windows의 Swift가 알지 못하는 표기가 든 Bridge.swift만 검사하지 못하고, 이름과 자리가 같은 Twin.swift로 바꿔 본다.
두 운영체제에 다 있는 C 함수는 Windows의 선언으로 풀린다. 맥에서도 형이 같은지 확인한 것(SAME)이 아니면 쓰지 못하게 한다.
"""
import os, re, shutil, subprocess, sys, time, xml.etree.ElementTree as tree
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root = Path(__file__).resolve().parent.parent; mac = root / 'macos'; apps = root.parent / 'tools' / 'apps'
lab = mac / '.build' / 'pc'; low, idle = 0x4000, 0x40          # 다른 일을 방해하지 않도록 우선순위를 낮춘다.

def newest(pattern): return max(apps.glob(pattern), default=None, key=lambda p: [int(n) for n in re.findall(r'\d+', p.name)])
def tools():
    """Swift를 돌릴 환경과, swiftc와 링커에 알려 줄 것"""
    env = dict(os.environ); swift, ms = newest('swift-*'), newest('msvc-*')
    if not swift or not ms: return env, [], []
    chain, runs, sdk = next(swift.glob('Toolchains/*/usr/bin')), next(swift.glob('Runtimes/*/usr/bin')), next(swift.glob('Platforms/*/Windows.platform/Developer/SDKs/Windows.sdk'))
    vc, kit = next(ms.glob('VC/Tools/MSVC/*')), ms / 'Windows Kits' / '10'; k = next((kit / 'Include').iterdir()).name
    libs = [vc / 'lib/x64', kit / f'Lib/{k}/ucrt/x64', kit / f'Lib/{k}/um/x64']
    env |= {'SDKROOT': str(sdk), 'VCToolsInstallDir': f'{vc}\\', 'VCToolsVersion': vc.name, 'VCINSTALLDIR': f'{ms / "VC"}\\', 'WindowsSdkDir': f'{kit}\\', 'WindowsSDKVersion': f'{k}\\', 'UniversalCRTSdkDir': f'{kit}\\', 'UCRTVersion': k,
            'VSCMD_ARG_TGT_ARCH': 'x64', 'VSCMD_ARG_HOST_ARCH': 'x64', 'INCLUDE': ';'.join(map(str, [vc / 'include'] + [kit / f'Include/{k}' / d for d in ('ucrt', 'shared', 'um', 'winrt')])), 'LIB': ';'.join(map(str, libs))}
    env['PATH'] = ';'.join(map(str, [chain, runs, vc / 'bin/Hostx64/x64', kit / f'bin/{k}/x64'])) + ';' + env['PATH']
    return env, ['-windows-sdk-root', str(kit), '-windows-sdk-version', k, '-visualc-tools-root', str(vc), '-visualc-tools-version', vc.name], [f'-libpath:{d}' for d in libs]
env, flags, links = tools()
def run(*what, cwd=mac, rank=low, **more):
    exe = shutil.which(str(what[0]), path=env['PATH']) or sys.exit(f'{what[0]}이(가) 없다. 맨 위의 설명을 본다.')
    r = subprocess.run([exe, *map(str, what[1:])], cwd=cwd, env=env | more, capture_output=True, creationflags=rank); return r.returncode, (r.stdout + r.stderr).decode('utf-8', 'replace').replace('\r\n', '\n')
def troubles(text): return list(dict.fromkeys(l for l in text.split('\n') if re.match(r'\S.*(error|warning): ', l) and 'The POSIX name' not in l))

# ── 돌려 보기 ──

def made():
    """시험할 실행 파일을 만든다."""
    begun = time.time(); print('만들고 있습니다.', flush=True)
    more = [x for f in flags for x in ('-Xswiftc', f)] + [x for f in links for x in ('-Xlinker', f)]
    build = ['swift', 'build', '--product', 'Trial', '--package-path', mac, '--scratch-path', lab, '--disable-sandbox', *more]; code, said = run(*build)
    if code: sys.exit('\n'.join(troubles(said)) or said[-3000:])
    # 만든 것이 놓이는 자리는 SwiftPM의 판마다 다르다. 폴더를 뒤지면 전에 만든 것을 집을 수 있다.
    code, where = run(*build, '--show-bin-path'); exe = Path(where.strip().split('\n')[-1]) / 'Trial.exe'
    if code or not exe.is_file(): sys.exit(f'만든 것을 찾지 못했다: {where[-600:]}')
    print(f'시험하고 있습니다. 만드는 데 {time.time() - begun:.0f}초', flush=True); return exe
def trials(names, copies):
    begun = time.time(); exe = made()
    if names: code, said = run(exe, *names); print(said, end=''); sys.exit(code)
    crowd = {'CROWD': '4'} if copies > 1 else {}
    # 여덟으로 나눠 나란히 돌린다. 프로세서를 모두 쓰는 것(9/8)은 남는 힘으로만 돌려 다른 시험이 밀리지 않게 한다.
    groups = [f'{i + 1}/8' for i in range(9)] * copies
    with ThreadPoolExecutor(len(groups)) as pool: parts = list(pool.map(lambda g: run(exe, g, rank=idle if g == '9/8' else low, **crowd)[1], groups))
    if copies == 1: parts.append(run(exe, '0/8')[1])          # 걸린 시간을 재는 것은 혼자 돈다.
    said = '\n'.join(parts); good = len(re.findall('^통과 ', said, re.M)); every = re.findall(r'Trials\.run\(".*', (mac / 'Tests/Trial/main.swift').read_text('utf-8')); alone = sum('alone: true' in l for l in every)
    want = (len(every) - alone) * copies + (alone if copies == 1 else 0)
    for m in re.finditer(r'^실패 (?!\d+건$).*(?:\n(?!통과|실패|모두).+)*', said, re.M): print(m.group(0))
    print(f'모두 {want}건 통과, {time.time() - begun:.0f}초' if good == want else f'{want}건 가운데 {good}건 통과'); sys.exit(good != want)

def net():
    exe, droid, jdk, begun = made(), root / 'android', newest('jdk-*'), time.time(); out = droid / 'host/build/test-results/net'; shutil.rmtree(out, ignore_errors=True)
    more = {'JAVA_HOME': str(jdk), 'GRADLE_USER_HOME': str(root.parent / 'tools' / 'cache' / 'gradle')} if jdk else {}
    java = jdk / 'bin/java.exe' if jdk else Path(os.environ['JAVA_HOME']) / 'bin/java' if 'JAVA_HOME' in os.environ else 'java'
    # 실행 파일과 앞에 줄 말을 |로 나눈다. gradlew.bat을 거치면 cmd가 |를 제 뜻으로 읽으므로 자바로 바로 부른다.
    code, said = run(java, '-jar', droid / 'gradle/wrapper/gradle-wrapper.jar', '--console=plain', '-q', ':host:net', '-Dos=macos', '-Dlab=' + '|'.join([sys.executable, '-Xutf8', str(mac / 'Tests/Net/front.py'), str(exe)]), cwd=droid, **more)
    cases = [c for f in out.glob('*.xml') for c in tree.parse(f).getroot().iter()]; ran, bad = [c for c in cases if c.tag == 'testcase'], [c for c in cases if c.tag == 'failure']
    for c in cases:
        if c.tag == 'system-out' and c.text: print(c.text.strip())
    for c in bad: print('실패', (c.get('message') or '')[:400])
    if not ran: print(said[-3000:])
    print(f'모두 {len(ran)}건 통과, {time.time() - begun:.0f}초' if ran and not bad and not code else f'{len(ran)}건 가운데 {len(bad)}건 실패'); sys.exit(code or not ran)

# ── 형식 보기 ──

APPLE = {'AppKit', 'ApplicationServices', 'AudioToolbox', 'Carbon', 'CoreAudio', 'CoreFoundation', 'CoreGraphics', 'CryptoKit', 'IOKit', 'Network', 'Security', 'SystemConfiguration', 'WebKit', 'dnssd', 'Darwin'}
def sources(m): return sorted((mac / 'Sources' / m).rglob('*.swift'))
def branches():
    """여기에서도 컴파일되는 부분 가운데 맥에서만 고르는 갈래. 여기에 쓴 이름도 껍데기에 있어야 한다."""
    out = []
    for f in sources('DeckCore') + sources('DeckHost'):
        keep = None
        for l in f.read_text('utf-8').split('\n'):
            if l.startswith('#if'): keep = 'os(Windows)' not in l
            elif l.startswith('#elseif'): keep = not keep and 'os(Windows)' not in l
            elif l.startswith('#else'): keep = not keep
            elif l.startswith('#endif'): keep = None
            elif keep: out.append(l)
    return '\n'.join(out) + '\n'
def like_mac(t):
    """맥에서 고를 갈래를 고르고, 애플의 모듈을 껍데기로 바꾼다."""
    t = re.sub(r'^((?:@preconcurrency )?import )([\w.]+)$', lambda m: m.group(1) + ('MacKit' if m.group(2).split('.')[0] in APPLE else m.group(2)), t, flags=re.M)
    t = re.sub(r'^import Foundation$', 'import Foundation; import MacKit', t, flags=re.M)      # 맥의 Foundation은 다윈과 CF를 함께 들여온다.
    t = re.sub(r'^#if canImport\((?:CryptoKit|Darwin)\)$', '#if true', t, flags=re.M); t = re.sub(r'^#if os\(Windows\)$', '#if false', t, flags=re.M)
    return t.replace('Foundation.rename(', 'MacKit.rename(').replace('.fileDescriptor', '.macDescriptor')
SAME = {'EINPROGRESS', 'EINTR', 'EPERM', 'O_CREAT', 'O_RDWR', 'SIGINT', 'SIGTERM', 'close', 'errno', 'exit', 'fflush', 'getpid', 'signal', 'stdout'}      # strlen은 맥에서 UInt를 돌려준다.
def signs(f): return {re.sub(r'\s+', ' ', x) for x in re.findall(r'^(?:    static )?(?:func|var) [^{=]*(?=\{)', f.read_text('utf-8'), re.M)}
def types():
    kit = mac / 'Tests' / 'Types'; out = mac / '.build' / 'types'; docs = root.parent / 'tools' / 'cache' / 'apple-docs' if apps.exists() else out / 'docs'; bad = 0
    shutil.rmtree(out / 'src', ignore_errors=True); (out / 'mod').mkdir(parents=True, exist_ok=True); docs.mkdir(parents=True, exist_ok=True)
    (out / 'branches.swift').write_text(branches(), 'utf-8', newline='\n'); thin = [f for f in sources('Deck') if f.name != 'Bridge.swift']
    for what in ((out / 'MacKit.swift', out / 'branches.swift', *thin), ('--imports', *sources('Deck'))):
        r = subprocess.run([sys.executable, '-W', 'ignore', '-X', 'utf8', kit / 'stubs.py', docs, *what], capture_output=True, encoding='utf-8'); said = r.stdout + r.stderr; bad += r.returncode
        if r.returncode or '없음' in said: print(said, end='')
    odd = signs(mac / 'Sources/Deck/Bridge.swift') ^ signs(kit / 'Twin.swift')
    if odd: bad += 1; print('Bridge.swift와 Twin.swift가 다르다:', *sorted(odd), sep='\n  ')
    base = ['swiftc', '-swift-version', '5', '-package-name', 'deck', *flags, '-I', out / 'mod']
    def build(name, files, *how):
        nonlocal bad; code, said = run(*base, *how, '-module-name', name, *files); seen = troubles(said)
        for l in seen[:40]: print(l.replace(str(out / 'src') + '\\', ''))
        bad += len(seen)
        if code: sys.exit(f'{name}: 형식 오류' if seen else said[-3000:])
    build('MacKit', [out / 'MacKit.swift', kit / 'Extra.swift'], '-suppress-warnings', '-emit-module', '-emit-module-path', out / 'mod' / 'MacKit.swiftmodule', '-parse-as-library')
    for m in ('DeckCore', 'DeckHost', 'Deck'):
        to = out / 'src' / m; to.mkdir(parents=True)
        for f in sources(m):
            if f.name != 'Bridge.swift': (to / f.name).write_text(like_mac(f.read_text('utf-8')), 'utf-8', newline='\n')
        if m == 'Deck': shutil.copy(kit / 'Twin.swift', to)
        build(m, sorted(to.iterdir()), *(['-typecheck'] if m == 'Deck' else ['-emit-module', '-emit-module-path', out / 'mod' / f'{m}.swiftmodule', '-parse-as-library']))
    ours = set(re.findall(r'typealias (\w+)', (out / 'MacKit.swift').read_text('utf-8') + (kit / 'Extra.swift').read_text('utf-8')))
    def foreign(m):
        """껍데기도 Swift의 것도 아닌, Windows에서 온 이름"""
        tree = run(*base, '-dump-ast', '-suppress-warnings', *([] if m == 'Deck' else ['-parse-as-library']), '-module-name', m, *sorted((out / 'src' / m).iterdir()))[1]
        # C에서 온 형의 이름은 선언의 출처가 나무에 적히지 않는다. 껍데기에 없는 것과, 두 운영체제에서 크기가 다른 것을 글에서 찾는다.
        text = re.sub(r'//.*|"(?:[^"\\\n]|\\.)*"', '', '\n'.join(f.read_text('utf-8') for f in sorted((out / 'src' / m).iterdir())))
        return {name for home, name in re.findall(r'decl="(\w+)\.\(file\)\.(\w+)', tree) if not re.match(r'(?:_Concurrency|_StringProcessing|Swift|Dispatch|MacKit)$|Foundation|Deck', home)} \
            | set(re.findall(r'\b(?:[a-z]\w*_t|C(?:Unsigned)?Long|CWideChar|CLongDouble)\b', text)) - ours
    with ThreadPoolExecutor(3) as pool: odd = set().union(*pool.map(foreign, ('DeckCore', 'DeckHost', 'Deck'))) - SAME
    if odd: bad += 1; print('맥에서 형이 같은지 확인하지 않은 C 이름:', *sorted(odd))
    print('형식이 맞는다' if not bad else f'고칠 것 {bad}가지'); sys.exit(bad > 0)

if __name__ == '__main__':
    args = sys.argv[1:]
    if '--types' in args: types()
    if '--net' in args: net()
    if args[:1] == ['--crowd']: trials([], int(args[1]))
    trials(args, 1)
