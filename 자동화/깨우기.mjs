// 새로 들어온 시작·종료 요청만 골라 Claude 예약 작업을 호출한다.
import { readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
const F = 'docs/data/index.json', { FIRE_URL = '', FIRE_TOKEN = '', BEFORE = '' } = process.env;
const now = JSON.parse(readFileSync(F, 'utf8'));
let old = { works: [] };
try { if (/^[0-9a-f]{40}$/.test(BEFORE)) old = JSON.parse(execFileSync('git', ['show', `${BEFORE}:${F}`], { encoding: 'utf8' })); } catch {}
const seen = new Set(old.works.map(w => w.job?.id).filter(Boolean)), failed = [];
for (const w of now.works) {
  const j = w.job;
  if (!j || j.state !== 'queued' || seen.has(j.id)) continue;
  if (!/^[a-z0-9-]+$/.test(w.id) || !/^[a-z0-9]+$/.test(j.id) || !['start', 'end'].includes(j.type)) continue;
  let msg = '';
  if (!/^https:\/\/api\.anthropic\.com\/v1\/claude_code\/routines\/[\w-]+\/fire$/.test(FIRE_URL.trim()) || !FIRE_TOKEN) msg = 'Claude 연결 정보가 없거나 잘못됐어요. 레포의 Secrets를 확인해 주세요.';
  else try {
    const r = await fetch(FIRE_URL.trim(), { method: 'POST', headers: { Authorization: `Bearer ${FIRE_TOKEN.trim()}`, 'anthropic-version': '2023-06-01', 'anthropic-beta': 'experimental-cc-routine-2026-04-01', 'Content-Type': 'application/json' }, body: JSON.stringify({ text: `업무 id: ${w.id}\n요청 id: ${j.id}\n종류: ${j.type}` }) });
    console.log(w.id, j.type, r.status);
    if (!r.ok) msg = r.status === 401 ? 'Claude 연결 토큰이 맞지 않아요. 새로 만들어 Secrets에 넣어 주세요.' : r.status === 429 ? '요청이 너무 많았어요. 잠시 뒤 다시 시도해 주세요.' : `Claude를 부르지 못했어요 (${r.status}). 다시 시도해 주세요.`;
  } catch { msg = 'Claude를 부르지 못했어요. 다시 시도해 주세요.'; }
  if (msg) failed.push([w.id, j.id, msg]);
}
if (failed.length) {
  const git = (...a) => execFileSync('git', a, { stdio: 'inherit' });
  git('pull', '--ff-only', 'origin', 'main');
  const d = JSON.parse(readFileSync(F, 'utf8'));
  for (const [id, job, msg] of failed) { const w = d.works.find(x => x.id === id); if (w?.job?.id === job) Object.assign(w.job, { state: 'failed', msg }); }
  writeFileSync(F, JSON.stringify(d, null, 1) + '\n');
  git('config', 'user.name', 'github-actions'); git('config', 'user.email', 'actions@users.noreply.github.com');
  git('commit', '-am', '처리 실패 표시'); git('push', 'origin', 'HEAD:main');
}
