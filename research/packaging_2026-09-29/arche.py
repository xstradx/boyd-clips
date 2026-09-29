import json,re,math,statistics,collections
s=json.load(open('scored.json',encoding='utf-8'))
A={
 'defiance/attitude/argues':r'disrespect|argu|attitude|arrogant|cocky|talks back|smirk|laugh|mock|defian|refus|won.t|backtalk|smart mouth|thinks she|thinks he|thought',
 'caught lying/exposed':r'\blie|lying|lied|caught|expos|fake|story|doesn.t add|detail|video|evidence|busted',
 'lawyer/attorney in conflict':r'lawyer|attorney|counsel',
 'on-the-spot consequence (cuffed/custody/arrest in court)':r'cuff|on the spot|custody|arrest|remand|taken away|back in|straight to',
 'sympathy/heartbreak/second chance':r'heartbr|second chance|treatment|mercy|help|kind|compassion|tears|cries|crying|breaks down|emotional|sad',
 'heinous crime + max':r'rap\*|raped|murder|kill|child|abuse|shot|stab|s\*x|p\*rn|po\*n|molest',
 'family member in the room (mom/dad/wife/visitor)':r'\bmom\b|mother|dad\b|father|wife|husband|family|visitor|grandma|girlfriend|boyfriend',
 'appearance/props (dressed/grills/shirt)':r'dress|grill|outfit|shirt|tattoo|pajama|wearing',
 'high/drunk in court':r'\bhigh\b|drunk|intoxicat|under the influence|meth|drug test',
 'money/fraud/theft':r'fraud|stole|steal|\$|money|scam|fees|restitution|theft',
 'repeat offender/probation':r'probation|repeat|again|violat|revok|\d+(th)? (dwi|dui)',
 'plea deal rejected':r'plea',
 'teen/young/student':r'teen|student|\b1[5-9]\b|young|boy\b|kid',
}
by=collections.defaultdict(list)
for x in s:
    tl=x['title'].lower(); x['lv']=math.log10(max(x['lscore'],1e-3))
    for a,p in A.items():
        if re.search(p,tl): by[a].append(x)
allv=[x['lv'] for x in s]; base=statistics.median(allv)
print('baseline median lscore',round(10**base,2),'n',len(s))
for a,v in sorted(by.items(),key=lambda kv:-statistics.median(y['lv'] for y in kv[1])):
    lv=[y['lv'] for y in v]; top=sum(y['lscore']>=3 for y in v)/len(v)
    print(f"{10**statistics.median(lv):5.2f}x  share>=3x: {top:4.0%}  n={len(v):4d} chans={len(set(y['ch'] for y in v)):2d}  {a}")
# boyd-only
print('--- Boyd titles only')
b=[x for x in s if 'boyd' in x['title'].lower()]
print('n boyd',len(b),'median',round(10**statistics.median(x['lv'] for x in b),2))
for a,p in A.items():
    v=[x for x in b if re.search(p,x['title'].lower())]
    if len(v)<10: continue
    print(f"{10**statistics.median(y['lv'] for y in v):5.2f}x share>=3x {sum(y['lscore']>=3 for y in v)/len(v):4.0%} n={len(v):3d} {a}")
