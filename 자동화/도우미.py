#!/usr/bin/env python3
"""시작 상태 저장, 비교, 결과 반영. 기준 파일은 공개 레포에 그대로 두지 않고 암호화한다.
확인   도우미.py check <업무id> <요청id>
시작   도우미.py start <업무id> <요청id> <읽은 파일...>
비교   도우미.py diff  <업무id> <요청id> <읽은 파일...>
종료   도우미.py end   <업무id> <요청id> <draft.json>
실패   도우미.py fail  <업무id> <요청id> "<안내 문구>"
암호는 환경 변수 DESIGN_LOG_KEY로 넘긴다."""
import sys, os, re, json, subprocess, datetime, base64, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.join(ROOT, 'docs/data/index.json')
def git(*a, ok=True):
    p = subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True)
    if ok and p.returncode: sys.exit('git 오류: ' + p.stderr[-400:])
    return p.returncode == 0
def now(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M')
def base(i): return os.path.join(ROOT, '자동화/기준', i + '.enc')
def crypt(data, dec):
    if len(os.environ.get('DESIGN_LOG_KEY', '')) < 16: sys.exit('DESIGN_LOG_KEY가 없습니다.')
    if not dec: data = zlib.compress(data, 9)
    p = subprocess.run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-a', '-pass', 'env:DESIGN_LOG_KEY'] + (['-d'] if dec else ['-salt']), input=data, capture_output=True)
    if p.returncode: sys.exit('암호 처리 실패')
    return zlib.decompress(p.stdout) if dec and p.stdout[:1] == b'x' else p.stdout
def find(d, i, j):
    w = next((x for x in d['works'] if x['id'] == i), None)
    if not w or (w.get('job') or {}).get('id') != j: sys.exit('취소되었거나 이미 처리한 요청입니다. 아무것도 하지 말고 끝내세요.')
    return w
def lzw(b, size):
    """figma-읽기.js의 압축을 푼다. 9~16비트 LZW, 256은 사전 초기화"""
    out = bytearray(); acc = nb = pos = 0; w = 9; enc = 257; D = {}; prev = None; lit = 0
    def get():
        nonlocal acc, nb, pos
        while nb < w: acc = (acc << 8) | b[pos]; pos += 1; nb += 8
        nb -= w; v = acc >> nb; acc &= (1 << nb) - 1; return v
    while len(out) < size:
        if lit:
            out.append(get()); assert get() == 256
            w = 9; enc = 257; D = {}; prev = None; lit = 0; continue
        k = get(); e = bytes([k]) if k < 256 else D.get(k)
        if e is None: e = prev + prev[:1]
        out += e
        if prev is not None: D[256 + len(D) + 1] = prev + e[:1]
        prev = e; enc += 1
        if enc > 2 ** w and w < 16: w += 1
        if enc >= 65535: lit = 1
    if len(out) != size: sys.exit('압축을 풀지 못했습니다.')
    return out.decode('utf-8')
def read(files):
    """나눠 읽은 결과를 합치고 빠진 부분이 없는지 확인한다"""
    G = {}
    for f in files:
        L = [l for l in open(f, encoding='utf-8').read().split('\n') if l.strip()]
        m = re.match(r'NEXT (\w+) START (\d+) TOTAL (\d+)(?: LZW (\d+))?', L[0].strip())
        if m and m[4]: L = L[:1] + [l for l in lzw(base64.b64decode(L[1].strip()), int(m[4])).split('\n') if l]
        if not m: sys.exit(f'{f}: 읽기 결과 형식이 아닙니다.')
        k = 'COMP' if len(L) > 1 and L[1].split('\t')[1] == 'COMP' else 'PAGE'
        G.setdefault(k, []).append((int(m[2]), m[1], int(m[3]), L[1:]))
    out = {}
    for k, P in G.items():
        P.sort(); at = 0
        for s, nx, tot, rows in P:
            if s > at: sys.exit(f'{k}: {at}번째부터 {s}번째 앞까지 빠졌습니다. START={at}로 더 읽으세요.')
            at = max(at, s + len(rows))
        if at != P[-1][2] or len({t for _, _, t, _ in P}) > 1: sys.exit(f'{k}: 끝까지 읽지 않았습니다 ({at}/{P[-1][2]}).')
        out[k] = {r.split('\t')[0]: r.split('\t')[1:] for _, _, _, R in P for r in R}
    for k in ('PAGE', 'COMP'):
        if not out.get(k): sys.exit(f'{k} 결과가 없습니다.')
    return out
def update(i, j, msg, fn, extra=()):
    for n in range(4):
        git('fetch', '-q', 'origin', 'main'); git('reset', '-q', '--hard', 'origin/main')
        d = json.load(open(F, encoding='utf-8')); w = find(d, i, j); fn(w)
        open(F, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
        for p, data in extra: os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(data)
        git('add', '-A', 'docs/data/index.json', '자동화/기준'); git('-c', 'user.name=Claude', '-c', 'user.email=noreply@anthropic.com', 'commit', '-qm', f"{msg}: {w['title']}")
        if git('push', '-q', 'origin', 'HEAD:main', ok=False): print('반영 완료'); return
    sys.exit('푸시하지 못했습니다.')
def show(a, b):
    out = []; new = lambda g: any(len(v) > 5 for v in g['PAGE'].values())
    if new(b) and not new(a):  # 예전 방식으로 저장한 기준: 컴포넌트 안쪽은 비교하지 않는다
        a['PAGE'] = {k: v for k, v in a['PAGE'].items() if not k.startswith('I')}
        for v in b['PAGE'].values(): del v[5:]
        for g in (a, b):
            for v in g['PAGE'].values(): v[3] = 'HIDDEN' if v[3].startswith('HIDDEN') else re.sub(r'( c\d+:\d+=.{40}).*', r'\1', v[3])
        out.append('(시작 기준이 예전 방식이라 컴포넌트 안쪽에서 고친 문구나 색은 비교하지 못했습니다. note에 적으세요.)')
    for k in ('PAGE', 'COMP'):
        A, B = a[k], b[k]; rm = [x for x in A if x not in B]; ad = [x for x in B if x not in A]
        up = lambda T, x: T[x][4] if k == 'PAGE' and len(T[x]) > 4 else ''
        out.append(f"\n===== {'작업 페이지' if k == 'PAGE' else '공통 컴포넌트'}: {len(A)}개 → {len(B)}개")
        def path(T, x):
            p = []
            while x in T and len(p) < 4: p.append(T[x][1]); x = up(T, x)
            return ' < '.join(p)
        for t, S, L in (('삭제', A, rm), ('추가', B, ad)):
            s = set(L)
            for x in L:
                if up(S, x) in s or x.startswith('I'): continue
                out.append(f'[{t}] {x} {S[x][0]} {path(S, x)} | {S[x][2]} | {S[x][3]}')
        geo = 0
        for x in A:
            if x not in B or A[x] == B[x]: continue
            p, q = A[x], B[x]
            if k == 'PAGE' and p[3] == q[3] and p[1] == q[1] and p[4:] == q[4:]:
                geo += 1
                if x.startswith('I') or p[2].split()[2:] == q[2].split()[2:]: continue
                out.append(f'[크기만] {x} {path(B, x)} | {p[2]} → {q[2]}'); continue
            if k == 'PAGE' and len(p) > 5 and len(q) > 5 and p[5] != q[5]:
                U = [dict(e.split('~', 1) for e in t[5].split('¦') if '~' in e) for t in (p, q)]
                out.append(f'[컴포넌트 안쪽 변경] {x} {path(B, x)} |{q[3][-90:]}')
                if p[3] == q[3]:
                    for e in dict.fromkeys([*U[0], *U[1]]):
                        if U[0].get(e) != U[1].get(e): out.append(f"   {U[0].get(e, '(원본 그대로)')} → {U[1].get(e, '(원본 그대로)')}")
                if p[:5] == q[:5] or (p[1] == q[1] and p[3] == q[3]): continue
            out.append(f'[변경] {x} {path(B, x) if k == "PAGE" else q[1]}\n   전: {p[1]} | {p[2]} | {p[3]}\n   후: {q[1]} | {q[2]} | {q[3]}' + ('\n   (컴포넌트 안쪽도 바뀜)' if k == 'COMP' and p[-1] != q[-1] else ''))
        if geo: out.append(f'(위치나 크기만 바뀐 요소 {geo}개)')
        if k == 'COMP':
            ch = [x for x in A if x in B and A[x] != B[x]]
            for x in ch:
                u = [y for y in b['PAGE'] if f' c{x}=' in ' ' + b['PAGE'][y][3]]
                if u: out.append(f'   {x}를 쓰는 작업 페이지 요소: ' + ', '.join(u[:15]))
    return '\n'.join(out)
def main():
    if len(sys.argv) < 4: sys.exit(__doc__)
    c, i, j, rest = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    if not re.fullmatch(r'[a-z0-9-]+', i): sys.exit('업무 id가 잘못되었습니다.')
    if c in ('check', 'diff'): git('fetch', '-q', 'origin', 'main'); git('reset', '-q', '--hard', 'origin/main')
    w = find(json.load(open(F, encoding='utf-8')), i, j)
    if c == 'check':
        m = re.match(r'https://(?:www\.)?figma\.com/design/(\w+)(?:/branch/(\w+))?', w.get('link', '')); n = re.search(r'node-id=(\d+)[-:](\d+)', w.get('link', ''))
        print(json.dumps({'종류': w['job']['type'], 'fileKey': (m[2] or m[1]) if m else None, 'NODE': f'{n[1]}:{n[2]}' if n else None, '시작 기준 있음': os.path.exists(base(i))}, ensure_ascii=False))
    elif c == 'start':
        def fn(w):
            w.setdefault('sessions', []).append({'start': now()})
            if w.get('status') != '디자인중': w['status'] = '디자인중'; w.setdefault('log', []).append({'at': now(), 'status': '디자인중'})
            w.pop('job'); w.pop('draft', None)
        update(i, j, '작업 시작', fn, [(base(i), crypt(json.dumps(read(rest), ensure_ascii=False).encode(), False))])
    elif c == 'diff':
        if not os.path.exists(base(i)): sys.exit('시작 기준이 없습니다.')
        t = show(json.loads(crypt(open(base(i), 'rb').read(), True)), read(rest)); print(t[:60000] + ('\n(길어서 줄임)' if len(t) > 60000 else ''))
    elif c == 'end':
        D = json.load(open(rest[0], encoding='utf-8'))
        for x in D['items']:
            assert x['title'] and isinstance(x['screens'], list) and x['spec']
            for s in x['screens']: assert re.fullmatch(r'\d+:\d+', s['node']) and s['no'] and 'device' in s
            for s in x['spec']: assert s['label'] and ('from' in s or 'value' in s)
        def fn(w):
            o = (w.get('sessions') or [{}])[-1]
            if o.get('start') and not o.get('end'): o['end'] = w['job']['at']
            w['draft'] = {'at': w['job']['id'], 'summary': D.get('summary', ''), **({'note': D['note']} if D.get('note') else {}), 'items': D['items']}; w.pop('job')
        update(i, j, '변경점 정리', fn)
    elif c == 'fail': update(i, j, '처리 실패', lambda w: w['job'].update(state='failed', msg=rest[0][:200]))
    else: sys.exit(__doc__)
main()
