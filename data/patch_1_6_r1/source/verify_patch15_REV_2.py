from pathlib import Path
import json,re,hashlib,zipfile,io,csv,copy,sys,datetime,collections
from decimal import Decimal as N
ROOT=Path(r"C:\Users\Hades\Documents\NTE Research Audit Claude")
S=ROOT/"research/v029_patch15/stand_20261125_03"
D=Path(sys.argv[1]) if len(sys.argv)>1 else S/"delivery_REV_4"
report=Path(sys.argv[2]) if len(sys.argv)>2 else D/"VALIDATION_REPORT.json"
sha=lambda b:hashlib.sha256(b).hexdigest()
def plain(p):
 b=p.read_bytes();assert not b.startswith(b"\xef\xbb\xbf") and b"\r" not in b and b.endswith(b"\n"),str(p)
 lines=b.decode("utf8").splitlines();h=lines[0].split("\t")
 assert len(set(h))==len(h) and all(len(l.split("\t"))==len(h) for l in lines[1:]),str(p)
 return [dict(zip(h,l.split("\t"))) for l in lines[1:]]
T={p.name:plain(p) for p in D.glob("*.tsv")}
E=json.loads((D/"numeric_source_evidence.json").read_text(encoding="utf8"))
B=json.loads((ROOT/"research/v029_patch15/stand_20261125_02/SOURCE_BUNDLE_NGA_QQ.json").read_text(encoding="utf8"))
Z=zipfile.ZipFile(ROOT/"research/N5D/NTE_v028_RECONCILED_R4_ERRATUM_4_REV_5_N5D_REV_1.zip")
def zr(n):return list(csv.DictReader(io.StringIO(Z.read(n).decode()),delimiter="\t"))
results=[]
def run(id,fn):
 try:detail=fn();results.append(dict(CheckID=id,Result="PASS",Detail=detail))
 except Exception as x:results.append(dict(CheckID=id,Result="FAIL",Detail=repr(x)))
def check(cond,msg):
 if not cond:raise AssertionError(msg)
def inputs():
 for r in T["input_hashes.tsv"]:
  check(sha((ROOT/r["Path"]).read_bytes())==r["ExpectedSHA256"]==r["ActualSHA256"],r["Path"])
 return len(T["input_hashes.tsv"])
def baseline():
 for r in T["baseline_bindings.tsv"]:
  b=Z.read(r["Member"]);check(sha(b)==r["SHA256"] and len(b)==int(r["Bytes"]),r["Member"])
 return len(T["baseline_bindings.tsv"])
def provenance(t):
 sm={r["SourceID"]:r for r in t["sources.tsv"]}
 for n,rows in t.items():
  for i,r in enumerate(rows):
   if n=="conflicts.tsv":
    for s in ["A","B"]:
     check(r["SourceID"+s] in sm and r["RetrievedAtUTC"+s]==sm[r["SourceID"+s]]["RetrievedAtUTC"] and r["EvidenceClass"+s],(n,i,s))
   else:
    check(r.get("SourceID") in sm and r.get("RetrievedAtUTC") and r.get("EvidenceClass"),(n,i,"missing provenance"))
    if n not in ["input_hashes.tsv","baseline_bindings.tsv","sources.tsv"]:
     check(r["RetrievedAtUTC"]==sm[r["SourceID"]]["RetrievedAtUTC"],(n,i,"time mismatch"))
   if r.get("RetrievedAtUTC"):check(datetime.datetime.fromisoformat(r["RetrievedAtUTC"].replace("Z","+00:00")).utcoffset().total_seconds()==0,(n,i,"not UTC"))
 for r in t["source_observations.tsv"]:
  check(sha((D/r["RetainedEvidence"]).read_bytes())==r["RetainedEvidenceSHA256"],("retained hash",r["SourceID"]))
 return sum(map(len,t.values()))
def master(t):
 original={}
 for code,gid,v in zip(E["QQMasterCodeOrder"],E["QQMasterGameIDs"],B["masterStats"]):
  nums=tuple(v[-3:]);k=code.lower()
  if k in original:check(original[k][0]==nums,k);original[k][1].append(gid)
  else:original[k]=(nums,[gid])
 check(len(original)==26 and E["QQMasterStats"]==B["masterStats"],"source binding")
 actual={}
 for r in t["characters.tsv"]:
  k=r["SourceCode"].lower();check(k not in actual,"duplicate master")
  actual[k]=(tuple(r["Master"+x] for x in ["ATK","HP","DEF"]),r["SourceGameIDs"].split(";"))
 check(original==actual,"master values or IDs")
 check(next(r for r in t["characters.tsv"] if r["CharacterID"]=="ZERO")["CharacterName"]=="Zero","Zero name")
 return len(actual)*3
def components(t):
 expected={r[0]:tuple(r[1:4]) for r in B["componentRows"]}
 actual={}
 by=collections.defaultdict(lambda:{"lv":set(),"stage":set()})
 for r in t["character_components.tsv"]:
  key=r["SourceRowKey"];check(key not in actual,("duplicate",key))
  actual[key]=tuple(r[x] for x in ["ATK","DEF","HP"])
  m=re.fullmatch(r"(.+)_(lv|stage)_(\d+)",key);check(m is not None,key)
  by[m[1].lower()][m[2]].add(int(m[3]))
  check(r["Interpolation"]=="FALSE" and r["ValueBasis"]=="SEPARATE_LOOKUP_COMPONENT_NOT_PANEL",key)
  check((r["Level"]==m[3] and r["AscensionStage"]=="") if m[2]=="lv" else (r["AscensionStage"]==m[3] and r["Level"]==""),key)
 check(expected==actual,"component source mismatch")
 for code,v in by.items():check(v["lv"]==set(range(1,81)) and v["stage"]==set(range(1,7)),code)
 check(len(by)==26,"code count")
 return len(actual)
def old_components():
 old=zr("N3B2_QQ_LEVEL_ASCENSION_SOURCE_2026-10-04_REV_1.tsv")
 now={r["SourceRowKey"]:r for r in T["character_components.tsv"]}
 for r in old:
  c=now[r["RowName"]]
  check(tuple(r[k] for k in ["攻击力","防御力","生命值"])==tuple(c[k] for k in ["ATK","DEF","HP"]),r["RowName"])
 added=set(now)-{r["RowName"] for r in old}
 check(len(old)==2064 and len(added)==172 and {now[k]["CharacterID"] for k in added}=={"EXE","ELYMS"},"old/new count")
 return dict(Unchanged=len(old),New=len(added))
def equipment(t):
 mp={"HP":"STAT_HP","HP%":"STAT_HP_PCT","ATK":"STAT_ATK","ATK%":"STAT_ATK_PCT","DEF":"STAT_DEF","DEF%":"STAT_DEF_PCT","CRIT Rate":"STAT_CRIT_RATE","CRIT DMG":"STAT_CRIT_DMG","Universal DMG%":"STAT_UNIVERSAL_DMG","Healing Bonus":"STAT_HEALING","Break Intensity":"STAT_BREAK","Cycle Intensity":"STAT_CYCLE"}
 for n in ["Anima","Chaos","Cosmos","Incantation","Lakshana","Psyche","Mental"]:mp[n+" DMG%"]="STAT_"+n.upper()+"_DMG"
 expectedM={};expectedC={}
 for i,tbl in enumerate(E["ModuleTablesSSelected"]):
  main=i in [0,2];module=i in [2,3]
  for row in tbl[1:]:
   for col,val in enumerate(row[1:]):
    nums=re.findall(r"\d+(?:\.\d+)?",val)
    for j,v in enumerate(nums):
     lev=str(j*20) if main else ""
     if module:expectedM[("S",["II","III","IV"][col],"MAIN" if main else "SUB",mp[row[0]],lev)]=N(v)
     else:expectedC[(["B","A","S"][col],"MAIN" if main else "SUB",mp[row[0]],lev)]=N(v)
 actualM={(r["Rarity"],r["ModuleType"],r["StatKind"],r["StatID"],r["EnhancementLevel"]):N(r["Value"]) for r in t["modules.tsv"]}
 actualC={(r["Rarity"],r["StatKind"],r["StatID"],r["EnhancementLevel"]):N(r["Value"]) for r in t["cartridges.tsv"]}
 check(actualM==expectedM,"module source mismatch");check(actualC==expectedC,"cartridge source mismatch")
 check(len(actualM)==len(t["modules.tsv"]) and len(actualC)==len(t["cartridges.tsv"]),"duplicate equipment")
 return dict(Modules=len(actualM),Cartridges=len(actualC))
def mixing(t):
 expected={}
 for r in E["NevernessMixingValues"]:
  sid="NV_ECHO" if r["ArkID"].endswith("HOLD") else "NV_DOTTED"
  expected[(r["ArkID"],str(r["MixingLevel"]),r["Field"],sid)]=N(r["Value"])
 # The source token trace is retained separately from the authoring tables.
 tr={r["Line"]:r["NumericTokens"] for r in E["AdditionalNumericTokenTrace"] if r["SourceID"]=="PW_ARCS"}
 lists={("ARK_ECHOES_ON_HOLD","ATK_PCT"):tr["266"],("ARK_ECHOES_ON_HOLD","TEAM_DEF_IGNORE"):tr["267"][1:6],("ARK_ECHOES_ON_HOLD","WEARER_EXTRA_DEF_IGNORE"):tr["267"][6:11],("ARK_ECHOES_ON_HOLD","TEAM_COSMOS_RES_IGNORE"):tr["267"][12:17],("ARK_DOTTED_HORIZON","CRIT_DMG"):tr["234"],("ARK_DOTTED_HORIZON","WEARER_SUMMON_DMG"):tr["236"][:5],("ARK_DOTTED_HORIZON","FIELD_SUMMON_DMG_PER_STACK"):tr["236"][6:11]}
 for (aid,f),vals in lists.items():
  for mix,v in enumerate(vals,1):expected[(aid,str(mix),f,"PW_ARCS")]=N(v)
 actual={(r["ArkID"],r["MixingLevel"],r["Field"],r["SourceID"]):N(r["Value"]) for r in t["ark_mixing.tsv"]}
 check(len(actual)==len(t["ark_mixing.tsv"])==70,"mixing duplicate/count")
 for key,v in expected.items():check(actual.get(key)==v,("mixing",key,v,actual.get(key)))
 for f,v in E["IcyVeinsEchoM1"]["Values"].items():expected[("ARK_ECHOES_ON_HOLD","1",f,"IV_ECHO")]=N(v)
 check(actual==expected,"mixing key/value coverage")
 return dict(DirectNumericChecks=len(expected),Qualification="Alle Reihen an getrennte Zahlenbelege gebunden; kein automatischer Quellengewinner")

def target(t):
 mp={"STAT_HP":"HP","STAT_ATK":"ATK","STAT_CRIT_RATE":"Crit Rate","STAT_CRIT_DMG":"Crit DMG","STAT_UNIVERSAL_DMG":"Universal DMG","STAT_COSMOS_DMG":"Cosmos DMG","STAT_LAKSHANA_DMG":"Lakshana DMG","STAT_CYCLE":"Cycle Intensity"}
 for r in t["guide_targets.tsv"]:
  lines=E["WebNumericLines"][r["SourceID"]]
  matches=[v for v in lines.values() if v.strip().startswith("* "+mp[r["StatID"]]+":")]
  values=[]
  for v in matches:
   ns=re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?",v.split(":",1)[1])
   values.append(tuple(N(x.replace(",","")) for x in ns))
  val=(N(r["Minimum"]),)+( (N(r["RangeUpper"]),) if r["RangeUpper"] else ())
  check(val in values,("target source",r))
  check(r["BasisStatus"]=="BASIS_UNVERIFIED" and r["UpperIsCap"]=="FALSE" and all(r[x]=="" for x in ["MixingLevel","AwakeningChoice","TeamSolo","ExcludedBonusAmount"]),("guessed context",r))
 check(len(t["guide_targets.tsv"])==36,"target count")
 return len(t["guide_targets.tsv"])
def arc_ranking(t):
 for r in t["guide_arc_rankings.tsv"]:
  lines={int(k):v for k,v in E["WebNumericLines"][r["SourceID"]].items()}
  h=[k for k,v in lines.items() if v=="#### "+r["ArkName"] and lines.get(k+2)=="(M"+r["MixingLevel"]+")"]
  valid=False
  for k in h:
   before={i:v for i,v in lines.items() if k-10<=i<k}
   if str(r["SourceRank"]) not in before.values():continue
   label="Solo" if r["TeamSolo"]=="SOLO" else "Team"
   val=label+" "+(r["ReportedPercent"]+"%" if r["ReportedPercent"] else "-")
   if val in before.values():valid=True
  check(valid,("arc source",r["CharacterID"],r["ArkName"],r["TeamSolo"]))
  check(r["ComputedPerformanceQuotient"]=="" and r["AwakeningChoice"]=="" and r["TeamSetup"]=="","invented quotient/context")
 sp=[r for r in t["guide_arc_rankings.tsv"] if r["SourceCategory"]=="SPECIALIST"]
 check(len(sp)==2 and all(r["SourceRank"]=="1" and r["ReportedPercent"]=="" for r in sp),"specialist")
 return len(t["guide_arc_rankings.tsv"])
def release(t):
 for r in t["characters.tsv"]+t["character_components.tsv"]:
  check(r["SourcePatch"]=="UNVERIFIED","QQ release confirmation invented")
  if r["CharacterID"]=="EXE":check(r["DataStatus"]=="PRE_RELEASE_SOURCE","Exe released")
 for n in ["arks.tsv","ark_mixing.tsv","ark_level_gaps.tsv"]:
  for r in t[n]:
   if r["ArkID"].endswith("HORIZON"):check(r["DataStatus"]=="PRE_RELEASE_SOURCE","Dotted released")
 for r in t["ark_level_gaps.tsv"]:check(r["DataStatus"] in ["UNVERIFIED","PRE_RELEASE_SOURCE"] and r["Interpolation"]=="FORBIDDEN_THIS_DATASET","invented curve")
 for r in t["arks.tsv"]:check(r["Level"]=="","inferred ark level")
 p=t["puka.tsv"][0];check(all(p[k]=="" for k in ["ChangeIn15","TrainingValues","Scope","PanelEffect"]),"Puka guessed")
 for r in t["conflicts.tsv"]:check(r["Disposition"]=="OPEN_NO_AUTOMATIC_WINNER","conflict resolved")
 rs=t["ruleset_proposal.tsv"][0];check(rs["Implementation"]=="NONE" and rs["ProductionEligibility"]=="NOT_GRANTED_BY_RESEARCH","implemented")
 return "UNVERIFIED and prerelease boundaries maintained"
def comparison(t):
 rows=t["source_comparison.tsv"];keys=set()
 for r in rows:
  key=tuple(r[k] for k in ["ObjectKind","ObjectID","Field"]);check(key not in keys,("duplicate comparison",key));keys.add(key)
  equal=r["OldValue"]==r["NewValue"] and r["OldValue"]!=""
  try:equal=N(r["OldValue"])==N(r["NewValue"])
  except:pass
  cls="SAME_SOURCE_FIELD" if equal else "NEWLY_OBSERVED_FIELD" if r["OldValue"]=="" else "SOURCE_FIELD_CHANGED"
  check(cls==r["Comparison"],(key,"classification"))
  check(r["PatchAttribution"]=="NOT_PROVEN_AS_GAME_CHANGE",key)
 changes=t["patch_changelist.tsv"];by={tuple(r[k] for k in ["ObjectKind","ObjectID","Field"]):r for r in changes}
 different=[r for r in rows if r["Comparison"]!="SAME_SOURCE_FIELD"]
 for r in different:
  k=tuple(r[x] for x in ["ObjectKind","ObjectID","Field"]);c=by[k]
  check(all(c[x]==r[x] for x in ["OldValue","NewValue","SourceID"]) and c["ChangeClass"]==r["Comparison"] and c["PlayerFieldToCheck"],k)
 off=[r for r in changes if r["PatchAttribution"]=="OFFICIAL_1_5"]
 check(len(off)==3 and len(changes)==len(different)+3,"official/source change accounting")
 check(all(r["AutomaticWinner"]=="NONE" for r in changes),"auto winner")
 return dict(ComparedFields=len(rows),SourceDifferences=len(different),OfficialBehaviorChanges=len(off),Changes=len(changes))
def counterchecks(t):
 c=next(r for r in t["characters.tsv"] if r["CharacterID"]=="ELYMS")
 v=next(r for r in t["character_components.tsv"] if r["CharacterID"]=="ELYMS" and r["Level"]=="80")
 for r in t["character_counterchecks.tsv"]:
  if r["Field"] in ["HP","ATK","DEF"]:check(N(r["Value"])==N(c["Master"+r["Field"]])+N(v[r["Field"]]),"Elyms source basis")
  check(r["AscensionStage"]=="","assumed six stars")
 return 5
def effects(t):
 rs=t["ark_effect_context.tsv"]
 for r in rs:
  if r["Field"] in ["TEAM_DEF_IGNORE","WEARER_EXTRA_DEF_IGNORE"]:
   check(r["Trigger"]=="ULTIMATE_THEN_FOLLOW_UP_HITS" and r["FollowUpHitsRequired"]=="3" and r["DurationSeconds"]=="20","echo trigger")
  if r["Field"]=="FIELD_SUMMON_DMG_PER_STACK":check(r["MaxStacks"]=="10" and r["Trigger"]=="WEARER_CHAOS_DAMAGE" and r["DurationSeconds"]=="20","dotted trigger")
  check(r["PanelEffect"]=="UNVERIFIED","panel assumed")
 return len(rs)
run("01_INPUT_HASHES",inputs)
run("02_BASELINE_MEMBER_HASHES",baseline)
run("03_PLAIN_TSV",lambda:len(T))
run("04_PROVENANCE",lambda:provenance(T))
run("05_QQ_MASTER",lambda:master(T))
run("06_QQ_COMPONENTS",lambda:components(T))
run("07_OLD_NEW_COMPONENTS",old_components)
run("08_EQUIPMENT_SOURCE_TABLES",lambda:equipment(T))
run("09_MIXING_NUMERICAL_EVIDENCE",lambda:mixing(T))
run("10_GUIDE_TARGET_SOURCE",lambda:target(T))
run("11_GUIDE_ARC_SOURCE",lambda:arc_ranking(T))
run("12_RELEASE_BOUNDARIES",lambda:release(T))
run("13_FIELD_CHANGE_ACCOUNTING",lambda:comparison(T))
run("14_ELYMS_BASIS",lambda:counterchecks(T))
run("15_EFFECT_CONTEXT",lambda:effects(T))
def counts():
 counts=json.loads((D/"DATA_COUNTS.json").read_text())
 check(counts=={n:len(v) for n,v in T.items()},"DATA_COUNTS")
 return counts
run("16_COUNTS",counts)
def ark_points():
 rows=T["ark_level_observations.tsv"]
 expected={(r["Level"],r["ATK"],r["SecondaryValue"]) for r in E["IcyVeinsEchoLevelColumn"]}
 actual={(r["SourceLevelColumn"],r["BaseATK"],r["SecondaryValue"]) for r in rows}
 check(actual==expected and len(rows)==7,"ark endpoint source")
 check(all(r["AscensionStage"]=="" and r["UseAsFullCurve"]=="FALSE" and r["DataStatus"]=="BASIS_UNVERIFIED" for r in rows),"ark curve guessed")
 return len(rows)
run("17_ARK_POINTS_NOT_CURVE",ark_points)

# Targeted wrong-data probes: validator must detect changed values, contexts and invented eligibility.
mutations=[]
def mutate(id,fn,n,pred,change):
 x=copy.deepcopy(T);r=next(v for v in x[n] if pred(v));change(r)
 try:fn(x);mutations.append(dict(MutationID=id,Result="MISSED"))
 except AssertionError as e:mutations.append(dict(MutationID=id,Result="REJECTED",Reason=str(e)[:220]))
mutate("M01_COMPONENT_PLUS_ONE",components,"character_components.tsv",lambda r:True,lambda r:r.update(ATK=str(N(r["ATK"])+1)))
mutate("M02_WRONG_MODULE_RARITY",equipment,"modules.tsv",lambda r:True,lambda r:r.update(Rarity="B"))
mutate("M03_GUIDE_TEAM_GUESSED",target,"guide_targets.tsv",lambda r:True,lambda r:r.update(TeamSolo="SOLO"))
mutate("M04_CONFLICT_WINNER",release,"conflicts.tsv",lambda r:True,lambda r:r.update(Disposition="RESOLVED"))
mutate("M05_EXE_RELEASED",release,"characters.tsv",lambda r:r["CharacterID"]=="EXE",lambda r:r.update(DataStatus="RELEASED"))
mutate("M06_INVENTED_ARK_LEVEL",release,"arks.tsv",lambda r:True,lambda r:r.update(Level="80"))
mutate("M07_FALSE_PATCH_CHANGE",comparison,"source_comparison.tsv",lambda r:True,lambda r:r.update(PatchAttribution="OFFICIAL_1_5"))
mutate("M08_WRONG_MIXING_VALUE",mixing,"ark_mixing.tsv",lambda r:True,lambda r:r.update(Value="999"))
mutate("M09_COMPUTED_QUOTIENT",arc_ranking,"guide_arc_rankings.tsv",lambda r:True,lambda r:r.update(ComputedPerformanceQuotient="1"))
ok=all(r["Result"]=="PASS" for r in results) and all(r["Result"]=="REJECTED" for r in mutations)
out=dict(ValidatorRevision=2,ValidationUTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),Dataset=str(D.relative_to(ROOT)),Result="PASS" if ok else "FAIL",Checks=results,Mutations=mutations,Scope="Daten-/Quellenprüfungen; keine Produkt-Prüfkette oder Spielgegenprobe. Kein unabhängiges Review.",InputFileHashes={p.name:sha(p.read_bytes()) for p in sorted(D.iterdir()) if p.is_file()})
with report.open("x",encoding="utf8",newline="\n") as f:f.write(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
print(json.dumps(dict(Result=out["Result"],Checks=results,Mutations=mutations),ensure_ascii=False,indent=2))
sys.exit(0 if ok else 1)
