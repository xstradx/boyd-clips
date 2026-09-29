import json,re,math,collections,statistics
s=json.load(open('scored.json',encoding='utf-8'))
def feats(t):
    tl=t.lower(); w=re.findall(r"[A-Za-z0-9'’*$]+",t)
    caps=[x for x in w if len(x)>=3 and x.isupper()]
    F={}
    F['len>70']=len(t)>70
    F['len<50']=len(t)<50
    F['caps_word_any']=len(caps)>0
    F['caps_words>=3']=len(caps)>=3
    F['has_judge_name']=bool(re.search(r'judge (boyd|fleischer|west|simpson|middleton)',tl))
    F['quote_marks']=bool(re.search(r'["“”]',t))
    F['exclaim']='!' in t
    F['question']='?' in t
    F['dash_or_pipe_2part']=bool(re.search(r'—|–| - |\|',t))
    F['ellipsis']='...' in t or '…' in t
    F['digit']=bool(re.search(r'\d',t))
    F['money_$']='$' in t
    F['emoji']=bool(re.search(r'[\U0001F300-\U0001FAFF]',t))
    F['role_family(mom/dad/mother/father/grandma/wife)']=bool(re.search(r'\b(mom|mother|dad|father|grandma|grandmother|wife|husband|son|daughter|baby)\b',tl))
    F['role_teen/student/boy/girl']=bool(re.search(r'\b(teen|student|boy|girl|kid|17-year|18-year|19)\b',tl))
    F['label_insult(entitled/arrogant/cocky/karen/punk/thug/brat/monster)']=bool(re.search(r'entitled|arrogant|cocky|karen|punk|thug|brat|monster|smug|greedy|nasty|evil',tl))
    F['profession(lawyer/attorney/cop/nurse/teacher/pastor)']=bool(re.search(r'lawyer|attorney|cop\b|officer|nurse|teacher|pastor|doctor|veteran',tl))
    F['outcome_word(prison/sentence/jail/years)']=bool(re.search(r'prison|sentence|jail|years|max',tl))
    F['judge_violence_verb(slams/destroys/rips/snaps/hammers)']=bool(re.search(r'slam|destroy|rips|snaps|hammer|tears|crush|explod|rage|nuclear|humiliat|owns|shuts down',tl))
    F['reaction_word(shock/stun/reaction/breaks down/cries/regret)']=bool(re.search(r'shock|stun|reaction|breaks down|cries|crying|regret|vanish|melts',tl))
    F['severe_crime(murder/kill/rap/child/abuse/shot)']=bool(re.search(r'murder|kill|rap\*|raped|child|abuse|shot|shoot|stab|s\*x|p\*rn|po\*n',tl))
    F['censor_asterisk']='*' in t
    F['then/until_twist']=bool(re.search(r'\b(then|until|but)\b',tl))
    F['compilation(top N/compilation/moments)']=bool(re.search(r'top \d|compilation|moments|of all time',tl))
    F['update/part']=bool(re.search(r'update|part \d|day \d',tl))
    F['specific_number_detail(\d+ (years|dui|times|probations))']=bool(re.search(r'\d+\s*(years|year|dui|dwi|times|probations|felonies|arrests|months|k\b)',tl))
    F['begs/wants_probation']=bool(re.search(r'beg|probation|plea',tl))
    F['you/second_person_or_first_person_quote']=bool(re.search(r"\b(i|i'm|you|you're|my)\b",tl))
    return F
by=collections.defaultdict(list)
for x in s:
    x['lv']=math.log10(max(x['lscore'],1e-3)); x['F']=feats(x['title']); by[x['ch']].append(x)
names=list(s[0]['F'].keys())
res=[]
for f in names:
    diffs=[];wts=[];n1=0
    for ch,v in by.items():
        a=[x['lv'] for x in v if x['F'][f]]; b=[x['lv'] for x in v if not x['F'][f]]
        if len(a)>=5 and len(b)>=5:
            diffs.append(statistics.median(a)-statistics.median(b)); wts.append(min(len(a),len(b))); n1+=len(a)
    if not diffs: continue
    m=sum(d*w for d,w in zip(diffs,wts))/sum(wts)
    pos=sum(d>0 for d in diffs)
    res.append((m,f,len(diffs),pos,n1))
for m,f,k,pos,n1 in sorted(res,reverse=True):
    print(f"{10**m:5.2f}x  channels={k:2d} positive_in={pos:2d}  n_with={n1:4d}  {f}")
