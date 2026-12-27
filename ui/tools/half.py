"""셰이더(GLSL ES 3.0)에서 mediump로 셈하는 모든 연산의 결과를 16비트 실수로 깎는다.

휴대 기기의 칩은 mediump를 16비트로 셈하고 PC의 칩은 32비트로 셈한다. 깎은 셰이더를 PC에서 그리면 실물의 셈을 미리 볼 수 있다.
연산마다 깎으므로 실물보다 같거나 더 거칠다. glass.py의 '반정밀도'가 쓴다.
"""
import re

TOKEN = re.compile(r'\s+|//[^\n]*|(?P<number>\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)|(?P<word>[A-Za-z_]\w*)|(?P<mark>[-+*/<>=!]=|&&|\|\||<<|>>|[-+*/<>=!?:;,.(){}\[\]&|])')
FLOATS, INTS = {'float', 'vec2', 'vec3', 'vec4'}, {'int', 'uint', 'ivec2', 'ivec3', 'ivec4'}
PRECISION, STORAGE = {'highp', 'mediump', 'lowp'}, {'uniform', 'in', 'out', 'flat'}
LOGIC = {'||', '&&', '==', '!=', '<', '>', '<=', '>='}
LEVELS = [{'||'}, {'&&'}, {'|'}, {'&'}, {'==', '!='}, {'<', '>', '<=', '>='}, {'<<', '>>'}, {'+', '-'}, {'*', '/'}]
HEAD = """#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
highp float H(highp float x) {      // 가장 가까운 16비트 실수. 한가운데면 짝수 쪽이다.
  highp float a = abs(x);
  if (a >= 65520.) return x * 1e30 * 1e30;
  if (a < 6.103515625e-5) return roundEven(x * 16777216.) / 16777216.;
  highp uint b = floatBitsToUint(x);
  return uintBitsToFloat((b + 0xFFFu + ((b >> 13u) & 1u)) & 0xFFFFE000u);
}
highp vec2 H(highp vec2 v) { return vec2(H(v.x), H(v.y)); }
highp vec3 H(highp vec3 v) { return vec3(H(v.x), H(v.y), H(v.z)); }
highp vec4 H(highp vec4 v) { return vec4(H(v.x), H(v.y), H(v.z), H(v.w)); }
"""


class Shader:
    """읽으면서 바로 새 글을 쓴다. 식은 (글, 종류, 정밀도)다. 종류는 f(실수)·i(정수)·b(참거짓), 정밀도는 h·m·None(상수)."""

    def __init__(self, text):
        self.tokens, at = [], 0
        while at < len(text):
            found = TOKEN.match(text, at)
            assert found, f'모르는 글자: {text[at:at + 40]!r}'
            at = found.end()
            if found.lastgroup: self.tokens.append((found.lastgroup, found[found.lastgroup]))
        self.at = 0
        self.scopes = [{}]          # 이름 → (종류, 정밀도, 쓸 때마다 깎는가)
        self.functions = {}         # 이름 → (돌려주는 정밀도, 받는 정밀도들)
        self.returns = None
        self.fixed = False          # 바깥의 상수를 읽는 중. 함수를 부를 수 없는 자리다.
        self.cuts = 0

    def peek(self, ahead=0): return self.tokens[self.at + ahead][1] if self.at + ahead < len(self.tokens) else ''
    def take(self, want=None):
        text = self.peek()
        assert want in (None, text), f"'{want}' 자리에 '{text}'"
        self.at += 1
        return text
    def has(self, want):
        if self.peek() != want: return False
        self.at += 1
        return True

    def cut(self, text):
        if self.fixed: return text
        self.cuts += 1
        return f'H({text})'
    def store(self, value, precision):
        text, kind, own = value
        return self.cut(text) if kind == 'f' and precision == 'm' and own != 'm' else text
    def meet(self, value, precision):
        """상수에는 정밀도가 없어 함께 셈하는 상대의 것을 따른다. 셈하기 전에 깎인다."""
        text, kind, own = value
        return self.cut(text) if kind == 'f' and precision == 'm' and own is None else text
    @staticmethod
    def finest(*values):
        found = {p for _, kind, p in values if kind == 'f'}
        return 'h' if 'h' in found else 'm' if 'm' in found else None

    # 식
    def expression(self, level=0):
        if level == 0:
            test = self.expression(1)
            if not self.has('?'): return test
            yes = self.expression(); self.take(':'); no = self.expression(); own = self.finest(yes, no)
            return f'({test[0]} ? {self.meet(yes, own)} : {self.meet(no, own)})', yes[1], own
        if level > len(LEVELS): return self.unary()
        left = self.expression(level + 1)
        while self.peek() in LEVELS[level - 1]:
            mark = self.take(); right = self.expression(level + 1)
            precision = self.finest(left, right); text = f'({self.meet(left, precision)} {mark} {self.meet(right, precision)})'
            if mark in LOGIC: left = text, 'b', None
            elif precision: left = self.cut(text) if precision == 'm' else text, 'f', precision
            else: left = text, 'f' if 'f' in (left[1], right[1]) else 'i', None
        return left
    def unary(self):
        if self.peek() in ('-', '!'):
            mark = self.take(); text, *rest = self.unary()
            return f'({mark}{text})', *rest
        name = self.peek(); each = self.peek(1) == '[' and next((s[name][2] for s in reversed(self.scopes) if name in s), False)
        text, *rest = self.atom()
        while self.peek() in ('.', '['):
            if self.has('.'): text += '.' + self.take(); continue
            self.take('['); text += f'[{self.expression()[0]}]'; self.take(']')
            if each: text = self.cut(text)                       # 배열은 꺼낸 것을 깎는다
        return text, *rest
    def atom(self):
        group, text = self.tokens[self.at]
        self.at += 1
        if text == '(':
            inner = self.expression(); self.take(')')
            return inner
        if group == 'number': return text, 'i' if text.isdigit() else 'f', None
        if self.peek() != '(':
            if text.startswith('gl_'): return text, 'i' if text == 'gl_VertexID' else 'f', 'h'
            kind, precision, each = next(s[text] for s in reversed(self.scopes) if text in s)
            return self.cut(text) if each and self.peek() != '[' else text, kind, precision
        self.take('('); given = []
        while not self.has(')'): given.append(self.expression()); self.has(',')
        if text in self.functions:
            precision, wants = self.functions[text]
            return f'{text}({", ".join(self.store(v, p) for v, p in zip(given, wants))})', 'f', precision
        precision = self.finest(*given); call = f'{text}({", ".join(self.meet(v, precision) for v in given)})'
        if text in INTS or text == 'textureSize': return call, 'i', 'h' if text == 'textureSize' else None
        if text.startswith('texture'): precision = 'm'                               # 그림은 모두 mediump로 읽는다
        elif text in FLOATS and all(v[1] == 'i' for v in given): precision = 'h' if any(v[2] == 'h' for v in given) else None     # 적어 둔 정수는 상수와 같다
        return self.cut(call) if precision == 'm' else call, 'f', precision

    # 문장
    def precision(self): return 'h' if self.peek() in PRECISION and self.take() == 'highp' else 'm'
    def declare(self, each=False):
        constant, precision, type_ = self.has('const'), self.precision(), self.take()
        kind = 'f' if type_ in FLOATS else 'i' if type_ in INTS else type_
        self.fixed = constant and len(self.scopes) == 1
        each = kind == 'f' and precision == 'm' and (each or self.fixed)
        parts, names = [], {}
        while True:
            name = part = self.take()
            if self.has('['): part += f'[{self.take()}]'; self.take(']')
            if self.has('='): part += ' = ' + self.store(self.expression(), precision)
            parts.append(part); names[name] = self.scopes[-1][name] = kind, precision, each
            if not self.has(','): break
        self.take(';'); self.fixed = False
        return f'{"const " * constant}{type_} {", ".join(parts)};\n'
    def block(self):
        self.take('{'); self.scopes.append({}); out = '{\n'
        while not self.has('}'): out += self.statement()
        self.scopes.pop()
        return out + '}\n'
    def statement(self):
        word = self.peek()
        if word == '{': return self.block()
        if self.has('if'):
            self.take('('); test = self.expression()[0]; self.take(')')
            out = f'if ({test}) {self.statement()}'
            return out + f'else {self.statement()}' if self.has('else') else out
        if self.has('return'):
            out = self.store(self.expression(), self.returns); self.take(';')
            return f'return {out};\n'
        if self.has('discard'): return 'discard' + self.take(';') + '\n'
        if word in FLOATS | INTS | PRECISION | {'const', 'bool'}: return self.declare()
        target = self.take(); kind, precision, _ = next(s[target] for s in reversed(self.scopes) if target in s)
        while self.has('.'): target += '.' + self.take()
        mark = self.take(); value = self.expression(); self.take(';')
        if mark != '=': value = f'({target} {mark[0]} {self.meet(value, precision)})', kind, None
        return f'{target} = {self.store(value, precision)};\n'
    def function(self):
        self.returns, type_, name = self.precision(), self.take(), self.take()
        self.take('('); self.scopes.append({}); wants, given = [], []
        while not self.has(')'):
            precision, kind, one = self.precision(), self.take(), self.take()
            wants.append(precision); given.append(f'{kind} {one}'); self.has(',')
            self.scopes[-1][one] = 'f' if kind in FLOATS else 'i', precision, False
        self.functions[name] = self.returns, wants
        body = self.block(); self.scopes.pop()
        return f'{type_} {name}({", ".join(given)}) {body}'

    def run(self):
        out = ''
        while self.at < len(self.tokens):
            if self.has('precision'):
                while self.take() != ';': pass
                continue
            words = []
            while self.peek() in STORAGE: words.append(self.take())
            if words: out += ' '.join(words) + ' ' + self.declare('out' not in words)
            elif self.peek(2 + (self.peek() in PRECISION)) == '(': out += self.function()
            else: out += self.declare()
        return out


def shrink(source):
    """깎은 셰이더와 깎은 자리의 수"""
    head, rest = source.split('\n', 1)
    assert head == '#version 300 es', head
    shader = Shader(rest)
    return HEAD + shader.run(), shader.cuts
