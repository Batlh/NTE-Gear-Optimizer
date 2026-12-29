"""Nachtrag1.6 verifier Revision0,2026-12-29. Read only; UTF8/LF, plain tab split."""
from pathlib import Path
from decimal import Decimal
import sys,json,copy
CHECK_NAMES=['Kamelienfest','Nachdenkliche Katze','Immer bereit','Hungrige Klinge','Gezogene Klinge','Marschieren jenseits der Zeit','Tränen unter der Maske','Der Regen, der die Welt erschütterte','Verlorener Glanz','Die Glühwürmchen und der Wald']
TOTALS=dict(zip(['STAT_ATK','STAT_DEF','STAT_HP','STAT_CRIT_RATE','STAT_CRIT_DMG','STAT_CYCLE_INTENSITY','STAT_BREAK_INTENSITY'],map(Decimal,['28','30','420','2.50','5.00','12','12'])))
IDENTIFIERS={'CHARACTER': ['', 'ADLER', 'AKANE', 'AURELIA', 'BAICANG', 'BLACKBIRD', 'CHAOS', 'CHAR_ADLER', 'CHAR_AURELIA', 'CHAR_BAICANG', 'CHAR_CHAOS', 'CHAR_CHIZ', 'CHAR_DAFFODILL', 'CHAR_EDGAR', 'CHAR_FADIA', 'CHAR_HANIEL', 'CHAR_HATHOR', 'CHAR_HOTORI', 'CHAR_IROI', 'CHAR_JIUYUAN', 'CHAR_LACRIMOSA', 'CHAR_LINKO', 'CHAR_MINT', 'CHAR_NANALLY', 'CHAR_SAKIRI', 'CHAR_SHINKU', 'CHAR_SKIA', 'CHAR_ZANKOU', 'CHAR_ZERO', 'CHIZ', 'DAFFODILL', 'EDGAR', 'ELYMS', 'EXE', 'FADIA', 'HANIEL', 'HATHOR', 'HOTORI', 'IROI', 'JIUYUAN', 'LACRIMOSA', 'LINKO', 'MINT', 'NANALLY', 'NITSA', 'SAKIRI', 'SHINKU', 'SKIA', 'ZANKOU', 'ZERO'], 'ARK': ['ARK_A_TIME_WILL_COME', 'ARK_BE_HAPPY', 'ARK_BLOW_UP_THE_CROWD', 'ARK_BLUSHING_MIRAGE', 'ARK_CALL_OF_THE_TWISTED_CITY', 'ARK_CAMELLIA_SOCIETY', 'ARK_CLEAR_SKIES', 'ARK_CONTEMPLATIVE_CAT', 'ARK_COSMOS_DAZE_WILD_REVERIE', 'ARK_CRIME_AND_PUNISHMENT', 'ARK_DANGEROUS_GAME', 'ARK_DAY_OFF', 'ARK_DOTTED_HORIZON', 'ARK_DRAWN_BLADE', 'ARK_E8_Q', 'ARK_ECHOES_ON_HOLD', 'ARK_ETERNAL_WALTZ', 'ARK_FAILING_YOU_HEAVY_IN_MY_HEART', 'ARK_FAR_SIDE_OF_THE_MOON', 'ARK_FIRST_STEP_TO_SUCCESS', 'ARK_FLUFF_OF_FEARLESSNESS', 'ARK_FLUFF_OF_FEROCITY', 'ARK_FLUFF_OF_FINESSE', 'ARK_FLUFF_OF_FLEETNESS', 'ARK_FLUFF_OF_FORTITUDE', 'ARK_GOOD_BOYS_GRAND_ADVENTURE', 'ARK_HETHEREAUS_KEEPER', 'ARK_MARCHING_BEYOND_TIME', 'ARK_MIND_ROYALE', 'ARK_ORAORA', 'ARK_RAGING_FLAMES', 'ARK_RAVENOUS_BLADE', 'ARK_READY_READY', 'ARK_REALITY_REFUGE', 'ARK_REAL_MUSIC', 'ARK_SHINY_DAYS', 'ARK_SONG_OF_THE_WHALE', 'ARK_STELLAR_VEIL', 'ARK_TEARS_BENEATH_THE_MASK', 'ARK_THE_FOOLS_SPRING', 'ARK_THE_FORGOTTEN', 'ARK_THE_GOOD_THE_BAD_THE_BITTER', 'ARK_THE_GREAT_THIEF', 'ARK_THE_LAST_ROSE', 'ARK_THE_RAIN_THAT_SHOOK_THE_WORLD', 'ARK_THE_WRONG_GATE', 'ARK_TIME_BANDIT', 'ARK_UMBRELLA', 'ARK_US', 'ARK_VOICE_OF_THE_VOYAGER', 'ARK_WATCH_YOUR_HEADS', 'ARK_WHATS_DESIRED', 'ARK_YOUR_HAPPINESS_IS_PRICELESS', 'ARK_YOUTHFUL_FANTASY'], 'SET': ['LOST_RADIANCE', 'SET_CRIMSON_TWIN_BUTTERFLIES', 'SET_DEVILS_BLOOD_CURSE', 'SET_DIABOLOS', 'SET_FIREFLIES_FOREST', 'SET_KINGDOMS_GUARD', 'SET_LOST_RADIANCE', 'SET_QUIET_MANOR', 'SET_SHADOW_CREED', 'SET_SPEEDY_HEDGEHOG', 'SET_STREET_BOXER', 'SET_THEAS_NIGHT_TAVERN', 'SET_TINY_BIG_ADVENTURE']}

def identity_errors(data):
    errors=[]
    for name,rows in data.items():
        for row in rows:
            pairs=[]
            for col,kind in [('CharacterID','CHARACTER'),('ArkID','ARK'),('SetID','SET')]:
                if row.get(col):pairs.append((kind,row[col]))
            if row.get('ObjectKind') in IDENTIFIERS:
                for col in ['ObjectID','ProposedID']:
                    if row.get(col):pairs.append((row['ObjectKind'],row[col]))
            elif row.get('ObjectID','').startswith(('ARK_','SET_')):
                pairs.append(('ARK' if row['ObjectID'].startswith('ARK_') else 'SET',row['ObjectID']))
            for kind,key in pairs:
                if key not in IDENTIFIERS[kind]:errors.append('UNKNOWN_CANONICAL_ID')
    return errors

def validate(data):
 errors=[];src={r['SourceID'] for r in data['sources.tsv']}
 for name,rows in data.items():
  if name in ['INPUT_HASHES.tsv','MANIFEST.tsv']:continue
  for r in rows:
   refs=[r.get('SourceIDA',''),r.get('SourceIDB','')] if name=='conflicts.tsv' else [r.get('SourceID','')]
   if any(not x or x not in src for x in refs):errors.append('SOURCE')
   for k in ['ArkID','CharacterID','ObjectID','ProposedID','ArkName']:
    v=r.get(k,'').upper()
    if any(x in v for x in ['ELLIE','FLOWER_THEATER','THE FLOWER THEATER','SINCLAIR']):errors.append('FUTURE_OBJECT')
 names=data['names.tsv'];seen={}
 for r in names:
  key=tuple(r[k] for k in ['ObjectKind','ObjectID','Language'])
  if key in seen and seen[key]!=r:errors.append('DUPLICATE_CONFLICT')
  seen[key]=r
  if r['ObjectID']=='ARK_E8_Q' and r['DisplayName']!='e8=Q#':errors.append('EXACT_E8')
 for n in CHECK_NAMES:
  if not any(r['Language']=='de' and r['DisplayName']==n for r in names):errors.append('NAME_COUNTERCHECK')
 totals={k:Decimal(0) for k in TOTALS};levels=set();keys=set()
 try:
  for r in data['puka_levels.tsv']:
   l=int(r['Level']);levels.add(l);key=(l,r['StatID'])
   if key in keys:errors.append('PUKA_DUPLICATE')
   keys.add(key);totals[r['StatID']]+=Decimal(r['Increment'])
   if r['Scope']!='ACTIVE_TEAM_ONLY':errors.append('PUKA_SCOPE')
  if totals!=TOTALS:errors.append('PUKA_SUM')
  if levels!=set(range(1,21)):errors.append('PUKA_LEVELS')
  for r in data['puka_counterchecks.tsv']:
   observed=sum(Decimal(x['Increment']) for x in data['puka_levels.tsv'] if x['StatID']==r['StatID'] and int(x['Level'])<=int(r['Level']))
   if observed!=Decimal(r['CumulativeValue']):errors.append('PUKA_CORROBORATION')
 except Exception:errors.append('PUKA_FORMAT')
 bond=data['bond_bonus.tsv'];valid=[r for r in bond if r['CharacterID']!='ZERO']
 if len(valid)!=26 or len({r['CharacterID'] for r in valid})!=26:errors.append('BOND_COVERAGE')
 if any(r['BondLevel']!='10' for r in bond):errors.append('BOND_LEVEL')
 if any(r['Scope']!='UNVERIFIED' or r['PanelEffect']!='UNVERIFIED' for r in bond):errors.append('BOND_UNPROVEN_SCOPE')
 for name,columns in [('ark_mixing.tsv',['ArkID','MixingLevel','Field','SourceID']),('arks.tsv',['ArkID','SourceID']),('ark_level_observations.tsv',['ArkID','SourceLevelColumn','SourceID'])]:
  seen={}
  for r in data[name]:
   key=tuple(r[k] for k in columns)
   if key in seen and seen[key]!=r:errors.append('DUPLICATE_CONFLICT')
   seen[key]=r
 return sorted(set(errors+identity_errors(data)))
def main():
 root=Path(sys.argv[1]);data={};struct=[]
 import hashlib
 if hashlib.sha256(Path('D:\\NTE Research Audit Claude\\builder\\v029_phase2a\\stand_20261228_01\\REPO_SNAPSHOT.zip').read_bytes()).hexdigest()!='32caff8316b2c0e89975defb5f3654b805a921a07c3cf6acc49ee54c526a41fe':raise SystemExit('BOUND_SNAPSHOT_HASH_MISMATCH')
 if hashlib.sha256((root/'BOUND_IDENTIFIERS.json').read_bytes()).hexdigest()!='359bf1f6b259e05d6cd3c945c36e51654604a73d98979dc45026da6c01a361b6':raise SystemExit('BOUND_IDENTIFIERS_HASH_MISMATCH')
 for p in root.glob('*.tsv'):
  if p.name=='MANIFEST.tsv':continue
  b=p.read_bytes()
  if b.startswith(b'\xef\xbb\xbf') or b'\r' in b:struct.append('ENCODING:'+p.name)
  lines=b.decode('utf-8').splitlines();h=lines[0].split('\t');rows=[]
  for line in lines[1:]:
   parts=line.split('\t')
   if len(parts)!=len(h):struct.append('COLUMNS:'+p.name)
   rows.append(dict(zip(h,parts)))
  data[p.name]=rows
 errors=struct+validate(data);tests=[]
 def probe(label,edit,expected):
  d=copy.deepcopy(data);edit(d);found=validate(d);tests.append(dict(Name=label,Expected=expected,Detected=expected in found,Errors=found))
 probe('obsolete_akane_id',lambda d:d['bond_bonus.tsv'][0].update(CharacterID='AKANE_RIN'),'UNKNOWN_CANONICAL_ID')
 probe('unknown_character_id',lambda d:d['bond_bonus.tsv'][0].update(CharacterID='UNKNOWN_CHARACTER'),'UNKNOWN_CANONICAL_ID')
 probe('unknown_ark_id',lambda d:d['arks.tsv'][0].update(ArkID='ARK_UNKNOWN'),'UNKNOWN_CANONICAL_ID')
 probe('unknown_set_id',lambda d:next(r for r in d['names.tsv'] if r['ObjectKind']=='SET').update(ObjectID='SET_UNKNOWN'),'UNKNOWN_CANONICAL_ID')
 probe('wrong_name',lambda d:d['names.tsv'][next(i for i,r in enumerate(d['names.tsv']) if r['DisplayName']=='Kamelienfest')].update(DisplayName='Wrong'),'NAME_COUNTERCHECK')
 probe('wrong_puka_sum',lambda d:d['puka_levels.tsv'][0].update(Increment='999'),'PUKA_SUM')
 probe('wrong_puka_scope',lambda d:d['puka_levels.tsv'][0].update(Scope='ACCOUNT_WIDE'),'PUKA_SCOPE')
 probe('unknown_source',lambda d:d['arks.tsv'][0].update(SourceID='MISSING'),'SOURCE')
 def dup(d):
  r=dict(d['names.tsv'][0]);r['DisplayName']='Other';d['names.tsv'].append(r)
 probe('conflicting_identity',dup,'DUPLICATE_CONFLICT')
 probe('wrong_e8',lambda d:next(r for r in d['names.tsv'] if r['ObjectID']=='ARK_E8_Q').update(DisplayName='E8=Q#'),'EXACT_E8')
 probe('invented_bond_scope',lambda d:d['bond_bonus.tsv'][0].update(Scope='ACCOUNT_WIDE'),'BOND_UNPROVEN_SCOPE')
 probe('future_object',lambda d:d['arks.tsv'][0].update(ArkID='ARK_THE_FLOWER_THEATER'),'FUTURE_OBJECT')
 result=dict(pass_=not errors and all(t['Detected'] for t in tests),errors=errors,tests=tests,table_rows={n:len(r) for n,r in data.items()});print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['pass_'] else 1
if __name__=='__main__':sys.exit(main())
