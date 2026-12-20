"""简历目录下执行 BH_TAB_MARKER=0 browser-use < BOSS筛选/筛选.py
先在当前 BOSS 职位页选全国、实习；只读取可见页面内容，不联系招聘者。"""
import csv, json, re, time
from pathlib import Path
out=Path('BOSS筛选/待核对.csv')
terms=['模型评测','多模态评测','具身评测','Agent评测']
def key(c,j):
    return re.sub(r'\s+','','|'.join([c,j])).casefold()
def rows(p):
    with open(p,encoding='utf-8-sig') as f:
        return list(csv.reader(f))[1:]
sent={key(c,j) for d,c,j in rows('BOSS直聘-投递记录.csv')}
pool={key(r[0],r[1]):r for r in rows(out) if key(r[0],r[1]) not in sent} if out.exists() else {}
def route(j):
    if re.search('算法|研发工程师|开发|心理学|兼职|多劳多得',j): return '人工判断'
    if re.search('具身|机器人|机械臂|VLA',j,re.I):
        if '产品' in j: return '02 硬件：核对SO-101经历'
        if re.search('数据|评测|测评|评估',j): return '具身专项：核对SO-101经历'
        return '人工判断'
    if re.search('评测|测评|评估|数据策略|数据产品|数据运营|benchmark',j,re.I): return '03 数据评测'
    if '产品' in j:
        if re.search('影石|大疆|相机',j): return '04 影像'
        if '硬件' in j: return '02 硬件'
        if re.search('多模态|大模型|世界模型|AI助手',j): return '05 多模态'
        return '01 软件'
    return '人工判断'
def cards():
    return js("""Array.from(document.querySelectorAll('.job-card-box'),e=>['.boss-name','.job-name','.company-location'].map(s=>e.querySelector(s)?.innerText.trim()||''))""")
def check():
    if not js("""location.hostname==='www.zhipin.com' && location.pathname==='/web/geek/jobs' && document.querySelector('.city-label')?.innerText==='全国' && !!document.querySelector('[ka=sel-job-rec-jobType-1902].active')"""):
        raise RuntimeError('请核对当前页面及全国、实习筛选')
for item in pool.values():
    item[3]=route(item[1])
for q in terms:
    check()
    before=cards()
    if js("document.querySelector('input.input').value")!=q:
        js("""(()=>{const i=document.querySelector('input.input');i.value="""+json.dumps(q)+""";i.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('a.search-btn').click()})()""")
        time.sleep(3)
        check()
        if not cards() or cards()==before:
            print(q,'结果未变化或为空，停止'); break
    prev=len(pool)
    counts=[]
    for step in range(5):
        check()
        batch=cards()
        counts.append(len(batch))
        for c,j,city in batch:
            k=key(c,j)
            if c and j and k not in sent:
                pool.setdefault(k,[c,j,city,route(j),q])
        if not batch or step==4 or (step and batch==last): break
        last=batch
        root=cdp('DOM.getDocument',depth=0)['root']['nodeId']
        nodes=cdp('DOM.querySelectorAll',nodeId=root,selector='.job-card-box')['nodeIds']
        cdp('DOM.scrollIntoViewIfNeeded',nodeId=nodes[-1])
        time.sleep(3)
    print(q,counts,'新增候选',len(pool)-prev,'未确认到底')
    with out.with_suffix('.tmp').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['公司','岗位','地点','建议方向','首次命中'])
        w.writerows(pool.values())
    out.with_suffix('.tmp').replace(out)
