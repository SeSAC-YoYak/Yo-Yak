# 원재료 → 식품 알레르기 분류 매핑 (C003 원재료명 표본으로 검증)
import json, re, csv, sys, os, collections
SRC, OUT = sys.argv[1], sys.argv[2]
def wcsv(path, header, rows):
    os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
    with open(os.path.join(OUT, path), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
# 식품 등의 표시기준 알레르기 유발물질 표시 대상 + 프로젝트용 분류(OYSTER, FISH, BEE_PRODUCT)
# 12/11 결정: 칩 '갑각류(새우·게)' → CRAB + SHRIMP 두 행으로 저장 (CRUSTACEAN 묶음 없앰), 칩 '굴' → OYSTER
GROUPS = [
 ('EGG','알류(달걀·메추리알 등)','표시 대상'),('MILK','우유','표시 대상'),('BUCKWHEAT','메밀','표시 대상'),
 ('PEANUT','땅콩','표시 대상'),('SOY','대두','표시 대상'),('WHEAT','밀','표시 대상'),('MACKEREL','고등어','표시 대상'),
 ('CRAB','게','표시 대상'),('SHRIMP','새우','표시 대상'),('PORK','돼지고기','표시 대상'),('PEACH','복숭아','표시 대상'),
 ('TOMATO','토마토','표시 대상'),('SULFITE','아황산류','표시 대상'),('WALNUT','호두','표시 대상'),('CHICKEN','닭고기','표시 대상'),
 ('BEEF','쇠고기','표시 대상'),('SQUID','오징어','표시 대상'),('MOLLUSK','조개류(굴·전복·홍합 포함)','표시 대상'),
 ('PINE_NUT','잣','표시 대상'),
 ('OYSTER','굴','프로젝트 분류: 온보딩 칩 "굴"용. 법정 표시는 조개류(굴 포함)라 굴 키워드는 MOLLUSK에도 매칭'),
 ('FISH','생선(어유·생선 젤라틴 등)','프로젝트 묶음: 표시 대상은 아니지만 영양제 원재료에 많음'),
 ('BEE_PRODUCT','꿀·벌 유래(로열젤리·프로폴리스·화분)','프로젝트 묶음: 표시 대상 아님'),
]
# (키워드, 분류, 확실도) — 키워드는 원재료명에 '포함'되면 매칭. 짧은 글자는 오탐 때문에 쓰지 않음
KW = [
 # 조개류
 ('굴껍질','MOLLUSK','high'),('굴추출','MOLLUSK','high'),('굴(껍질','MOLLUSK','high'),('굴패각','MOLLUSK','high'),('굴분말','MOLLUSK','high'),
 ('굴껍질','OYSTER','high'),('굴추출','OYSTER','high'),('굴(껍질','OYSTER','high'),('굴패각','OYSTER','high'),('굴분말','OYSTER','high'),
 # '패각'(패각칼슘 등)은 어느 조개 껍질인지 원재료명만으로 알 수 없음 → 굴 알레르기에도 경고 (놓치는 것보다 안전)
 ('패각','MOLLUSK','high'),('패각','OYSTER','high'),('홍합','MOLLUSK','high'),('가리비','MOLLUSK','high'),('조개','MOLLUSK','high'),('전복','MOLLUSK','high'),('바지락','MOLLUSK','high'),('꼬막','MOLLUSK','high'),
 # 갑각류
 ('크릴','SHRIMP','high'),('새우','SHRIMP','high'),
 ('(게)','CRAB','high'),('게껍질','CRAB','high'),('갑각류','CRAB','high'),('갑각류','SHRIMP','high'),
 # 오징어·생선
 ('오징어','SQUID','high'),('고등어','MACKEREL','high'),('고등어','FISH','high'),
 ('어유','FISH','high'),('참치','FISH','high'),('연어','FISH','high'),('대구','FISH','high'),('상어','FISH','high'),('명태','FISH','high'),
 ('정어리','FISH','high'),('멸치','FISH','high'),('안초비','FISH','high'),('피쉬','FISH','high'),('생선','FISH','high'),('어류','FISH','high'),('어피','FISH','high'),
 # 우유
 ('우유','MILK','high'),('유청','MILK','high'),('카제인','MILK','high'),('유당','MILK','high'),('분유','MILK','high'),('유크림','MILK','high'),
 ('버터','MILK','high'),('치즈','MILK','high'),('락토페린','MILK','high'),('초유','MILK','high'),('요구르트','MILK','high'),('발효유','MILK','high'),
 # 달걀
 ('난황','EGG','high'),('난각','EGG','high'),('난백','EGG','high'),('전란','EGG','high'),('계란','EGG','high'),('달걀','EGG','high'),('메추리알','EGG','high'),
 # 대두·땅콩·견과·곡물
 ('대두','SOY','high'),('콩기름','SOY','high'),('검정콩','SOY','high'),('서리태','SOY','high'),('두유','SOY','high'),('청국장','SOY','high'),('낫토','SOY','high'),('나토','SOY','high'),
 ('땅콩','PEANUT','high'),('호두','WALNUT','high'),('잣','PINE_NUT','review'),('메밀','BUCKWHEAT','high'),
 ('밀가루','WHEAT','high'),('밀식이섬유','WHEAT','high'),('밀배아','WHEAT','high'),('소맥','WHEAT','high'),('글루텐','WHEAT','high'),('밀단백','WHEAT','high'),
 # 육류
 ('돼지','PORK','high'),('돈피','PORK','high'),('쇠고기','BEEF','high'),('소고기','BEEF','high'),('우골','BEEF','review'),('닭','CHICKEN','high'),
 # 과채·첨가물
 ('복숭아','PEACH','high'),('토마토','TOMATO','high'),('아황산','SULFITE','high'),('이산화황','SULFITE','high'),
 # 벌 유래
 ('벌꿀','BEE_PRODUCT','high'),('로열젤리','BEE_PRODUCT','high'),('로얄젤리','BEE_PRODUCT','high'),('프로폴리스','BEE_PRODUCT','high'),('화분추출','BEE_PRODUCT','review'),
 # 출처가 갑각류일 수 있으나 원재료명만으로 확정 못 함 → 검수 후 넣기
 ('키토산','CRAB','review'),('키토산','SHRIMP','review'),('키토올리고당','CRAB','review'),('키토올리고당','SHRIMP','review'),('글루코사민','CRAB','review'),('글루코사민','SHRIMP','review'),
 ('레시틴','SOY','review'),('젤라틴','PORK','review'),('EPA','FISH','review'),('오메가-3','FISH','review'),('오메가3','FISH','review'),
]
# 키워드를 포함하지만 알레르기 원료가 아닌 원재료 (매칭에서 먼저 빼야 함)
EXCLUDE = ['덩굴','로커스트콩','콩코드','강낭콩','밀납','밀크씨슬','카라기난','난소화성','해바라기레시틴','해바라기 레시틴','메틸테트라히드로엽산글루코사민',
           '복숭아향','토마토색소','우유향','우유맛','꿀향','버터향','치즈향','요구르트향','닭의장풀','대구뼈']
FLAVOR_NOTE = '향료·맛 원료는 실제 원료가 들어있지 않을 수 있어 제외(필요하면 검수 후 추가)'

S = json.load(open(os.path.join(SRC,'supplement_c003.json'), encoding='utf-8')); prods = {}
for v in S.values():
    for x in v['items']: prods[x['PRDLST_REPORT_NO']] = x
tok = collections.Counter()
for r in prods.values():
    for t in re.split(r',(?![^()]*\))', r.get('RAWMTRL_NM') or ''):
        t = t.strip()
        if t: tok[t] += 1
def match(name):
    s = name
    for e in EXCLUDE: s = s.replace(e, '#')
    return sorted({(g,c) for k,g,c in KW if k in s})
hits = collections.Counter(); samples = collections.defaultdict(list)
for t, c in tok.items():
    for g, conf in match(t):
        hits[(g,conf)] += c
        if len(samples[(g,conf)]) < 6: samples[(g,conf)].append(t[:40])
wcsv('db/allergen_group.csv', ['code','name','note'], GROUPS)
wcsv('db/raw_material_allergen.csv', ['keyword','allergen_group_code'], [(k,g) for k,g,c in KW if c=='high'])
wcsv('tables/raw_material_allergen_review.csv', ['keyword','allergen_group_code','why'],
     [(k,g,{'키토산':'게·새우 껍질 또는 버섯 유래','키토올리고당':'게·새우 껍질 유래가 많음','글루코사민':'갑각류 또는 발효 유래',
            '레시틴':'대두 또는 해바라기 유래','EPA':'생선 또는 조류(algae)·크릴 유래','오메가-3':'생선 또는 조류 유래','오메가3':'생선 또는 조류 유래','젤라틴':'돼지·소·생선 유래 미표기','잣':'한 글자라 오탐 위험','우골':'표기 드묾',
            '화분추출':'꽃가루 유래'}.get(k,'')) for k,g,c in KW if c=='review'])
wcsv('tables/raw_material_exclude.csv', ['exclude_phrase','note'], [(e, FLAVOR_NOTE if ('향' in e or '맛' in e or '색소' in e) else '키워드를 포함하지만 알레르기 원료 아님') for e in EXCLUDE])
for (g,conf),c in sorted(hits.items(), key=lambda x:-x[1]): print(g,conf,c,samples[(g,conf)])
# 시연 영양제 3종 확인 (굴 알레르기 → 경고 없어야 함)
for rn in ['200400200023967','20060020008618','202500049679']:
    r = prods.get(rn)
    if not r: print(rn,'표본에 없음'); continue
    found = set()
    for t in re.split(r',(?![^()]*\))', r.get('RAWMTRL_NM') or ''): found |= {g for g,c in match(t.strip()) if c=='high'}
    print('DEMO', rn, r['PRDLST_NM'], sorted(found))
