"""노션 Markdown 내보내기(평면) → Yo-Yak /docs 정리"""
import os, re, sys, csv, shutil, urllib.parse
SRC, DST, DATE = sys.argv[1], sys.argv[2], sys.argv[3]
HASH = re.compile(r' ([0-9a-f]{32})(\.md|\.csv|_all\.csv)$')
files = os.listdir(SRC)
def title_of(f): return HASH.sub('', f).rsplit('.md',1)[0]
by_title = {}
for f in files:
    if f.endswith('.md') and HASH.search(f):
        by_title.setdefault(title_of(f), []).append(f)

PAGES = {  # 노션 제목 → docs 경로
    '정책정의서':'policy.md','요구사항 정의서':'requirements.md','화면 설계서':'screens.md',
    '테이블 정의서':'table-definition.md','사용자 흐름도':'user-flow.md','사용자 시나리오':'user-scenarios.md',
    '개발 환경':'dev-environment.md','Git 규칙 코드 컨벤션':'git-convention.md',
    'AI Agent 기능 기획서':'ai-agents/README.md',
    '복약 관리 기획서':'planning.md','데이터·API 검증 결과 (2026-12-02)':'data-validation.md',
}
def read_csv(prefix):
    p = next((os.path.join(SRC,f) for f in files if f.startswith(prefix) and f.endswith('_all.csv')), None)
    return list(csv.DictReader(open(p, encoding='utf-8-sig'))) if p else []
agents = [r['Agent명'] for r in read_csv('AI Agent 기능 ')]
for a in agents: PAGES[a] = 'ai-agents/' + re.sub(r'[\\/:*?"<>|()]','',a).strip().replace(' ','-') + '.md'
agent_rows = read_csv('AI Agent 기능 ')
AGENT_TABLE = '| Agent | 사용 대상 | 우선순위 | 한 줄 설명 |\n| --- | --- | --- | --- |\n' + ''.join(f"| [{r['Agent명']}]({os.path.basename(PAGES[r['Agent명']])}) | {r['사용 대상']} | {r['우선 순위']} | {r['한 줄 설명']} |\n" for r in agent_rows)
api_rows = read_csv('API 명세서 ')
for r in api_rows: PAGES[r['API ID']] = f"api/{r['API ID']}.md"

target_of = {}  # 원본 파일명 → docs 경로
for t, p in PAGES.items():
    fs = by_title.get(t)
    if not fs: continue
    if len(fs) > 1: print('DUP', t, fs)
    target_of[fs[0]] = p

def fix_links(text, here):
    def rep(m):
        label, href = m.group(1), m.group(2)
        raw = urllib.parse.unquote(href)
        if raw.startswith('http') or not re.search(r'\.(md|csv|png)$', raw): return m.group(0)
        if raw.endswith('.csv') and raw.startswith('AI Agent 기능'): return AGENT_TABLE
        base = os.path.basename(raw)
        if base in target_of:
            rel = os.path.relpath(target_of[base], os.path.dirname(here) or '.')
            return f'[{label}]({rel})'
        if base.endswith('.png'): return f'![{label}]({os.path.relpath("erd/"+base, os.path.dirname(here) or ".")})'
        return f'{label} (노션)'   # 옮기지 않은 페이지는 이름만 남김
    return re.sub(r'(?<!!)\[([^\]]*)\]\(((?:[^()\s]|\([^()]*\))+)\)', rep, text)

os.makedirs(DST, exist_ok=True)
for src, rel in target_of.items():
    out = os.path.join(DST, rel); os.makedirs(os.path.dirname(out), exist_ok=True)
    s = open(os.path.join(SRC, src), encoding='utf-8').read()
    lines = s.split('\n'); title = lines[0].lstrip('# ').strip() if lines[0].startswith('# ') else title_of(src)
    body = '\n'.join(lines[1:]) if lines[0].startswith('# ') else s
    head = f'# {title}\n\n> 원본: 노션 \'{title_of(src)}\' 페이지 · {DATE} 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.\n'
    open(out, 'w', encoding='utf-8').write(head + fix_links(body, rel).rstrip() + '\n')

# API 목록
if api_rows:
  api_rows.sort(key=lambda r: r['API ID'])
  with open(os.path.join(DST,'api/README.md'),'w',encoding='utf-8') as f:
      f.write(f"# API 명세서 목록\n\n> 원본: 노션 'API 명세서' 데이터베이스 · {DATE} 내보내기 사본. API ID를 누르면 상세.\n\n")
      f.write('- 메인 서버 `/api/v1` (프론트가 호출), AI 서버 `/ai/v1` (메인 서버만 호출, 인증 \'서버 간\'), INTERNAL은 서버 안 함수\n\n')
      cats = []
      for r in api_rows:
          if r['분류'] not in cats: cats.append(r['분류'])
      for c in cats:
          f.write(f'## {c}\n\n| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |\n| --- | --- | --- | --- | --- | --- | --- |\n')
          for r in api_rows:
              if r['분류']==c:
                  f.write(f"| [{r['API ID']}]({r['API ID']}.md) | {r['Method']} | `{r['URL']}` | {r['기능명']} | {r['인증']} | {r['담당자']} | {r['상태']} |\n")
          f.write('\n')
# ERD 그림
os.makedirs(os.path.join(DST,'erd'), exist_ok=True)
for f in files:
    if f.endswith('.png'): shutil.copy(os.path.join(SRC,f), os.path.join(DST,'erd',f))
print('pages', len(target_of), 'api', len(api_rows))
