"""GitHub Actions에서 돈다. 새로 들어온 요청만 골라 처리한다.
시작·종료: GitHub가 Figma를 읽어 저장하고 비교한다 (Claude 사용량 없음)
정리: Claude 예약 작업을 부른다"""
import json, os, re, subprocess, sys, traceback, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figma, 저장소 as S
E = lambda k: os.environ.get(k, '').strip()
def target(w):
    u = w.get('link', ''); m = re.match(r'https://(?:www\.)?figma\.com/design/(\w+)(?:/branch/(\w+))?', u); n = re.search(r'node-id=(\d+)(?:-|:|%3A)(\d+)', u)
    if not m or not n: raise figma.Problem('Figma 링크에 페이지나 프레임 주소가 없어요. 수정에서 링크를 바꿔 주세요.')
    return m[2] or m[1], f'{n[1]}:{n[2]}'
def start(w, j):
    key, node = target(w); snap = figma.snapshot(E('FIGMA_TOKEN'), key, node); snap['node'] = node
    data = S.crypt(json.dumps(snap, ensure_ascii=False).encode(), E('FIRE_TOKEN'))
    def fn(w):
        w.setdefault('sessions', []).append({'start': S.now()}); w.pop('job'); w.pop('draft', None)
        if w.get('status') != '디자인중': w['status'] = '디자인중'; w.setdefault('log', []).append({'at': S.now(), 'status': '디자인중'})
    S.update(w['id'], j, '작업 시작', fn, [(S.base(w['id']), data)])
def end(w, j):
    key, node = target(w); s = (w.get('sessions') or [{}])[-1]
    if s.get('version'): old = figma.snapshot(E('FIGMA_TOKEN'), key, node, s['version'])
    else:
        try: old = json.loads(S.crypt(open(S.base(w['id']), 'rb').read(), E('FIRE_TOKEN'), True))
        except (OSError, ValueError): raise figma.Problem('시작할 때 저장한 상태를 열지 못했어요. 취소하고 다시 시작해 주세요.')
        if old.get('v') != 3 or old.get('node') != node: raise figma.Problem('시작할 때와 Figma 링크가 달라요. 링크를 되돌리거나 다시 시작해 주세요.')
    D = S.check(figma.draft(old, figma.snapshot(E('FIGMA_TOKEN'), key, node))); print('바뀐 항목', len(D['items']))
    def fn(w):
        o = (w.get('sessions') or [{}])[-1]
        if o.get('start') and not o.get('end'): o['end'] = w['job']['at']
        w['draft'] = {'at': w['job']['id'], 'auto': True, **{k: v for k, v in D.items() if v or k == 'items'}}; w.pop('job')
    S.update(w['id'], j, '변경점 정리', fn)
def tidy(w, j):
    u = E('FIRE_URL')
    if not re.fullmatch(r'https://api\.anthropic\.com/v1/claude_code/routines/[\w-]+/fire', u) or not E('FIRE_TOKEN'): raise figma.Problem('Claude 연결 정보가 없어요. 레포의 Secrets를 확인해 주세요.')
    q = urllib.request.Request(u, method='POST', data=json.dumps({'text': f"업무 id: {w['id']}\n요청 id: {j}\n종류: tidy"}).encode(), headers={'Authorization': 'Bearer ' + E('FIRE_TOKEN'), 'anthropic-version': '2023-06-01', 'anthropic-beta': 'experimental-cc-routine-2026-04-01', 'Content-Type': 'application/json'})
    try: urllib.request.urlopen(q, timeout=60).read()
    except urllib.error.HTTPError as e: raise figma.Problem('Claude 토큰이 맞지 않아요. Secrets를 확인해 주세요.' if e.code == 401 else f'Claude를 부르지 못했어요 ({e.code}). 잠시 뒤 다시 시도해 주세요.')
def main():
    old = {'works': []}; b = E('BEFORE')
    if re.fullmatch(r'[0-9a-f]{40}', b):
        p = subprocess.run(['git', '-C', S.ROOT, 'show', f'{b}:docs/data/index.json'], capture_output=True)
        if not p.returncode: old = json.loads(p.stdout)
    seen = {(w.get('job') or {}).get('id') for w in old['works']}
    for w in S.load()['works']:
        J = w.get('job') or {}; j = J.get('id')
        if J.get('state') != 'queued' or j in seen or not re.fullmatch(r'[a-z0-9]+', str(j)) or not re.fullmatch(r'[a-z0-9-]+', w['id']): continue
        f = {'start': start, 'end': end, 'tidy': tidy}.get(J.get('type'))
        if not f: continue
        print('처리', w['id'], J['type'], flush=True)
        try:
            if J['type'] != 'tidy' and not E('FIGMA_TOKEN'): raise figma.Problem('Figma 연결이 아직 안 됐어요. GitHub Secrets에 FIGMA_TOKEN을 넣어 주세요.')
            if J['type'] == 'start' and not E('FIRE_TOKEN'): raise figma.Problem('GitHub Secrets에 CLAUDE_FIRE_TOKEN이 없어요.')
            f(w, j)
        except S.Gone as e: print(e)
        except Exception as e:
            if not isinstance(e, figma.Problem): traceback.print_exc()
            try: S.fail(w['id'], j, str(e) if isinstance(e, figma.Problem) else '처리하다가 문제가 생겼어요. 다시 시도해 보고, 또 그러면 Claude에게 알려 주세요.')
            except S.Gone as g: print(g)
if __name__ == '__main__': main()
