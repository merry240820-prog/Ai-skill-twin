# content.js(분야별 설명) + items_2027.py(아이템 300개) → ../smart_factory_2027.html (파일 하나, 인터넷 없이 열림)
import json, subprocess, pathlib
from items_2027 import ITEMS, OWNER, COST

here = pathlib.Path(__file__).resolve().parent
cats = json.loads(subprocess.check_output(
    ["node", "-e", "process.stdout.write(JSON.stringify(require('./content.js').categories))"], cwd=here))

items = []
for cat, rows in ITEMS.items():
    no = cat[:2]
    for r in rows:
        name, how, parts, start, months, diff, cost, kpi = r
        quick = diff == "하" and cost == "S" and start in ("Q1", "Q2")   # 엑셀 '바로 시작' 수식과 같은 규칙
        items.append(dict(no=no, cat=cat[3:], name=name, how=how, parts=parts, start=start, months=months,
                          diff=diff, cost=cost, kpi=kpi, owner=OWNER[no], quick=quick))
for i, it in enumerate(items, 1):
    it["id"] = i

data = json.dumps({"cats": cats, "items": items, "cost": COST}, ensure_ascii=False)
html = (here / "html_template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", data)
out = here.parent / "smart_factory_2027.html"
out.write_text(html, encoding="utf-8")
print(out, len(items), "items", sum(i["quick"] for i in items), "quick")
