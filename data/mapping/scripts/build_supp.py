# 약 계열·영양소 기준·영양제-약 주의·단위·영양소 별칭 생성
import json, re, csv, sys, collections, os
SRC = sys.argv[1]; OUT = sys.argv[2]
def j(f): return json.load(open(os.path.join(SRC, f), encoding='utf-8'))
def wcsv(path, header, rows):
    os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
    with open(os.path.join(OUT, path), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)

I2710 = j('food_I2710.json'); I0050 = j('food_I0050.json')

# ---------- 1. 약 계열 ----------
# 표준 계열명 → ATC 앞자리 (WHO ATC 분류). 근거: 원료 주의 문구에 실제로 나온 표현만 넣음
CLASSES = {
 '항응고제':        (['B01AA','B01AB','B01AE','B01AF'], '와파린·헤파린·다비가트란·리바록사반 등'),
 '항혈소판제':      (['B01AC'], '아스피린(저용량)·클로피도그렐 등'),
 '항혈전제':        (['B01A'], '항응고제·항혈소판제·혈전용해제 전체'),
 '혈전용해제':      (['B01AD'], ''),
 '혈압강하제':      (['C02','C03','C07','C08','C09'], '이뇨제·베타차단제·칼슘채널차단제·ACE억제제·ARB'),
 '부정맥치료제':    (['C01B'], ''),
 '심혈관약':        (['C01','C02','C03','C07','C08','C09','C10'], '문구가 넓어 심혈관계 전체로 봄'),
 '고지혈증치료제':  (['C10'], '스타틴 등'),
 '당뇨치료제':      (['A10'], '인슐린·메트포르민 등'),
 '면역억제제':      (['L04'], ''),
 '갑상선호르몬제':  (['H03A'], '레보티록신 등'),
 '중추신경억제제':  (['N05','N03A'], '안정제·수면제·항불안제·항뇌전증제'),
 '수면유도제':      (['N05C'], ''),
 '항우울제':        (['N06A'], ''),
 '항히스타민제':    (['R06A'], '전신 항히스타민제'),
 '성호르몬제':      (['G03'], "원문 '호르몬제' (호프·에스트로겐 관련 원료)"),
 '비스테로이드성 소염진통제': (['M01A'], "원문 '비스테로이드계 항염증약'"),
 '위염치료제':      (['A02'], ''),
}
# 원문 표현 → 표준 계열명 (문장 추출과 상담 질문 이해에 공용)
SYN = {
 '항응고제':'항응고제','혈액항응고제':'항응고제','혈액응고방지제':'항응고제','혈액응고제':'항응고제','와파린':'항응고제',
 '항혈소판제':'항혈소판제','항혈소판':'항혈소판제',
 '항혈전제':'항혈전제','혈전용해제':'혈전용해제',
 '혈압강하제':'혈압강하제','혈압약':'혈압강하제','혈압조절제':'혈압강하제','고혈압치료제':'혈압강하제','고혈압 치료제':'혈압강하제',
 '부정맥치료제':'부정맥치료제','심혈관약':'심혈관약',
 '고지혈증치료제':'고지혈증치료제','고지혈증 치료제':'고지혈증치료제',
 '당뇨치료제':'당뇨치료제','당뇨병 치료제':'당뇨치료제','당뇨병치료제':'당뇨치료제','혈당강하제':'당뇨치료제','항당뇨제':'당뇨치료제',
 '면역억제제':'면역억제제','갑상선호르몬제':'갑상선호르몬제',
 '중추신경억제제':'중추신경억제제','중추신경계억제제':'중추신경억제제','중추신경계 억제제':'중추신경억제제','중추신경계 약물':'중추신경억제제','신경 안정제':'중추신경억제제','신경안정제':'중추신경억제제','졸음을 유발하는 약물':'중추신경억제제',
 '수면유도제':'수면유도제','수면제':'수면유도제','항우울제':'항우울제','항히스타민제':'항히스타민제',
 '호르몬제':'성호르몬제','비스테로이드계 항염증약':'비스테로이드성 소염진통제','비스테로이드성 소염진통제':'비스테로이드성 소염진통제',
 '위염치료제':'위염치료제',
}
wcsv('db/atc_drug_class.csv', ['class_name','atc_prefix','note'],
     [(c, p, n) for c,(ps,n) in CLASSES.items() for p in ps])
wcsv('tables/drug_class_synonyms.csv', ['expression','class_name'], sorted(SYN.items(), key=lambda x:(x[1],x[0])))

# ---------- 2. 영양소 기준 ----------
def num(s):
    s = str(s or '').replace(',', '').strip()
    m = re.match(r'([\d.]+)', s); return float(m.group(1)) if m else None
def unit_of(s, fallback):
    m = re.search(r'\(([^)]*)\)', str(s or '')); return (m.group(1) if m else fallback or '').strip()
BASE = {'mg':('mg',1),'mg/일':('mg',1),'mg/day':('mg',1),'g':('g',1),'g/일':('g',1),'μg':('µg',1),'µg':('µg',1),'μg/일':('µg',1),
        'mg α-TE':('mg',1),'μg RAE':('µg',1),'CFU':('CFU',1),'CFU/일':('CFU',1),'ml':('mL',1),'mL/일':('mL',1),'IU':('IU',1)}
# 계산 단위를 µg으로 두는 미량 영양소 (KDRI 표기와 맞춤)
UG = {'비타민 A','비타민 D','비타민 K','엽산','비타민 B12','비오틴','셀레늄(또는 셀렌)','요오드','몰리브덴','크롬','구리'}
def convert(v, unit, target):
    if v is None: return None
    u = BASE.get(unit, (unit,1))[0]
    if u == target: return v
    f = {('mg','µg'):1000,('µg','mg'):0.001,('g','mg'):1000,('mg','g'):0.001,('g','µg'):1e6}.get((u,target))
    return v*f if f else None
# 2025 한국인 영양소 섭취기준 요약표(보건복지부, 2025) 상한섭취량, 65~74세 여성 기준
KDRI_UL = {
 '비타민 A':(3000,'µg','µg RAE (요약표 xv쪽)'),
 '비타민 D':(100,'µg',''),
 '비타민 E':(540,'mg','mg α-TE'),
 '비타민 C':(2000,'mg',''),
 '나이아신':(35,'mg','니코틴산 35mg NE / 니코틴아미드 850mg (요약표 xvi쪽)'),
 '비타민 B6':(50,'mg','2025년판에서 100 → 50mg으로 낮아짐 (요약표 xvii쪽)'),
 '엽산':(1000,'µg','보충제·강화식품의 엽산(µg DFE)에만 적용'),
 '칼슘':(2000,'mg','여자 30세 이상 2,000mg, 남자 30세 이상 2,500mg (요약표 xix쪽)'),
 '마그네슘':(350,'mg','식품 외 급원(보충제)에만 적용'),
 '철':(45,'mg',''),
 '아연':(35,'mg',''),
 '구리':(10000,'µg',''),
 '망간':(11,'mg',''),
 '요오드':(2400,'µg',''),
 '셀레늄(또는 셀렌)':(400,'µg',''),
 '몰리브덴':(500,'µg','여자 500µg, 남자 65~74세 600µg (요약표 xxi쪽)'),
}
nut_rows = {}; seen = collections.Counter()
for src, data, namek in (('I2710', I2710, 'PRDCT_NM'), ('I-0050', I0050, 'RAWMTRL_NM')):
    for x in data:
        name = (x[namek] or '').strip(); seen[name]+=1
        if not name: continue
        if name in nut_rows: continue
        unit_raw = x.get('INTK_UNIT') if src=='I2710' else x.get('WT_UNIT')
        unit_raw = unit_of(x.get('DAY_INTK_HIGHLIMIT'), unit_raw) if src=='I-0050' else unit_raw
        hi = num(x.get('DAY_INTK_HIGHLIMIT'))
        if (unit_raw or '').strip() in ('', '-'): unit_raw = ''
        if hi is not None and abs(hi - 999999999) < 1:
            nut_rows[name] = [name, BASE.get(unit_raw, (unit_raw or 'mg',1))[0], 'NONE', '', '원문에 하루 섭취량 상한 없음(999999999로 표기)', src]; continue
        if not unit_raw and hi and hi >= 1e6 and re.search(r'프로바이오|유산균|균|락토|비피도', name):
            unit_raw = 'CFU'                               # 단위가 비어 있는 균 원료 (예: 드시모네 3조)
        calc = 'µg' if name in UG else ('mg' if name == 'EPA 및 DHA 함유 유지' else BASE.get(unit_raw, (unit_raw or 'mg',1))[0])
        if hi is not None and calc != 'CFU' and convert(hi, unit_raw, calc) is not None and convert(hi, unit_raw, calc) >= 1e8:
            nut_rows[name] = [name, calc, 'NONE', '', f'원문 값 {hi} {unit_raw} 해석 확인 필요', src]; continue
        if name in KDRI_UL:
            v,cu,note = KDRI_UL[name]
            nut_rows[name] = [name, cu, 'KDRI_UL', v, note, 'KDRI 2025']
        elif hi is not None and calc == 'CFU':
            # NUMERIC(12,4)에 안 들어가서 '억 CFU' 단위로 저장 (1억 = 1e8)
            nut_rows[name] = [name, '억CFU', 'REFERENCE_MAX', round(hi/1e8, 4), '기능성 원료 하루 섭취량 최대치(안전 상한 아님). 단위 억 CFU', src]
        elif hi is not None and convert(hi, unit_raw, calc) is not None:
            memo = (x.get('INTK_MEMO') or '').strip()
            nut_rows[name] = [name, calc, 'REFERENCE_MAX', round(convert(hi, unit_raw, calc),4),
                              ('기능성 원료 하루 섭취량 최대치(안전 상한 아님)' + (' · '+memo[:150] if memo else ''))[:300], src]
        else:
            nut_rows[name] = [name, calc, 'NONE', '', f'하루 섭취량 기준 해석 불가(원문 단위 {unit_raw!r})', src]
# 베타카로틴은 KDRI 상한 없음 → I2710 그대로. 비타민 D는 I2710 mg 표기라 µg으로 변환됨
wcsv('db/nutrient.csv', ['name','calc_unit','limit_type','limit_value','limit_note','limit_source'], list(nut_rows.values()))
long_names = [n for n in nut_rows if len(n) > 100]

# ---------- 3. 영양제-약 주의 ----------
syn_re = re.compile('|'.join(sorted(map(re.escape, SYN), key=len, reverse=True)))
caution_rows = []; per_class = collections.Counter()
for src, data, namek in (('I2710', I2710, 'PRDCT_NM'), ('I-0050', I0050, 'RAWMTRL_NM')):
    for x in data:
        text = (x.get('IFTKN_ATNT_MATR_CN') or '').strip(); name = (x[namek] or '').strip()
        if not name: continue
        found = {}
        for sent in re.split(r'\n|(?<=[.다])\s', text):
            for m in syn_re.finditer(sent):
                found.setdefault(SYN[m.group(0)], sent.strip())
        for cls, sent in found.items():
            caution_rows.append([name, cls, sent[:1000], src]); per_class[cls]+=1
# 같은 원료·계열 중복 제거 (I2710·I-0050 이름이 같을 때)
uniq = {}; [uniq.setdefault((r[0], r[1]), r) for r in caution_rows]
wcsv('db/nutrient_drug_caution.csv', ['nutrient_name','class_name','caution_text','caution_source'], list(uniq.values()))
generic = [ (x.get('PRDCT_NM') or x.get('RAWMTRL_NM')) for x in I2710+I0050
            if re.search(r'의약품|약물|약을 복용|약 복용', x.get('IFTKN_ATNT_MATR_CN') or '')
            and not syn_re.search(x.get('IFTKN_ATNT_MATR_CN') or '')]

# ---------- 4. 영양소 이름 별칭 (기준규격 표기 → nutrient.name) ----------
ALIAS_BASE = {
 '비타민A':'비타민 A','비타민D':'비타민 D','비타민E':'비타민 E','비타민K':'비타민 K','비타민C':'비타민 C',
 '비타민B1':'비타민 B1','비타민B2':'비타민 B2','비타민B6':'비타민 B6','비타민B12':'비타민 B12',
 '나이아신':'나이아신','판토텐산':'판토텐산','엽산':'엽산','비오틴':'비오틴','칼슘':'칼슘','마그네슘':'마그네슘','철':'철',
 '아연':'아연','구리':'구리','망간':'망간','요오드':'요오드','셀렌':'셀레늄(또는 셀렌)','셀레늄':'셀레늄(또는 셀렌)',
 '셀레늄(또는셀렌)':'셀레늄(또는 셀렌)','몰리브덴':'몰리브덴','크롬':'크롬','칼륨':'칼륨','베타카로틴':'베타카로틴',
 'EPA와DHA의합':'EPA 및 DHA 함유 유지','EPA및DHA의합':'EPA 및 DHA 함유 유지','EPA및DHA함유유지':'EPA 및 DHA 함유 유지',
 'EPA+DHA의합':'EPA 및 DHA 함유 유지','EPA와DHA':'EPA 및 DHA 함유 유지','EPA와EHA의합':'EPA 및 DHA 함유 유지',
 '판토텐산칼슘':'판토텐산',
 # 기능성 원료: 기준규격은 지표성분 이름으로 적힘 → I2710 원료명 (기준 섭취량도 지표성분 기준)
 '루테인':'마리골드꽃추출물','폴리감마글루탐산':'폴리감마글루탐산','아스타잔틴':'헤마토코쿠스 추출물',
 '실리마린':'밀크씨슬(카르두스 마리아누스) 추출물','코엔자임Q10':'코엔자임Q10','L-테아닌':'테아닌','테아닌':'테아닌',
 '옥타코사놀':'옥타코사놀 함유 유지','로사빈':'홍경천 추출물','엠에스엠(MSM)':'엠에스엠(MSM, Methyl sulfonylmethane, 디메틸설폰)',
 '엠에스엠':'엠에스엠(MSM, Methyl sulfonylmethane, 디메틸설폰)','플라보놀배당체':'은행잎 추출물','코로솔산':'바나바잎 추출물',
 '프로바이오틱스수':'프로바이오틱스',
}
S = j('supplement_c003.json'); prods = {}
for v in S.values():
    for x in v['items']: prods[x['PRDLST_REPORT_NO']] = x
pat = re.compile(r'(?:^|\n)\s*\d+\.\s*([^:\n]+?)\s*:\s*표시량\s*\(\s*([\d.,]+)\s*([^/()\d][^/()]*?)\s*/\s*([^)]*)\)')
label_cnt = collections.Counter(); unit_cnt = collections.Counter()
for r in prods.values():
    for m in pat.finditer(r.get('STDR_STND') or ''):
        label_cnt[m.group(1).strip()] += 1; unit_cnt[m.group(3).strip()] += 1
def canon_label(l):
    k = re.sub(r'\s|　|\(%\)', '', l); k = re.sub(r'함량$', '', k)
    if k in ALIAS_BASE: return ALIAS_BASE[k]
    if 'EPA' in k and 'DHA' in k: return 'EPA 및 DHA 함유 유지'        # EPA·DHA 합 표기 변형
    if re.match(r'셀[레렌]', k): return '셀레늄(또는 셀렌)'
    k2 = re.sub(r'\(.*\)$', '', k)                                    # 비타민E(dl-α-...) → 비타민E
    k2 = re.sub(r'^(비타민)([a-z])', lambda m: m.group(1)+m.group(2).upper(), k2)
    k2 = re.sub(r'^비타민D[23]$', '비타민D', k2)
    if k2 in ALIAS_BASE: return ALIAS_BASE[k2]
    if k2 in ('포스파티딜세린', '히알루론산'): return k2
    return None
alias_rows = []; unmapped = collections.Counter()
for l, c in label_cnt.items():
    n = canon_label(l)
    if n: alias_rows.append([l, n, c])
    else: unmapped[l] = c
alias_rows.sort(key=lambda r: (-r[2]))
wcsv('tables/nutrient_label_alias.csv', ['spec_label','nutrient_name','count_in_sample'], alias_rows)

# ---------- 5. 단위 정규화 ----------
def unit_key(u):
    u = u.replace('　',' ').strip().rstrip(',')
    u = u.split(',')[0].strip()           # '㎍, 120 IU' → '㎍'
    k = re.sub(r'\s+', '', u).replace('cfu','CFU').replace('㎍','µg').replace('μ','µ').replace('ug','µg').replace('mcg','µg').replace('㎎','mg')
    k = k.replace('ɑ','α').replace('a-TE','α-TE').replace('-TE','α-TE').replace('αα','α').replace('α-TF','α-TE')
    k = k.replace('mg-α-TE','mgα-TE')
    return k
CANON = {
 'mg':('mg',1,''),'µg':('µg',1,''),'g':('mg',1000,''),
 'mgα-TE':('mg',1,'비타민 E. α-토코페롤 당량'),'mgNE':('mg',1,'나이아신. 니코틴산 당량'),
 'µgRAE':('µg',1,'비타민 A. 레티놀 활성 당량'),'µgRE':('µg',1,'비타민 A. 옛 단위(RE). 레티놀은 RAE와 같고, 베타카로틴 유래분은 RAE로 다시 계산 필요'),
 'µgDFE':('µg',1,'엽산. 식이엽산 당량'),'CFU':('억CFU',1e-8,'nutrient.calc_unit이 억 CFU'),'x10^9CFU':('억CFU',10,''),'x10^8CFU':('억CFU',1,''),
 'mgαTE':('mg',1,'비타민 E. α-토코페롤 당량'),'mgDLα-TE':('mg',1,'비타민 E. 합성형(dl) 표기, α-TE로 적혀 있으면 그대로'),
}
unit_rows = []; unit_unknown = collections.Counter()
for u, c in unit_cnt.most_common():
    k = unit_key(u)
    if k in CANON: cu, f, note = CANON[k]; unit_rows.append([u, k, cu, f, note, c])
    else: unit_unknown[u] = c
# IU는 영양소마다 다름 → 별도 행
IU = [['IU (비타민 D)','IU','µg',0.025,'비타민 D: 40 IU = 1 µg',''],
      ['IU (비타민 A, 레티놀)','IU','µg',0.3,'비타민 A 레티놀: 1 IU = 0.3 µg RAE',''],
      ['IU (비타민 E, 천연 d-α)','IU','mg',0.67,'비타민 E 천연형: 1 IU = 0.67 mg α-TE',''],
      ['IU (비타민 E, 합성 dl-α)','IU','mg',0.45,'비타민 E 합성형: 1 IU = 0.45 mg α-TE','']]
wcsv('tables/unit_normalization.csv', ['unit_raw','unit_key','calc_unit','factor','note','count_in_sample'], unit_rows+IU)

print('classes', len(CLASSES), 'atc rows', sum(len(v[0]) for v in CLASSES.values()))
print('nutrients', len(nut_rows), collections.Counter(r[2] for r in nut_rows.values()), 'name>100:', long_names)
print('caution rows', len(uniq), per_class.most_common())
print('generic-only drug cautions (no class):', len(generic))
print('alias rows', len(alias_rows), 'unmapped labels top', unmapped.most_common(25))
print('unit rows', len(unit_rows), 'unknown units', unit_unknown.most_common(20))
