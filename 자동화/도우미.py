#!/usr/bin/env python3
"""Claude가 변경점을 다듬을 때 쓴다.
보기   도우미.py show <업무id> <요청id>
올리기 도우미.py tidy <업무id> <요청id> <draft.json>
실패   도우미.py fail <업무id> <요청id> "<안내 문구>" """
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 저장소 as S
def main():
    if len(sys.argv) < 4: sys.exit(__doc__)
    c, i, j, rest = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    try:
        if c == 'show':
            S.git('fetch', '-q', 'origin', 'main'); S.git('reset', '-q', '--hard', 'origin/main'); w = S.find(S.load(), i, j)
            print(json.dumps({'title': w['title'], 'link': w.get('link'), 'draft': w.get('draft')}, ensure_ascii=False, indent=1))
        elif c == 'tidy':
            D = S.check(json.load(open(rest[0], encoding='utf-8')))
            def fn(w): w['draft'] = {'at': j, 'summary': D.get('summary', ''), **({'note': D['note']} if D.get('note') else {}), **({'frames': w['draft']['frames']} if (w.get('draft') or {}).get('frames') else {}), 'items': D['items']}; w.pop('job')
            S.update(i, j, '변경점 다듬기', fn); print('반영 완료')
        elif c == 'fail': S.fail(i, j, rest[0]); print('반영 완료')
        else: sys.exit(__doc__)
    except S.Gone as e: print(e, '아무것도 하지 말고 끝내세요.')
main()
