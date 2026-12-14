# 증상-효능 매핑표, 위험 증상 목록 (e약은요 효능 문장으로 검증)
import json, re, csv, sys, os, collections
SRC, OUT = sys.argv[1], sys.argv[2]
def wcsv(path, header, rows):
    os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
    with open(os.path.join(OUT, path), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
E = json.load(open(os.path.join(SRC,'easy_drug.json'), encoding='utf-8'))
EF = [(x['itemSeq'], x['itemName'], re.sub(r'\s+',' ', x.get('efcyQesitm') or '')) for x in E]

# id, 분류, 사용자 표현(|), 효능 키워드(|, e약은요 efcyQesitm에 그대로 나오는 말), 같이 볼 위험 증상, 메모
SYM = [
 ('HEADACHE','통증','머리 아파|머리가 아파|두통|머리가 지끈|머리 무거워|편두통','두통|편두통|머리무거움','SUDDEN_SEVERE_HEADACHE|STROKE_SIGNS|HEAD_INJURY',''),
 ('FEVER','감기·호흡기','열나|열이 나|열이 있어|미열|고열|몸이 뜨거','발열|해열','HIGH_FEVER_STIFF_NECK|HIGH_FEVER_PERSIST',''),
 ('COLD','감기·호흡기','감기|몸살|으슬으슬|오한|춥고 떨려','감기|오한|몸살','DYSPNEA',''),
 ('SORE_THROAT','감기·호흡기','목 아파|목이 아파|목이 따가|목이 칼칼|침 삼킬 때 아파|인후통','인후통|인두염|후두염','DYSPNEA|ANAPHYLAXIS',''),
 ('COUGH','감기·호흡기','기침|콜록','기침','DYSPNEA|BLOODY_SPUTUM',''),
 ('PHLEGM','감기·호흡기','가래|객담','가래|거담|객담','BLOODY_SPUTUM',''),
 ('RUNNY_NOSE','감기·호흡기','콧물|재채기|코가 흘러','콧물|재채기','',''),
 ('NASAL_CONGESTION','감기·호흡기','코막힘|코가 막혀|코 막혀','코막힘','',''),
 ('ALLERGIC_RHINITIS','알레르기','비염|알레르기 비염|꽃가루','알레르기성 비염|코염','',''),
 ('MUSCLE_PAIN','통증','근육통|근육이 아파|몸이 쑤셔|온몸이 쑤셔','근육통','',''),
 ('JOINT_PAIN','통증','관절|무릎이 아파|무릎 아파|손가락 마디','관절통|관절염|관절증','','관절염 효능은 진통소염제·외용제가 많음'),
 ('BACK_PAIN','통증','허리 아파|허리가 아파|요통|허리 통증','요통|허리통|요천통','',''),
 ('SHOULDER_NECK','통증','어깨 결려|어깨결림|목 결려|목결림|어깨가 아파','어깨결림|목결림|견통|어깨관절주위염','CHEST_PAIN','왼쪽 어깨·팔 통증이 가슴 통증과 함께면 위험 증상'),
 ('NEURALGIA','통증','신경통|찌릿찌릿|저려','신경통','',''),
 ('MENSTRUAL_PAIN','통증','생리통|월경통|생리 때 배 아파','월경통|생리통|월경곤란','',''),
 ('TOOTHACHE','구강','이가 아파|이 아파|치통|이빨 아파|이 뽑은 뒤','치통|발치','',''),
 ('GUM','구강','잇몸|잇몸이 붓|잇몸에서 피','치은염|치주염|잇몸','',''),
 ('MOUTH_ULCER','구강','입병|입안이 헐|입안 헐|혓바늘|입술 갈라|입꼬리','구내염|구순염|구각염|설염','',''),
 ('COLD_SORE','구강','입술 물집|입술에 물집|헤르페스','구순포진|단순포진','',''),
 ('INDIGESTION','소화기','소화가 안|더부룩|체했|체한|배가 빵빵|속이 더부룩|과식','소화불량|위부팽만|복부팽만|과식|체함|식체|소화촉진','SEVERE_ABDOMINAL',''),
 ('HEARTBURN','소화기','속쓰림|속이 쓰려|신물|위산|트림|가슴이 타','속쓰림|위산과다|신트림|식도역류','CHEST_PAIN','가슴이 타는 느낌은 가슴 통증과 구분 필요'),
 ('STOMACH_ACHE','소화기','위가 아파|명치|위통|배 아파|배가 아파','위통|위염|위부불쾌감|복통','SEVERE_ABDOMINAL|BLACK_STOOL',''),
 ('NAUSEA','소화기','메스꺼|울렁거려|토할 것 같|구역|토했|구토','구역|구토|메스꺼','BLOODY_VOMIT|HEAD_INJURY',''),
 ('DIARRHEA','소화기','설사|배탈|묽은 변|물똥','설사|묽은 변|토사|장염','BLACK_STOOL|SEVERE_ABDOMINAL',''),
 ('CONSTIPATION','소화기','변비|변이 안 나와|화장실을 못 가','변비','',''),
 ('GAS','소화기','가스|방귀|배에 가스','장내이상발효|장내 이상발효|가스','',''),
 ('MOTION_SICKNESS','소화기','멀미|차멀미|배멀미','멀미','',''),
 ('ITCH','피부','가려워|가렵|간지러','가려움|소양','ANAPHYLAXIS',''),
 ('ECZEMA','피부','습진|피부염|피부가 빨갛|피부 트러블','습진|피부염','SEVERE_SKIN_REACTION',''),
 ('HIVES','피부','두드러기|피부가 부풀어','두드러기','ANAPHYLAXIS',''),
 ('INSECT_BITE','피부','벌레 물|모기 물|벌레에 물','벌레물린|벌레 물린','ANAPHYLAXIS','벌에 쏘인 뒤 숨참·붓기는 위험 증상'),
 ('BURN','피부','데었|화상|햇볕에 탔|뜨거운 물에','화상|화끈거리는','SEVERE_BURN',''),
 ('WOUND','피부','상처|베였|긁혔|까졌','상처|창상|찰과상|찢긴','HEAVY_BLEEDING',''),
 ('SPRAIN_BRUISE','통증','삐었|접질|멍|타박|부딪혔','염좌|타박|좌상|삔','',''),
 ('ATHLETES_FOOT','피부','무좀|발가락 사이 가려|사타구니 가려','족부백선|백선|무좀|완선|진균','',''),
 ('ACNE','피부','여드름|뾰루지|종기','여드름|모낭염|종기','',''),
 ('EYE_FATIGUE','눈','눈이 피로|눈이 침침|눈이 뻑뻑','눈의 피로|눈의 침침','VISION_LOSS',''),
 ('EYE_ITCH','눈','눈이 가려|눈 가려|눈이 충혈|눈이 빨개','눈의 가려움|결막충혈|결막염','VISION_LOSS',''),
 ('DRY_EYE','눈','눈이 건조|안구건조','눈의 건조','',''),
 ('EAR_PAIN','귀','귀가 아파|귀 아파|귀 통증','귀의 통증|귀통증','',''),
 ('FATIGUE','전신','피곤|피로|기운이 없|기력이 없','육체피로|자양강장|허약체질|체력','',''),
 ('NUMBNESS_COLD','전신','손발 저려|손발이 저려|손발이 차|수족냉증','수족저림|수족냉증|말초혈행','STROKE_SIGNS','한쪽만 갑자기 저리면 위험 증상'),
 ('HEMORRHOID','기타','치질|치핵|항문이 아파','치질|치핵','BLACK_STOOL',''),
 ('INSOMNIA','기타','잠이 안 와|불면|잠을 못','불면|수면','','일반의약품 수면유도제는 노인 주의 성분이 많음'),
]
# 위험 증상: 약 정보 없이 바로 119·진료 안내 (공개 응급 안내 자료 기준 초안, 의료진·출처 검수 필요)
DANGER = [
 ('CHEST_PAIN','가슴 통증','가슴이 아파|가슴이 조여|가슴이 답답|가슴을 짓누르|가슴 통증','119','심근경색 의심'),
 ('DYSPNEA','숨쉬기 힘듦','숨쉬기 힘들|숨이 차|숨이 안 쉬어|호흡곤란|숨막혀','119',''),
 ('STROKE_SIGNS','뇌졸중 의심','한쪽 팔다리|한쪽 얼굴|말이 어눌|발음이 이상|입이 돌아|한쪽이 마비|갑자기 저려','119','얼굴·팔·말 이상은 시간 다툼'),
 ('SUDDEN_SEVERE_HEADACHE','갑작스러운 극심한 두통','갑자기 머리가 깨질|생애 최악의 두통|머리가 터질|벼락 두통','119','지주막하출혈 의심'),
 ('LOSS_OF_CONSCIOUSNESS','의식 저하·실신','정신을 잃|기절|쓰러졌|의식이 없|깨워도 안 일어','119',''),
 ('CONFUSION','갑작스러운 혼란','횡설수설|사람을 못 알아|갑자기 헛소리','119',''),
 ('SEIZURE','경련','경련|발작|몸이 떨리며 굳','119',''),
 ('ANAPHYLAXIS','심한 알레르기 반응','입술이 부어|혀가 부어|얼굴이 부어|목이 조여|목이 부어 숨|온몸에 두드러기','119','약·벌 쏘임 뒤라면 아나필락시스 의심'),
 ('HEAVY_BLEEDING','멈추지 않는 출혈','피가 안 멈춰|피가 계속|출혈이 심','119',''),
 ('BLOODY_VOMIT','피를 토함','피를 토|토했는데 피|커피색 구토','119',''),
 ('BLOODY_SPUTUM','피가 섞인 가래·기침','가래에 피|기침에 피|피를 기침','진료',''),
 ('BLACK_STOOL','검은 변·피 섞인 변','검은 변|짜장 같은 변|변에 피|혈변','진료','위장 출혈 의심. 어지러움 동반 시 119'),
 ('SEVERE_ABDOMINAL','갑작스러운 심한 복통','배가 너무 아파|배가 딱딱|배가 찢어질|극심한 복통','119',''),
 ('HIGH_FEVER_STIFF_NECK','고열과 목 뻣뻣함','열나고 목이 뻣뻣|목이 안 숙여|열에 의식이 흐','119','뇌수막염 의심'),
 ('HIGH_FEVER_PERSIST','계속되는 고열','열이 3일|열이 사흘|열이 안 내려|39도|40도','진료',''),
 ('VISION_LOSS','갑작스러운 시력 이상','갑자기 안 보여|앞이 안 보여|시야가 가려|두 개로 보여','119',''),
 ('SEVERE_SKIN_REACTION','심한 피부 반응','피부가 벗겨|물집이 온몸|입안까지 헐고 열','진료','약 먹은 뒤라면 중증 약물 이상반응(스티븐스-존슨) 의심, 바로 응급실'),
 ('HYPOGLYCEMIA','저혈당 의심','식은땀|손이 떨리고 어지러|저혈당','진료','당뇨약을 먹는 사용자: 의식이 흐리면 119'),
 ('OVERDOSE','약을 너무 많이 먹음','약을 한꺼번에|약을 많이 먹|두 번 먹었|과다복용','119','먹은 약과 양을 확인해 119에 알림'),
 ('HEAD_INJURY','머리 부상 뒤 증상','머리를 부딪|넘어져서 머리|머리 다친 뒤 토','119',''),
 ('SEVERE_BURN','넓거나 깊은 화상','화상이 넓|물집이 크게|얼굴에 화상','진료',''),
 ('PALPITATION_FAINT','두근거림과 어지러움','심장이 너무 빨리|두근거리고 어지러|맥이 불규칙','119',''),
 ('SELF_HARM','자해·자살 생각','죽고 싶|자해|살기 싫','109','자살예방 상담전화 109, 위급하면 119. 약 정보 대신 상담 연결'),
]
hit_rows=[]; prob=[]
for sid,cat,ex,kws,danger,note in SYM:
    ks = kws.split('|')
    matched = [(seq,nm) for seq,nm,t in EF if any(k in t for k in ks)]
    per_kw = {k: sum(1 for seq,nm,t in EF if k in t) for k in ks}
    zero = [k for k,v in per_kw.items() if v==0]
    if zero: prob.append((sid, zero))
    # 12/11 결정: 증상 문의는 성분명만 안내 (제품 예시는 추천으로 보일 수 있어 표에 남기지 않음)
    hit_rows.append([sid,cat,ex,kws,danger,len(matched),note])
wcsv('tables/symptom_efficacy.csv', ['symptom_id','category','user_expressions','efficacy_keywords','danger_check','otc_count_in_easy_drug','note'], hit_rows)
wcsv('tables/danger_symptoms.csv', ['danger_id','name','user_expressions','action','note'], DANGER)
ids = {d[0] for d in DANGER}
bad = [(s[0], x) for s in SYM for x in s[4].split('|') if x and x not in ids]
print('symptoms', len(SYM), 'danger', len(DANGER), 'bad danger refs', bad)
print('keywords with 0 hits', prob)
for r in hit_rows: print(r[0], r[5])
# 오탐 점검: 효능 키워드가 엉뚱한 문장에 걸리는지 표본
for k in ['가스','체력','수면','진균','모기','역류','복통','찢긴']:
    s=[t[:70] for seq,nm,t in EF if k in t][:2]; print('CHECK',k,s)
