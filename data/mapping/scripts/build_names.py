# 약 이름 정규화 규칙 + 약봉투 표기 테스트 (허가정보 표본 865품목으로 검증)
import json, ast, re, sys, os, csv, unicodedata, collections
SRC, OUT = sys.argv[1], sys.argv[2]
def j(f): return json.load(open(os.path.join(SRC,f), encoding='utf-8'))
items = {}
for k,v in j('envelope_drugs.json')['items'].items(): items[k] = v['ITEM_NAME']
for fn in ('permit_detail.json','permit_extra.json'):
    for q,v in j(fn).items():
        lst = v['items'] if isinstance(v,dict) else v
        if isinstance(lst,str): lst = ast.literal_eval(lst)
        for x in lst: items.setdefault(x['ITEM_SEQ'], x['ITEM_NAME'])

# ---- 규칙 (순서대로 적용). YAML로도 내보냄 ----
RULES = [
 ('nfkc',        None, None, '전각·호환 문자 정리 (㎎→mg, ㎍→μg, ＿ 등)'),
 ('regex', r'\[[^\]]*\]', '', '대괄호 내용 제거 (업체명·수출용 표시 등)'),
 ('regex', r'\((수출용|수출명[^)]*|군납|병원용)\)', '', '유통 구분 괄호 제거'),
 ('regex', r'\([^()]*\)', '', '괄호 안 성분명 제거: 노바스크정5밀리그람(암로디핀베실산염) → 노바스크정5밀리그람'),
 ('regex', r'\([^()]*\)', '', '중첩 괄호 한 번 더'),
 ('regex', r'밀리그(램|람)', 'mg', '밀리그램·밀리그람 → mg'),
 ('regex', r'마이크로그(램|람)|mcg|μg|µg|ug', 'mcg', '마이크로그램 → mcg'),
 ('regex', r'밀리리터|mL|ML|ml', 'ml', '밀리리터 → ml'),
 ('regex', r'(?<![가-힣])그(램|람)|(?<=\d)g\b', 'g', '그램 → g'),
 ('regex', r'퍼센트', '%', ''),
 ('regex', r'캅셀|캡슐제', '캡슐', '캅셀 → 캡슐'),
 ('regex', r'정제(?![가-힣])', '정', '정제 → 정'),
 ('regex', r'필름코팅정|필름코팅', '정', '클래리시드필름코팅정 → 클래리시드정 (약봉투는 보통 \'정\'으로만 적음)'),
 ('regex', r'\btab(let)?s?\b|\btab\.', '정', '영문 Tab → 정'),
 ('regex', r'\bcap(sule)?s?\b', '캡슐', '영문 Cap → 캡슐'),
 ('regex', r'[\s·`\'"\-_/]+', '', '띄어쓰기·구분 기호 제거'),
 ('lower', None, None, '영문 소문자'),
 ('regex', r'(\d)\.0+(?=mg|mcg|g|ml|$)', r'\1', '5.0mg → 5mg'),
 ('regex', r'(?<=[가-힣])(\d+(?:\.\d+)?)(?=$)', r'\1mg', '단위 없이 숫자로 끝나면 mg로 봄 (다이아벡스정500 → 다이아벡스정500mg)'),
]
def normalize(s):
    for kind,pat,rep,_ in RULES:
        if kind=='nfkc': s = unicodedata.normalize('NFKC', s)
        elif kind=='lower': s = s.lower()
        else: s = re.sub(pat, rep, s, flags=re.I)
    return s
def tri(s):
    s = '  '+s+' '; return {s[i:i+3] for i in range(len(s)-2)}
def sim(a,b):
    A,B = tri(a),tri(b); return len(A&B)/len(A|B) if A|B else 0
NORM = {k: normalize(v) for k,v in items.items()}

# 약봉투에 흔한 표기 (브랜드+제형+함량, 띄어쓰기·단위 변형 포함)
CASES = ['노바스크정5mg','노바스크 정 5 mg','리피토정10mg','리피토정 10밀리그램','다이아벡스정500','다이아벡스정500mg',
 '타이레놀정500mg','타이레놀 정 500㎎','부루펜정200mg','부루펜정 400mg','씨잘정5mg','무코스타정100mg','지스로맥스정250mg',
 '뮤테란캡슐200mg','뮤테란 캅셀 200mg','오구멘틴정375mg','코자정50mg','플라빅스정75mg','가스터정20mg','넥시움정20mg','넥시움정40mg',
 '리리카캡슐75mg','스틸녹스정10mg','자낙스정0.25mg','에어탈정100mg','울트라셋정','울트라셋이알서방정','아스피린프로텍트정100mg',
 '셀레브렉스캡슐200mg','쎄레브렉스캡슐200mg','아마릴정2mg','글리메피리드정2mg','코대원정','페니라민정','뮤코펙트정30mg',
 '마그밀정','포리부틴정','렉사프로정10mg','트리티코정25mg','미오날정50mg','발트렉스정500mg','타미플루캡슐75mg',
 '조코정20mg','미카르디스정40mg','클래리시드정250mg','포사맥스정70mg','슈다페드정','텔미사르탄정40mg']
rows=[]; ok=0; amb=0
for q in CASES:
    nq = normalize(q)
    scored = sorted(((sim(nq,n),k) for k,n in NORM.items()), reverse=True)[:3]
    brand = re.sub(r'\d+(\.\d+)?(mg|mcg|g|ml)?$', '', nq)
    # 기대값: 정규화 품목명이 질의로 시작하는 품목 (함량까지 같으면 그 품목)
    exp = [k for k,n in NORM.items() if n.startswith(nq)]
    brand = re.sub(r'\d+(\.\d+)?(mg|mcg|g|ml)?$', '', nq)              # 함량 뗀 이름
    if not exp: exp = [k for k,n in NORM.items() if n == brand]          # DB 품목명에 함량이 없는 경우 (에어탈정)
    # 1) 정규화 이름이 그대로 시작하는 품목 → 2) 함량 뗀 이름과 같은 품목 → 3) trigram
    pre = [k for k,n in NORM.items() if n.startswith(nq)] or [k for k,n in NORM.items() if n == brand]
    top = pre[0] if len(pre)==1 else (scored[0][1] if scored else None)
    status = 'OK' if top in exp else ('NO_EXPECTED' if not exp else 'MISS')
    if status=='OK': ok+=1
    if len(exp)>1: amb+=1
    rows.append([q, nq, items.get(top,''), round(scored[0][0],3) if scored else '', status, len(exp), ' / '.join(items[k] for k in exp[:3])])
os.makedirs(os.path.join(OUT,'tables'), exist_ok=True)
with open(os.path.join(OUT,'tables/drug_name_normalization_tests.csv'),'w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f); w.writerow(['envelope_text','normalized','top1_item_name','similarity','status','expected_count','expected_items']); w.writerows(rows)
with open(os.path.join(OUT,'tables/drug_name_normalization.yaml'),'w',encoding='utf-8') as f:
    f.write('# 약봉투 표기 → 허가 품목명 비교용 정규화 규칙 (순서대로 적용)\n')
    f.write('# 양쪽(약봉투 인식 결과, drug.item_name)에 같은 규칙을 적용한 뒤 pg_trgm similarity로 후보를 찾는다.\n')
    f.write('# drug.item_name_norm 컬럼은 이 규칙으로 만든 값.\nversion: 1\nrules:\n')
    for kind,pat,rep,desc in RULES:
        f.write(f'  - type: {kind}\n')
        if pat is not None: f.write(f"    pattern: {json.dumps(pat, ensure_ascii=False)}\n    replace: {json.dumps(rep, ensure_ascii=False)}\n")
        if desc: f.write(f'    note: {json.dumps(desc, ensure_ascii=False)}\n')
    f.write('match:\n  order: \"1) 정규화 품목명이 질의로 시작 → 2) 함량을 뗀 질의와 품목명이 같음(품목명에 함량이 없는 약) → 3) pg_trgm similarity\"\n  method: pg_trgm similarity (정규화한 문자열끼리)\n  candidate_limit: 3\n  auto_accept: "함량까지 같은 후보가 1개이고 similarity >= 0.6이며 2위와 0.1 이상 차이"\n  confirm: "그 외에는 \'이름 고침\'으로 사용자 확인 (SCR-012)"\n  not_found: "similarity < 0.3 이면 \'확인 필요\'"\n')
print('cases',len(CASES),'top1 OK',ok,'ambiguous',amb)
for r in rows:
    if r[4]!='OK': print(r[:7])
