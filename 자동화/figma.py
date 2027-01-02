"""Figma를 읽어 비교하기 좋은 형태로 줄이고, 두 시점의 차이를 사람이 읽을 목록으로 만든다. 읽기만 한다."""
import gzip, json, re, time, urllib.error, urllib.parse, urllib.request
from collections import OrderedDict, defaultdict

class Problem(Exception):
    """사이트에 그대로 보여 줄 수 있는 오류"""

COMPONENTS = '20973:175655'          # 💕 컴포넌트 페이지
MAX_LINES = 200

# ---------- 읽기 ----------
def call(token, key, ids, version=None, depth=None):
    q = {'ids': ','.join(ids)}
    if version: q['version'] = version
    if depth: q['depth'] = depth
    req = urllib.request.Request(f'https://api.figma.com/v1/files/{key}/nodes?' + urllib.parse.urlencode(q), headers={'X-Figma-Token': token, 'Accept-Encoding': 'gzip'})
    for n in range(4):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b)
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get('Retry-After') or 0)
            print('figma', e.code, 'Retry-After', wait, flush=True)
            if e.code == 429:
                if wait > 180 or n == 3: raise Problem(f'Figma 읽기 한도에 걸렸어요. {max(1, round(wait / 60))}분 뒤에 다시 시도해 주세요.')
                time.sleep(max(wait, 15)); continue
            if e.code in (401, 403): raise Problem('Figma 토큰이 맞지 않거나 만료됐어요. 새로 만들어 GitHub Secrets의 FIGMA_TOKEN을 바꿔 주세요.')
            if e.code == 404: raise Problem('Figma 파일을 찾지 못했어요. 업무의 링크를 확인해 주세요.')
            if e.code in (400, 413) or n == 3: raise
            time.sleep(5 * (n + 1))
        except (TimeoutError, urllib.error.URLError, ConnectionError):
            if n: raise
            time.sleep(5)

def fetch(token, key, node, version=None, level=0):
    """한 번에 못 읽을 만큼 크면 자식별로 나눠 읽는다"""
    try:
        d = call(token, key, [node], version)['nodes'].get(node)
        if not d: raise Problem('링크의 페이지나 프레임을 찾지 못했어요. 삭제됐는지 확인해 주세요.')
        return d
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
        if level > 2: raise Problem('페이지가 너무 커서 읽지 못했어요. 작업하는 섹션이나 프레임 링크로 바꿔 주세요.')
        print('나눠 읽기', node, type(e).__name__, flush=True)
    d = call(token, key, [node], version, 1)['nodes'].get(node)
    if not d: raise Problem('링크의 페이지나 프레임을 찾지 못했어요.')
    kids = [c['id'] for c in d['document'].get('children', [])]; got = {}
    step = max(1, len(kids) // 6 + 1)
    for i in range(0, len(kids), step):
        part = kids[i:i + step]
        try: R = call(token, key, part, version)['nodes']
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError, ValueError): R = {k: fetch(token, key, k, version, level + 1) for k in part}
        for k, v in R.items():
            if not v: continue
            got[k] = v['document']
            for m in ('components', 'componentSets'): d.setdefault(m, {}).update(v.get(m) or {})
    d['document']['children'] = [got.get(k, c) for k, c in zip(kids, d['document'].get('children', []))]
    return d

# ---------- 줄이기 ----------
r1 = lambda v: round(v, 1) if isinstance(v, (int, float)) else v
def hexa(c, op=1):
    a = (c.get('a', 1) if c.get('a') is not None else 1) * op
    return '#' + ''.join('%02X' % round(c.get(k, 0) * 255) for k in 'rgb') + (f' {round(a * 100)}%' if a < .995 else '')
def paint(L):
    o = []
    for p in L or []:
        if p.get('visible') is False: continue
        op = p.get('opacity', 1)
        if p['type'] == 'SOLID': o.append(hexa(p['color'], op))
        elif p['type'] == 'IMAGE': o.append('이미지 ' + str(p.get('imageRef', ''))[:6])
        elif p.get('gradientStops'): o.append('그라디언트 ' + '→'.join(hexa(s['color'], op) for s in p['gradientStops']))
        else: o.append(p['type'].lower())
    return ', '.join(o)
def props(n, C, S):
    if n.get('visible') is False: return {'vis': '숨김'}
    s = {'vis': '보임'}; t = n['type']
    if n.get('opacity', 1) < .995: s['op'] = f"{round(n['opacity'] * 100)}%"
    if n.get('fills'): s['tx' if t == 'TEXT' else 'bg'] = paint(n['fills'])
    st = paint(n.get('strokes'))
    if st: s['line'] = f"{st} {r1(n.get('strokeWeight', 1))}px"
    R = n.get('rectangleCornerRadii')
    if R and len(set(R)) > 1: s['rad'] = ' '.join(str(r1(x)) for x in R)
    elif R or n.get('cornerRadius'): s['rad'] = str(r1(R[0] if R else n['cornerRadius']))
    fx = [f"{e['type'].lower()} {r1(e.get('radius', 0))}" for e in n.get('effects') or [] if e.get('visible') is not False]
    if fx: s['fx'] = ', '.join(fx)
    if n.get('layoutMode') in ('HORIZONTAL', 'VERTICAL', 'GRID'):
        s['dir'] = {'HORIZONTAL': '가로', 'VERTICAL': '세로', 'GRID': '격자'}[n['layoutMode']]
        s['gap'] = '자동' if n.get('primaryAxisAlignItems') == 'SPACE_BETWEEN' else f"{r1(n.get('itemSpacing', 0))}px"
        s['pad'] = ' '.join(str(r1(n.get(k, 0))) for k in ('paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft'))
    if t == 'TEXT':
        f = n.get('style') or {}
        s['txt'] = re.sub(r'\s+', ' ', n.get('characters', '')).strip()
        s['fs'] = f"{r1(f.get('fontSize'))}px"; s['fw'] = str(f.get('fontStyle') or f.get('fontWeight') or '')
        s['ff'] = f.get('fontFamily') or ''
        if f.get('lineHeightUnit') and f['lineHeightUnit'] != 'INTRINSIC_%': s['lh'] = f"{r1(f.get('lineHeightPx'))}px"
        s['al'] = {'CENTER': '가운데', 'RIGHT': '오른쪽', 'JUSTIFIED': '양쪽'}.get(f.get('textAlignHorizontal'), '왼쪽')
    if t == 'INSTANCE':
        c = C.get(n.get('componentId')) or {}; S_ = S.get(c.get('componentSetId')) or {}
        s['cid'] = n.get('componentId'); s['set'] = S_.get('name') or c.get('name') or ''; s['var'] = c.get('name') if S_ else ''
    b = n.get('absoluteBoundingBox') or {}
    for k, z in (('width', 'Horizontal'), ('height', 'Vertical')):
        if b.get(k) is not None and t != 'TEXT': s[k[0]] = r1(b[k]); s[k[0] + 's'] = n.get('layoutSizing' + z) or 'FREE'
    return s
def shrink(d, comps=False):
    C, S, T = d.get('components') or {}, d.get('componentSets') or {}, OrderedDict()
    def inner(n, ids, out):
        for c in n.get('children') or []:
            if c['id'] in ids: out[c['id'].split(';', 1)[-1]] = [c['name'], c['type'], props(c, C, S)]
            inner(c, ids, out)
    def walk(n, parent, inside):
        on = inside or not comps or n['type'] == 'COMPONENT'
        if on or n['type'] in ('COMPONENT_SET', 'SECTION'):
            e = T[n['id']] = {'p': parent, 't': n['type'], 'n': n['name'], 's': props(n, C, S)}
            if n['type'] == 'INSTANCE' and n.get('visible') is not False:
                ids = {o['id'] for o in n.get('overrides') or [] if o['id'] != n['id']}
                if ids:
                    e['o'] = {}; inner(n, ids, e['o'])
        if n['type'] != 'INSTANCE' and n.get('visible') is not False:
            for c in n.get('children') or []: walk(c, n['id'], on)
    root = d['document']
    if root['type'] in ('CANVAS', 'PAGE'):
        for c in root.get('children') or []: walk(c, root['id'], False)
    else: walk(root, '', False)
    return T
def snapshot(token, key, node, version=None):
    a = shrink(fetch(token, key, node, version)); print('작업 범위', len(a), flush=True)
    b = shrink(fetch(token, key, COMPONENTS, version), True); print('컴포넌트', len(b), flush=True)
    return {'v': 3, 'page': a, 'comp': b}

# ---------- 비교 ----------
AUTO = re.compile(r'^(frame|group|rectangle|ellipse|vector|line|slot|union|subtract|intersect|exclude|polygon|star|image|arrow|instance)?[\s_-]*\d*$', re.I)
KIND = {'TEXT': '글자', 'RECTANGLE': '사각형', 'ELLIPSE': '원', 'VECTOR': '아이콘', 'BOOLEAN_OPERATION': '아이콘', 'LINE': '선', 'INSTANCE': '컴포넌트'}
LABEL = OrderedDict(vis='표시', txt='문구', set='컴포넌트', tx='글자색', bg='배경색', line='테두리', rad='모서리', op='투명도', fx='효과', dir='배치 방향', gap='간격', pad='안쪽 여백(위 오 아 왼)', fs='글자 크기', fw='글자 굵기', ff='글꼴', lh='줄 높이', al='정렬', w='너비', h='높이')
short = lambda s, n=26: s if len(s) <= n else s[:n - 1] + '…'
quote = lambda s: f'“{short(s)}”'
def options(v): return OrderedDict((a.strip(), b.strip()) for a, _, b in (x.partition('=') for x in (v or '').split(',')) if b)
class View:
    def __init__(self, T):
        self.T = T; self.kids = defaultdict(list)
        for k, e in T.items(): self.kids[e['p']].append(k)
    def screen(self, k):
        last = k
        while k in self.T:
            e = self.T[k]
            if e['t'] == 'COMPONENT': return k
            if e['p'] not in self.T or self.T[e['p']]['t'] == 'SECTION': return k
            last = k = e['p']
        return last
    def text(self, k):
        e = self.T[k]
        if e['t'] == 'TEXT': return e['s'].get('txt', '')
        for o in (e.get('o') or {}).values():
            if o[2].get('txt'): return o[2]['txt']
        for c in self.kids[k]:
            t = self.text(c)
            if t: return t
        return ''
    def name(self, k, up=True):
        e = self.T[k]
        if e['t'] == 'TEXT': return quote(e['s'].get('txt') or e['n'])
        if e['t'] == 'INSTANCE' and e['s'].get('set'):
            t = self.text(k); return short(e['s']['set'].strip(), 30) + (f' {quote(t)}' if t else '')
        if not AUTO.match(e['n'].strip()): return short(e['n'].strip(), 34)
        t = self.text(k)
        if t: return f'{quote(t)} 영역'
        p = e['p']; s = self.screen(k)
        while up and p in self.T and p != s:
            if not AUTO.match(self.T[p]['n'].strip()): return f"{short(self.T[p]['n'].strip(), 24)} 안 {KIND.get(e['t'], '영역')}"
            p = self.T[p]['p']
        return KIND.get(e['t'], '영역')
    def title(self, k):
        e = self.T[k]; n = e['n'].strip()
        if not AUTO.match(n): return n
        p = e['p']
        while p in self.T:
            if self.T[p]['t'] == 'SECTION' and not AUTO.match(self.T[p]['n'].strip()): return self.T[p]['n'].strip()
            p = self.T[p]['p']
        t = self.text(k); return f'{quote(t)} 화면' if t else '이름 없는 화면'
    def section(self, k):
        p = self.T[k]['p']
        while p in self.T:
            if self.T[p]['t'] == 'SECTION' and not AUTO.match(self.T[p]['n'].strip()): return self.T[p]['n'].strip()
            p = self.T[p]['p']
        return ''
    def has(self, k, t):
        return any(self.T[c]['t'] == t or self.has(c, t) for c in self.kids[k])
    def label(self, k, hid=True):
        """시안 위에 놓은 제목·설명처럼 화면이 아닌 작은 요소"""
        e = self.T[k]; s = e['s']
        return e['p'] in self.T and e['t'] not in ('COMPONENT', 'INSTANCE') and (e['t'] == 'TEXT' or (hid and s.get('vis') == '숨김') or (s.get('w') or 0) < 300 or ((s.get('h') or 0) < 500 and not self.has(k, 'INSTANCE')))
    def device(self, k):
        w = self.T[k]['s'].get('w') or 0
        return '모바일' if w <= 500 else '태블릿' if w <= 1100 else 'PC'
def pdiff(a, b, big=False):
    """값이 달라진 속성만 [(이름, 이전, 이후)]"""
    out = []
    if a.get('vis') != b.get('vis'): return [('표시', a.get('vis'), b.get('vis'))]
    if a.get('vis') == '숨김': return []
    swap = a.get('cid') != b.get('cid')
    if swap:
        x, y = options(a.get('var')), options(b.get('var'))
        if a.get('set') == b.get('set') and x and y:
            d = [('옵션 ' + k, x.get(k), y.get(k)) for k in OrderedDict.fromkeys([*x, *y]) if x.get(k) != y.get(k)]
            out += d or [('컴포넌트', '이전 원본', '새 원본')]
        else: out.append(('컴포넌트', ' / '.join(filter(None, (a.get('set'), a.get('var')))) or None, ' / '.join(filter(None, (b.get('set'), b.get('var')))) or None))
        return out
    for k, l in LABEL.items():
        if k in ('vis', 'set'): continue
        x, y = a.get(k), b.get(k)
        if x == y: continue
        if k in 'wh':
            if big or x is None or y is None or abs(x - y) <= 1 or not {a.get(k + 's'), b.get(k + 's')} <= {'FIXED', 'FREE'}: continue
            x, y = f'{x}px', f'{y}px'
        out.append((l, x if x not in (None, '') else '없음', y if y not in (None, '') else '없음'))
    return out
def edits(A, B, comp=False):
    """화면 id → [(요소 이름, 속성, 이전, 이후)], 새 화면, 지운 화면, 위치만 바뀐 수"""
    a, b = View(A), View(B); per = OrderedDict(); quiet = 0
    ok = lambda V, k: V.T[k]['t'] not in ('SECTION', 'COMPONENT_SET')
    rm, ad = [k for k in A if k not in B and ok(a, k)], [k for k in B if k not in A and ok(b, k)]
    rs, as_ = set(rm), set(ad); gone = [k for k in rm if a.screen(k) == k]; fresh = [k for k in ad if b.screen(k) == k]
    put = lambda s, *x: per.setdefault(s, []).append(x)
    # 지웠다가 같은 것을 다시 만든 요소는 이어서 비교한다
    sig = lambda V, k: (V.screen(k), V.T[k]['t'], V.T[k]['n'], V.T[k]['s'].get('txt'), V.T[k]['s'].get('set'))
    pool = defaultdict(list); pair = {}
    for k in ad:
        if b.screen(k) not in as_: pool[sig(b, k)].append(k)
    for k in rm:
        if a.screen(k) in rs: continue
        L = pool.get(sig(a, k))
        if L: pair[k] = L.pop(0)
    # 지우고 같은 이름으로 다시 놓은 화면도 이어서 비교한다
    def match(k, q):
        pair[k] = q; L = defaultdict(list)
        for c in b.kids[q]: L[(B[c]['t'], B[c]['n'])].append(c)
        for c in a.kids[k]:
            M = L.get((A[c]['t'], A[c]['n']))
            if M: match(c, M.pop(0))
    if not comp:
        L = defaultdict(list)
        for q in fresh:
            if not AUTO.match(B[q]['n'].strip()) and not b.label(q): L[(B[q]['n'].strip(), b.device(q))].append(q)
        for k in gone:
            M = L.get((A[k]['n'].strip(), a.device(k)))
            if M: match(k, M.pop(0))
        rs -= set(pair); as_ -= set(pair.values()); gone = [k for k in gone if k not in pair]; fresh = [k for k in fresh if k not in set(pair.values())]
    twin = set(pair.values())
    for k in A:
        q = k if k in B else pair.get(k)
        if q is None or not ok(a, k): continue
        x, y = A[k], B[q]; s = b.screen(q)
        d = pdiff(x['s'], y['s'], big=q == s and not comp)
        nm = b.name(q) if not any(l == '문구' for l, _, _ in d) else a.name(k)
        for l, f, t in d: put(s, l if l == '문구' or (comp and q == s) else f'{nm} {l}', f, t)
        if x['s'].get('cid') != y['s'].get('cid') and y['t'] == 'INSTANCE':
            u, w = a.text(k), b.text(q)
            if u and w and u != w: put(s, f"{short(y['s'].get('set') or y['n'], 24)} 문구", u, w)
        if x['s'].get('cid') == y['s'].get('cid') and x['s'].get('vis') == y['s'].get('vis') == '보임':
            U, W = x.get('o') or {}, y.get('o') or {}
            for i in OrderedDict.fromkeys([*U, *W]):
                u, w = U.get(i), W.get(i)
                if not u or not w:
                    v = u or w; t = v[2].get('txt')
                    if t: put(s, f"{short(y['s'].get('set') or y['n'], 24)} 문구", t if u else '컴포넌트 기본 문구', t if w else '컴포넌트 기본 문구')
                    elif v[2].get('vis') == '숨김': put(s, f"{b.name(q)} 안 {short(v[0], 20)} 표시", '숨김' if u else '보임', '숨김' if w else '보임')
                    else: put(s, f"{b.name(q)} 안 {short(v[0], 20)}", '따로 고친 값' if u else '컴포넌트 기본값', '따로 고친 값' if w else '컴포넌트 기본값')
                    continue
                for l, f, t in pdiff(u[2], w[2], big=True):
                    put(s, f"{short(y['s'].get('set') or y['n'], 24)} 문구" if l == '문구' else f"{b.name(q)} 안 {short(w[0], 20)} {l}", f, t)
    for V, L, bag, new in ((a, rm, rs, 0), (b, ad, as_, 1)):
        for k in L:
            if V.screen(k) in bag or V.T[k]['p'] in bag or k in (twin if new else pair): continue
            if V.T[k]['s'].get('vis') == '숨김': continue
            s = V.screen(k); s = s if new else pair.get(s, s); n = V.name(k)
            put(s, '추가' if new else '삭제', None if new else n, n if new else None)
    return a, b, per, fresh, gone
def tidy(v): return re.sub(r'(?<![\d.])(\d+)\.0(?=px|\s|$)', r'\1', v) if isinstance(v, str) else v
def draft(old, new):
    items, used = [], 0
    def add(title, screens, lines):
        nonlocal used
        # 이름 없는 묶음의 추가·삭제는 알아볼 수 없어서 뺀다
        lines = [(tidy(l), tidy(f), tidy(t)) for l, f, t in lines if not (l in ('추가', '삭제') and (f or t) == '영역')]
        spec = [{'label': l, **({} if f is None else {'from': f}), **({} if t is None else {'value': t})} for l, f, t in lines]
        spec = [x for i, x in enumerate(spec) if x not in spec[:i]]
        if not spec: return
        room = MAX_LINES - used; used += len(spec)
        if room > 0: items.append({'id': f'i{len(items) + 1}', 'title': title, 'screens': screens, 'spec': spec[:room]})
    a, b, per, fresh, gone = edits(old['page'], new['page'])
    where = lambda V, k: {'no': short(V.title(k), 40), 'device': V.device(k), 'node': k}
    # 섹션을 통째로 복사해 두었거나 그 복사본을 지운 것은 화면 추가·삭제로 세지 않는다
    def copied(V, k, other):
        top = None; p = V.T[k]['p']
        while p in V.T:
            if V.T[p]['t'] == 'SECTION' and p not in other.T: top = p
            p = V.T[p]['p']
        return top and any(e['t'] == 'SECTION' and q != top and e['n'] == V.T[top]['n'] and q in other.T for q, e in V.T.items()) and V.T[top]['n'].strip()
    dup = OrderedDict()
    for V, O, L, t in ((b, a, fresh, '섹션을 통째로 복사한'), (a, b, gone, '섹션의 복사본을 지우며 없어진')):
        for k in list(L):
            n = copied(V, k, O)
            if n:
                L.remove(k)
                if not V.label(k): dup[(n, t)] = dup.get((n, t), 0) + 1
    # 시안 위에 놓은 제목·설명만 고친 것은 화면 변경이 아니므로 뺀다
    memo = [k for k in per if (b if k in b.T else a).label(k, False)]
    for k in memo: per.pop(k)
    # 화면마다 변경·추가·삭제를 적어 둔다. 줄 수 제한과 상관없이 모두 남긴다
    frames = [{**where(b if k in b.T else a, k), 'change': c} for c, L in (('변경', list(per)), ('추가', [k for k in fresh if not b.label(k)])) for k in L] + [{**where(a, k), 'change': '삭제'} for k in gone if not a.label(k)]
    # 공통 컴포넌트를 먼저 적는다
    ca, cb, cper, cnew, cgone = edits(old['comp'], new['comp'], True); N = new['comp']; sets = OrderedDict()
    full = lambda V, k: V.T[V.T[k]['p']]['n'] if V.T.get(V.T[k]['p'], {}).get('t') == 'COMPONENT_SET' else V.T[k]['n']
    users = defaultdict(set)
    for k, e in N.items():
        if e['s'].get('cid'): users[e['s']['cid']].add(cb.screen(k))
    for k, L in cper.items(): sets.setdefault(full(cb if k in N else ca, k), []).append((k, L))
    for name, V in sets.items():
        reach = {k for k, _ in V}; todo = list(reach)
        while todo:
            for u in users.get(todo.pop(), ()):
                if u not in reach: reach.add(u); todo.append(u)
        hit = OrderedDict.fromkeys(b.screen(k) for k, e in new['page'].items() if e['s'].get('cid') in reach)
        by = OrderedDict()
        for k, L in V:
            for x in OrderedDict.fromkeys(L): by.setdefault(x, []).append(k)
        total = len(V); lines = []
        for (l, f, t), ks in by.items():
            var = N[ks[0]]['n'] if ks[0] in N else ''
            lines.append((l + (f' ({short(var, 40)})' if len(ks) == 1 and total > 1 and "=" in var else f' ({len(ks)}개 옵션)' if len(ks) < total else ''), f, t))
        top = V[0][0]; add('공통: ' + name.strip(), [{'no': '원본', 'device': f'컴포넌트, 쓰는 화면 {len(hit)}개', 'node': top}] + [where(b, k) for k in hit], lines)
    for V, L, t in ((cb, cnew, 1), (ca, cgone, 0)):
        g = OrderedDict()
        for k in L: g.setdefault(full(V, k), []).append(k)
        for n, ks in g.items():
            v = f"{len(ks)}개 옵션" if '=' in V.T[ks[0]]['n'] else n.strip()
            add('공통: ' + n.strip(), [{'no': '원본', 'device': '컴포넌트', 'node': ks[0]}] if t else [], [('추가된 컴포넌트', None, v) if t else ('삭제된 컴포넌트', v, None)])
    # 여러 화면에서 똑같이 바뀐 것은 한 번만 적는다
    at = OrderedDict()
    for s, L in per.items():
        for x in OrderedDict.fromkeys(L): at.setdefault(x, []).append(s)
    group = OrderedDict()
    for x, S in at.items(): group.setdefault(tuple(S), []).append(x)
    for S, L in group.items():
        V = [(b if k in b.T else a, k) for k in S]; T = list(OrderedDict.fromkeys(v.title(k) for v, k in V))
        add(T[0] if len(T) == 1 else f'{T[0]} 외 {len(T) - 1}곳', [where(v, k) for v, k in V], L)
    # 새 화면과 지운 화면은 섹션마다 한 번에 적는다
    small = 0
    for V, L, new_ in ((b, fresh, 1), (a, gone, 0)):
        g = OrderedDict()
        for k in L:
            if V.label(k): small += 1
            else: g.setdefault(V.section(k) or V.title(k), []).append(k)
        for t, ks in g.items():
            names = OrderedDict()
            for k in ks: names.setdefault(f'{short(V.title(k), 44)} ({V.device(k)})', []).append(k)
            v = [n + (f' {len(x)}개' if len(x) > 1 else '') for n, x in names.items()]
            add(t, [where(V, k) for k in ks] if new_ else [], [('새 화면', None, x) if new_ else ('삭제된 화면', x, None) for x in v])
    note = f'바뀐 곳이 많아 {MAX_LINES}줄까지만 보여요. 나머지 {used - MAX_LINES}줄은 빠졌어요.' if used > MAX_LINES else ''
    if small or memo: note = (note + f' 시안 위 제목·설명 같은 작은 요소 {small + len(memo)}개의 변경은 적지 않았어요.').strip()
    for (n, t), c in dup.items(): note = (note + f" '{short(n, 24)}' {t} 화면 {c}개는 뺐어요.").strip()
    names = list(OrderedDict.fromkeys(x['title'] for x in items))
    return {'summary': short(', '.join(names[:3]), 70) + (f' 외 {len(names) - 3}건' if len(names) > 3 else ''), 'note': note, 'frames': frames, 'items': items}
