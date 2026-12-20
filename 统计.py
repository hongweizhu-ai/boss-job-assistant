"""按运行和关键词重算增量，不累计同词重搜。"""
import json
from pathlib import Path

groups={}
for line in Path(__file__).with_name('批次.jsonl').read_text(encoding='utf8').splitlines():
    event=json.loads(line)
    groups.setdefault((event['run'],event['关键词']),[]).append(event)
latest={}
for (run,q),events in groups.items():
    seen=set()
    first=set()
    for e in events:
        if '批' not in e:
            if '停止' in e: print(run,q,e['停止'])
            continue
        batch=set(e['链接'])
        if not seen: first=batch
        print(run,q,'批',e['批'],'页码',e.get('页码','-'),'新增',len(batch-seen),'累计',len(seen|batch),e['停止'])
        seen.update(batch)
    if seen:
        latest[q]=(first,seen-first)
        crossed=[n for n in (16,31,46) if len(first)<n<=len(seen)]
        print('首批已有',len(first),'本次翻页跨过',crossed,'首批后新增',len(seen-first))
all_first=set()
extra=set()
for q,(first,more) in latest.items():
    print(q,'最新有效首批较前词新增',len(first-all_first))
    all_first.update(first)
    extra.update(more)
print('各词最新有效首批合并',len(all_first),'首批以外的翻页净增',len(extra-all_first))
