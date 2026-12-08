"""python build_menu.py  ->  Interested Clients/index.html (list) and viewer.html (top bar: Home, Previous, Next, List; shows each report in a frame, reports untouched)."""
import json, sqlite3
import paths

D = paths.DATA_DIR / "Interested Clients"
ORDER = "904tree-com-llc c-d-stump-tree-removal united-tree-service-landscaping-llc village-tree-llc 901-tree-king big-woods-tree-care-inc jose-tree-service peach-tree-care the-tree-guys-of-wtx toro-tree-experts arbor-services-of-utah the-tree-feller s-j-tree-care affordable-tree-service apex-arbor-specialists arbor-tech-904 genesis-tree-care jenkins-tree-care wilber-s-tree-service william-davis-tree-service".split()  # add new ones at the END: the call tracker links by position (?i=N)
db = sqlite3.connect(paths.DATA_DIR / "leads.db")
R = []
for s in ORDER:
    row = db.execute("SELECT company, owner, city, state FROM leads WHERE slug=?", (s,)).fetchone()
    R.append({"slug": s, "name": row[0], "sub": " · ".join(x for x in (row[1], f"{row[2]}, {row[3]}" if row[2] else "") if x)})
data = json.dumps(R)
CSS = "body{margin:0;font:16px system-ui,sans-serif;background:#f6f7f5;color:#1d2a22}a{color:inherit;text-decoration:none}"
(D / "index.html").write_text(f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Client reports</title>
<style>{CSS}main{{max-width:760px;margin:0 auto;padding:24px 16px}}h1{{font-size:22px}}
.r{{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#fff;border:1px solid #dde2dc;border-radius:10px;padding:12px 14px;margin:8px 0}}
.r b{{display:block}}.r small{{color:#667}}.b{{border:1px solid #2f6b46;border-radius:8px;padding:6px 10px;font-size:14px;color:#2f6b46;white-space:nowrap}}.b:hover{{background:#2f6b46;color:#fff}}</style>
<main><h1>Client reports ({len(R)})</h1><div id=l></div></main>
<script>const R={data};l.innerHTML=R.map((r,i)=>`<div class=r><div><b>${{i+1}}. ${{r.name}}</b><small>${{r.sub}}</small></div><div><a class=b href="viewer.html?i=${{i}}">Open</a></div></div>`).join("")</script>""", encoding="utf-8")
(D / "viewer.html").write_text(f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Report</title>
<style>{CSS}html,body{{height:100%}}nav{{position:fixed;top:0;left:0;right:0;height:48px;background:#1d2a22;display:flex;align-items:center;gap:8px;padding:0 12px;z-index:9;color:#fff}}
nav a,nav button,nav select{{background:#2f6b46;color:#fff;border:0;border-radius:6px;padding:7px 12px;font:inherit;font-size:14px;cursor:pointer}}nav span{{flex:1;text-align:center;font-size:14px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}}
iframe{{position:fixed;top:48px;left:0;width:100%;height:calc(100% - 48px);border:0;background:#fff}}
#p{{display:none;position:fixed;top:48px;right:0;bottom:0;width:min(360px,100%);overflow:auto;background:#fff;border-left:1px solid #ccc;z-index:8;padding:8px}}#p a{{display:block;padding:9px 10px;border-radius:6px}}#p a:hover,#p a.on{{background:#e6efe9}}</style>
<nav><a href=index.html>Home</a><button id=pv>Previous report</button><span id=t></span><button id=nx>Next report</button><button id=ls>List</button></nav>
<div id=p></div><iframe id=f></iframe>
<script>const R={data},q=new URLSearchParams(location.search);let i=Math.min(Math.max(+q.get("i")||0,0),R.length-1);
function go(n){{i=(n+R.length)%R.length;const r=R[i];f.src=r.slug+"-details-shown.html";t.textContent=(i+1)+" of "+R.length+": "+r.name;history.replaceState(0,"","?i="+i);
p.innerHTML=R.map((x,k)=>`<a href="#" data-k=${{k}} class="${{k==i?"on":""}}">${{k+1}}. ${{x.name}}</a>`).join("");p.style.display="none"}}
pv.onclick=()=>go(i-1);nx.onclick=()=>go(i+1);ls.onclick=()=>p.style.display=p.style.display=="block"?"none":"block";
p.onclick=e=>{{const k=e.target.dataset.k;if(k!=null){{e.preventDefault();go(+k)}}}};go(i)</script>""", encoding="utf-8")
print(len(R), "reports")
