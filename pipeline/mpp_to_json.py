import sys, json, mpxj, jpype
jpype.startJVM()
from org.mpxj.reader import UniversalProjectReader
p = UniversalProjectReader().read(sys.argv[1])
def s(x): return None if x is None else str(x)
out={'status_date': s(p.getProjectProperties().getStatusDate()), 'tasks':[]}
for t in p.getTasks():
    if t.getName() is None: continue
    par=t.getParentTask()
    out['tasks'].append(dict(uid=int(t.getUniqueID()), id=int(t.getID()), wbs=s(t.getWBS()), name=s(t.getName()).strip(),
        parent=int(par.getUniqueID()) if par else None, level=int(t.getOutlineLevel()) if t.getOutlineLevel() else 0,
        summary=bool(t.getSummary()), start=s(t.getStart()), finish=s(t.getFinish()),
        pct=float(t.getPercentageComplete().doubleValue()) if t.getPercentageComplete() else 0.0,
        astart=s(t.getActualStart()), afinish=s(t.getActualFinish()),
        bstart=s(t.getBaselineStart()), bfinish=s(t.getBaselineFinish()), resp=s(t.getText(3))))
json.dump(out, open(sys.argv[2],'w'), ensure_ascii=False)
print(out['status_date'], len(out['tasks']))
