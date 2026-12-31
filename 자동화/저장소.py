"""index.json과 시작 기준 파일을 고쳐서 main에 올린다. 시작 기준은 공개 레포에 그대로 두지 않고 암호화한다."""
import datetime, hashlib, json, os, re, subprocess, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); F = os.path.join(ROOT, 'docs/data/index.json')
class Gone(Exception): pass
def git(*a, ok=True):
    p = subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True)
    if ok and p.returncode: raise RuntimeError('git 오류: ' + p.stderr[-400:])
    return p.returncode == 0
def now(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M')
def base(i): return os.path.join(ROOT, '자동화/기준', i + '.enc')
def crypt(data, secret, dec=False):
    if not dec: data = zlib.compress(data, 9)
    env = {**os.environ, 'BASE_KEY': hashlib.sha256(('design-log:' + secret).encode()).hexdigest()}
    p = subprocess.run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-a', '-pass', 'env:BASE_KEY', '-d' if dec else '-salt'], input=data, capture_output=True, env=env)
    if p.returncode: raise ValueError('암호 처리 실패')
    return zlib.decompress(p.stdout) if dec else p.stdout
def load(): return json.load(open(F, encoding='utf-8'))
def find(d, i, j):
    w = next((x for x in d['works'] if x['id'] == i), None)
    if not w or (w.get('job') or {}).get('id') != j: raise Gone('취소되었거나 이미 처리한 요청입니다.')
    return w
def update(i, j, msg, fn, extra=()):
    for n in range(5):
        git('fetch', '-q', 'origin', 'main'); git('reset', '-q', '--hard', 'origin/main')
        d = load(); w = find(d, i, j); fn(w)
        open(F, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
        for p, data in extra: os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(data)
        git('add', '-A', 'docs/data/index.json', '자동화/기준')
        git('-c', 'user.name=design-log', '-c', 'user.email=actions@users.noreply.github.com', 'commit', '-qm', f"{msg}: {w['title']}")
        if git('push', '-q', 'origin', 'HEAD:main', ok=False): return
    raise RuntimeError('푸시하지 못했습니다.')
def fail(i, j, msg): update(i, j, '처리 실패', lambda w: w['job'].update(state='failed', msg=msg[:200]))
def check(D):
    for x in D['items']:
        assert x['title'] and isinstance(x['screens'], list) and x['spec']
        for s in x['screens']: assert re.fullmatch(r'\d+:\d+', s['node']) and s['no'] and 'device' in s
        for s in x['spec']: assert s['label'] and ('from' in s or 'value' in s)
    return D
