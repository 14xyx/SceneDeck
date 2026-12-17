"""Propose a source-to-deck map. Original text, notes and evidence are local only."""
import argparse,json,re
from pathlib import Path
from potential import classify, potential, QUANTITY, HARD, evidence
from deck import scan,read,score,pages,xp,xml

# Hints only. A human or the executing model checks meaning before scoring.
GRAMMAR={
 'time':('时间轴|校史|timeline','追踪同一对象或标记穿过关键年份，在变化处停留比较','C'),
 'route':('铁路|列车|交通|旅游|线路|站台|地形|地理|route|railway|station|coast','跟随路线，交代起终点、换乘和高差','C'),
 'process':('工艺|实验|步骤|机制|过程|描绘|装配|如何|process|how to|paint|lacquer','让主体从初态变到终态，分开不可逆步骤','A'),
 'object':('器物|产品|原型|部件|结构|零件|vessel|cup|bowl|product|prototype|device','先看轮廓，再看连接、表面或剖面','A'),
 'math':('函数|曲线|几何|方程|极限|geometry|equation|derivative','保留公式原文，只移动对应图形或剖面','B'),
 'career':('职业|规划|实习|履历|career|internship','沿时间线串联经历，具体成果再进入特写','C'),
 'environment':('场景|文学|意象|建筑|校园|地貌|工坊|landscape|workshop|campus','交代地点与尺度，选一个有证据的环境动作','B'),
 'data':('占比|数据|统计|报表|统计量|样本|budget|statistics|revenue|survey','保留原生数据与坐标，让读者逐步比较','B'),
 'academic':('论文|摘要|论证|结论|参考文献|答辩|abstract|references|bibliography','保留论点与来源，只有具体研究对象进入场景','B')}
def propose(path):
    return from_source(read(path))

def from_source(d):
    inventory=scan(d);out=[]
    for slide,name in zip(inventory['slides'],pages(d)):
        text=slide['text'];root=xml(d[name]);i=slide['slide']
        kinds=classify(text,[key for key,(pattern,_,_) in GRAMMAR.items() if re.search(pattern,text,re.I)])
        risk=[k for k in ('charts','tables','existing_timing','transition') if slide[k]]
        if xp(root,'.//*[local-name()="oMath" or local-name()="oleObj"]'):risk.append('formula_or_object')
        if root.get('show') in ('0','false'):risk.append('hidden')
        if QUANTITY.search(text):risk.append('quantitative')
        if 'academic' in kinds or 'data' in kinds:risk.append('evidence')
        primary=kinds[0] if kinds else 'other'
        _,idea,style=GRAMMAR.get(primary,('','先指出空间或状态变化带来的解释价值','E'))
        out.append(dict(slide=i,title=text.split('\n')[0][:72],subjects=kinds,risks=risk,protect=bool(HARD.intersection(risk)),
                        potential=potential(kinds,risk),protected_claims=evidence(text),
                        ratings=None,reason='',suggestion=idea,style=style,targets=[i],preserve='exact',
                        anchor='',change='',exit='',approved_edits=[]))
    return out

def brief(rows):
    seen=set();result=[]
    for row in rows:
        i=row['slide']
        if i in seen or not row.get('reason','').strip() or row.get('ratings') is None:raise ValueError(f'Review ratings and reason on {i}')
        seen.add(i)
        decision=score([row])[0]
        if decision['mode'] in ('scene','hybrid'):
            for key in ('anchor','change','exit'):
                if not row.get(key,'').strip():raise ValueError('Specify '+key+' for '+str(i))
        result.append({**decision,**{k:row.get(k) for k in ('anchor','change','exit','style','targets')}})
    return result
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('source',type=Path)
    cli.add_argument('--brief',action='store_true')
    args=cli.parse_args()
    print(json.dumps(brief(json.loads(args.source.read_text(encoding='utf-8-sig'))) if args.brief else propose(args.source),ensure_ascii=False,indent=2))
