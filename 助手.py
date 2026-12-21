"""从本目录或任意目录运行 python3 助手.py --help。"""
import argparse
import csv
import json
import os
import re
import subprocess
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

BASE = Path(os.environ['BOSS_DIR']) if 'js' in globals() else Path(__file__).resolve().parent
DB = BASE / '职位库.json'
DEFAULT = ['模型评测','多模态评测','具身评测','Agent评测','AI产品']

def key(c,j):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', c+'|'+j)).casefold()

def rows(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.reader(f))[1:]

def classify(title, jd=''):
    t = re.sub(r'\s+', '', title).lower()
    jd = unicodedata.normalize('NFKC', jd)
    if re.search('兼职|多劳多得|28届及以后|心理学评测', t):
        return '排除','非目标条件'
    if re.search('算法|训练框架|模型训推|模型预训练|多模态rl研究', t) and not re.search('产品|运营|数据采集',t):
        return '排除','算法或训练研发岗'
    if re.search('具身|机器人|机械臂|vla|遥操作',t+jd.lower()):
        if re.search('采集|数据|评测|测评|评估|质检|质量|遥操作',t+jd):
            return '专项复核','具身：SO-101 + L515 同步采集、异常检测与质检；VLA 模型评测经验未证实'
        return '复核','02 具身硬件：核对真机职责'
    if re.search('研发|开发|工程师|engineer|研究员|技术研究|研究实习',t) and '产品' not in t:
        return '复核','核对是否以算法研发为主'
    if re.search(r'优先\s*(?:20)?2[89]\s*届|2[89]\s*届优先',jd):
        return '复核','JD 偏好 28/29 届；核对 27 届资格、实际工作地'
    if '美学相关专业' in jd:
        return '复核','偏视觉设计支持'
    if re.search('解决方案|solution',t) and re.search('ai|大模型|智能体|agent|llm|多模态|人工智能',t):
        return '优先','06 AI解决方案：需求拆解、方案设计与效果验证'
    if re.search('医疗|音乐|金融|医学|法律',t):
        return '复核','核对领域门槛'
    if re.search('评测|测评|评估|数据策略|数据产品|数据运营|benchmark|数据质检|多模态.*数据',t):
        return '优先','03 数据评测：样本筛选、验收与错例分析'
    if '产品' in t:
        if re.search('影石|大疆|相机|影像',t): return '优先','04 影像产品'
        if '硬件' in t: return '复核','02 硬件产品'
        if re.search('多模态|大模型|世界模型|ai助手|aigc',t): return '优先','05 大模型与多模态产品'
        if re.search('ai|agent|智能',t): return '优先','01 AI 软件与 Agent 产品'
    return '复核','需阅读 JD 确认职责'

def template_for(title,level,reason,templates):
    if level=='排除' or '疑似已联系' in reason: return ''
    if level=='专项复核': return '具身专项，需单独撰写'
    t=key('',title)[1:]
    matches=[]
    fallback=''
    for p in templates:
        prefix,sep,label=p.stem.partition('-')
        if sep and prefix in ('01','02','03','04','05','06'):
            if reason.startswith(prefix+' '): fallback=p.name
        else:
            keyword=key('',label if sep and prefix.isdigit() else p.stem)[1:]
            if keyword and keyword in t: matches.append(p.name)
    return ' / '.join(matches) or fallback

def save(db, sent):
    templates=sorted(p for p in (BASE/'打招呼语').glob('*.txt') if p.is_file() and p.stat().st_size)
    tmp = DB.with_suffix('.tmp')
    tmp.write_text(json.dumps(db,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(DB)
    result=[]
    for uid,r in db.items():
        c,j,city = r['card'][:3]
        if key(c,j) in sent: continue
        jd=r.get('jd','')
        level,reason=classify(j,jd)
        for old in sent:
            company,_,job=old.partition('|')
            if company==key(c,'')[:-1] and SequenceMatcher(None,job,key('',j)[1:]).ratio()>=0.77:
                if level=='优先': level='复核'
                reason='疑似已联系：'+job+'；'+reason
                break
        if not r['card'][3]:
            if level=='优先': level='复核'
            reason='旧记录，未重现；'+reason
        url='https://www.zhipin.com'+r['card'][3] if r['card'][3] else ''
        result.append([level,c,j,city,reason,' / '.join(r['terms']),url,'有正文' if jd else '仅标题',jd,
                       template_for(j,level,reason,templates)])
    result.sort(key=lambda r:['优先','专项复核','复核','排除'].index(r[0]))
    for name,items in [('候选', [r for r in result if r[0]!='排除']),('排除',[r for r in result if r[0]=='排除'])]:
        p=BASE/(name+'.csv')
        with tmp.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow(['初筛','公司','岗位','地点','匹配依据或待核项','关键词','职位链接','证据','职位描述','本地话术模板'])
            for row in items:
                w.writerow(["'"+v if v.lstrip().startswith(('=','+','-','@')) else v for v in row])
        tmp.replace(p)

def ingest(db,batch,q):
    added=0
    for card in batch:
        c,j,city,path=card
        if not c or not j: continue
        weak='旧:'+key(c,j)+'|'+city
        uid='boss::'+path.split('/')[-1][:-5] if path else weak
        if path and weak in db and uid not in db:
            db[uid]=db.pop(weak)
        if uid not in db:
            db[uid]={'terms':[]}
            added+=1
        row=db[uid]
        if row.get('card')!=card: row.pop('jd',None)
        row['card']=card
        if q not in row['terms']: row['terms'].append(q)
    return added

GUARD="""location.origin==='https://www.zhipin.com' && location.pathname==='/web/geek/jobs'
 && document.querySelector('.city-label')?.innerText==='全国'
 && !!document.querySelector('[ka=sel-job-rec-jobType-1902].active')
 && !/安全验证|请完成验证|访问过于频繁|登录后查看职位/.test(document.body.innerText)"""
CARDS="""Array.from(document.querySelectorAll('.rec-job-list .job-card-box'),e=>[...['.boss-name','.job-name','.company-location'].map(s=>e.querySelector(s)?.innerText.trim()||''),e.querySelector('a.job-name')?.pathname])"""
QUERY="""new URLSearchParams(location.search).get('query')"""
PAGE="""document.querySelector('.page-jobs-main')?.__vue__?.pageVo?.page"""
def read_page():
    state=js("("+GUARD+") && ["+QUERY+",document.querySelector('input.input')?.value,"+CARDS+",scrollY,document.visibilityState,"+PAGE+"]")
    if not state: raise RuntimeError('请检查职位页、全国、实习、登录或验证提示')
    return state

def search(q):
    old,field,before,*_=read_page()
    if old==field==q and before: return
    if not js("""(()=>{if(!("""+GUARD+"""))return false;
      const i=document.querySelector('input.input'),btn=document.querySelector('a.search-btn');
      i.value="""+json.dumps(q)+""";i.dispatchEvent(new Event('input',{bubbles:true}));
      btn.click();return true})()"""): raise RuntimeError('搜索页变化')
    for _ in range(10):
        time.sleep(1)
        name,field,batch,*_=read_page()
        if name==field==q and batch and batch!=before: return
    raise RuntimeError('未确认新搜索结果，停止')

def next_batch(q,target,page,seen,scroll):
    if current_tab()['targetId']!=target: raise RuntimeError('标签已变')
    if scroll:
        root=cdp('DOM.getDocument',depth=0)['root']['nodeId']
        nodes=cdp('DOM.querySelectorAll',nodeId=root,selector='.rec-job-list .job-card-box')['nodeIds']
        cdp('DOM.scrollIntoViewIfNeeded',nodeId=nodes[-1])
    else:
        # Boss Helper: /web/geek/jobs 使用 searchJobAction 或 onSearch。
        status=js("""(()=>{
          const [q,page]="""+json.dumps([q,page])+""";
          if (!("""+GUARD+""") || new URLSearchParams(location.search).get('query')!==q ||
              document.querySelector('input.input')?.value!==q) return '筛选条件变化';
          const vm=document.querySelector('.page-jobs-main')?.__vue__;
          if (!Number.isSafeInteger(page) || page<1 || vm?.pageVo?.page!==page)
            return '页码不可用或已变化';
          if (vm.hasMore===false) return '到底';
          const fn=[vm.searchJobAction,vm.onSearch].find(f=>typeof f==='function');
          if (!fn) return '当前页面不支持主动翻页';
          fn.call(vm,page+1);
          return '已触发';
        })()""")
        if status=='到底': return None
        if status!='已触发': raise RuntimeError(status)
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        time.sleep(1)
        if current_tab()['targetId']!=target: raise RuntimeError('标签已变')
        state=read_page()
        name,field,batch,_,_,now=state
        if name!=q or field!=q: raise RuntimeError('关键词变化')
        if not scroll and now not in (page,page+1): raise RuntimeError('页码异常变化')
        if (scroll or now==page+1) and all(all(r[:2]) for r in batch) and any(r[3] and r[3] not in seen for r in batch):
            return state
    if scroll: return state
    raise RuntimeError(f'等待 10 秒未确认翻页新增，页码 {page} → {now}，未确认到底')

def get_jd(path,title):
    clicked=js("""(()=>{if(!("""+GUARD+"""))return false;
      const a=[...document.querySelectorAll('.rec-job-list a.job-name')].find(e=>e.pathname==="""+json.dumps(path)+""");
      if(!a)return false;
      if(!a.closest('.job-card-wrap.active'))a.closest('.job-card-box').click();
      return true})()""")
    if not clicked: return ''
    time.sleep(2)
    data=js("("+GUARD+""") && [document.querySelector('.job-card-wrap.active a.job-name')?.pathname,
      document.querySelector('.job-detail-container .job-name')?.innerText.trim(),
      document.querySelector('.job-detail-body .desc')?.innerText.trim()]""")
    if data and data[:2]==[path,title]: return data[2] or ''
    return ''

def online(db,sent,opt):
    from urllib.parse import urlsplit
    tabs=[t for t in list_tabs() if urlsplit(t['url']).hostname=='www.zhipin.com' and urlsplit(t['url']).path=='/web/geek/jobs']
    if len(tabs)!=1: raise RuntimeError('需要唯一一个已打开的 BOSS 职位搜索页')
    target=tabs[0]['targetId']
    if current_tab()['targetId']!=target: switch_tab(tabs[0])
    run=time.strftime('%Y%m%d-%H%M%S')+f'-{time.time_ns()%1000000000:09d}'
    def log(**info):
        event=dict(run=run,关键词=q,方式='滚动' if opt['scroll'] else '主动翻页',**info)
        print(event,flush=True)
        with (BASE/'批次.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps(dict(event,链接=paths),ensure_ascii=False),file=f)
    for q in dict.fromkeys(opt['terms']):
        seen=set()
        paths=[]
        try:
            search(q)
            state=read_page()
            for step in range(opt['limit']):
                name,field,batch,y,vis,page=state
                if name!=q or field!=q or not batch: raise RuntimeError('页面已变或空列表')
                paths=[r[3] for r in batch]
                if not all(c and j and re.fullmatch(r'/job_detail/[\w-]+\.html',p or '') for c,j,_,p in batch):
                    raise RuntimeError('卡片公司、职位或链接不完整')
                # Boss Helper executeAll: seenJobs / hasNewJobs，首个无新增批即停
                new=[p for p in dict.fromkeys(paths) if p not in seen]
                seen.update(paths)
                added=ingest(db,batch,q)
                save(db,sent)
                stop='无新增，未确认到底' if not new else ('批次上限，未确认到底' if step+1==opt['limit'] else '')
                log(批=step+1,卡片=len(batch),词内新增=len(new),词内累计=len(seen),库新增=added,
                    翻页跨过=[n for n in (16,31,46) if step and len(seen)-len(new)<n<=len(seen)],
                    位置=y,可见性=vis,页码=page,停止=stop)
                if stop: break
                state=next_batch(q,target,page,seen,opt['scroll'])
                if state is None:
                    log(停止='页面报告无更多结果',页码=page,词内新增=0)
                    break
            count=0
            for c,j,city,path in batch:
                if count>=opt['jd']: break
                row=db['boss::'+path.split('/')[-1][:-5]]
                if row.get('jd') or key(c,j) in sent or classify(j)[0] not in ('优先','专项复核'): continue
                if read_page()[:2]!=[q,q]: raise RuntimeError('关键词变化')
                count+=1
                jd=get_jd(path,j)
                if jd:
                    row['jd']=jd
                    save(db,sent)
                log(详情=j,正文长度=len(jd))
        except Exception as exc:
            log(停止='未完成：'+str(exc)[:150])
            raise

def main(opt):
    sent=sorted({key(c,j) for d,c,j in rows(BASE.parent/'BOSS直聘-投递记录.csv')})
    db=json.loads(DB.read_text(encoding='utf8')) if DB.exists() else {}
    if not DB.exists():
        for c,j,city,_,q in rows(BASE/'待核对.csv'):
            ingest(db,[[c,j,city,'']],q)
    save(db,sent)
    if opt['terms']: online(db,sent,opt)
    print('库内',len(db),'已联系键',len(sent),'输出',BASE)

if 'js' in globals():
    main(json.loads(os.environ['BOSS_OPTS']))
else:
    parser=argparse.ArgumentParser(description='默认离线重筛；指定关键词时用后台 Chrome 读取全国实习')
    parser.add_argument('terms',nargs='*',help='关键词，空格分隔')
    parser.add_argument('--all',action='store_true',help='运行五个默认词')
    parser.add_argument('--scroll',action='store_true',help='仅滚动页面，不调用页面组件翻页方法')
    parser.add_argument('--limit',type=int,choices=range(1,11),default=2,help='每词批数上限')
    parser.add_argument('--jd',type=int,choices=range(0,6),default=0,help='每词最多核对几条优先/专项正文')
    opts=vars(parser.parse_args())
    if opts['all']: opts['terms']=DEFAULT
    if not opts['terms']: main(opts)
    else:
        env=dict(os.environ,BH_TAB_MARKER='0',BOSS_DIR=str(BASE),BOSS_OPTS=json.dumps(opts))
        raise SystemExit(subprocess.run(['browser-use'],input=Path(__file__).read_bytes(),env=env).returncode)
