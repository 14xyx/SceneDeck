"""SceneDeck regression tests using synthetic local documents only."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches
import deck
import review
import story
import plan
from acceptance import assess, fresh
from intent import mode_for, start

HERE=Path(__file__).resolve().parent
CLAIM='Reference 42%'
CAPS=dict(routes=['keep','native','morph','blender','links'], delivery='pptx')

def save(path, data):
    path.write_text(json.dumps(data),encoding='utf8')

def fixture(path, lines, table=False):
    p=Presentation()
    for i,line in enumerate(lines):
        slide=p.slides.add_slide(p.slide_layouts[6])
        obj=slide.shapes.add_textbox(Inches(1+i), Inches(1), Inches(6), Inches(1))
        obj.name='!!Marker'
        obj.text=line
        if table:slide.shapes.add_table(2,2,0,0,10000,10000)
    p.save(path)

def idea(name,effect,**kwargs):
    return dict(concept=name,treatment=name,effect=effect,start='A',action=name+' shift',end='B',
                gain='compare positions',risk='check scale',ratings=[4]*6,accuracy=5,feasibility=4,**kwargs)

def sample():
    p=plan.outline([dict(slide=1,subjects=['object'],risks=['quantitative'])])
    p['focus']=[1]
    p['pages'][0]['risk_review']='Keep claim on screen'
    p.update(audience='demo',purpose='inspect',takeaway='parts',arc='open')
    p['sections'][0].update(question='where',answer='left',anchor='marker',handoff='finish',
        ideas=[idea('base','still'),idea('graphic','time',routes=['morph'],extra_pages=1),
               idea('spatial','explode',routes=['blender']),idea('original','type',routes=['native'])])
    return p

def result(p,caps=CAPS):
    return plan.decide(p,caps)['sections'][0]

class Director(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/'input.pptx'

    def test_request(self):
        for request,mode in [('用这个skill优化原来的ppt','reimagine'),('只修错字','repair'),
                              ('轻度美化','enhance'),('电影级效果','cinematic'),('no redesign','enhance')]:
            self.assertEqual(mode_for(request),mode)
        self.assertEqual(mode_for('电影级','repair'),'repair')

    def test_inventory(self):
        fixture(self.source,[CLAIM,'1890 1950 2000','Some text'])
        old=self.source.read_bytes()
        folder=self.root/'job'
        info=start(self.source,folder)
        self.assertEqual(info['focus'],[])
        row=json.loads((folder/'mapping.json').read_text(encoding='utf8'))[0]
        self.assertEqual(row['subjects'],[])
        self.assertEqual((row['suggestion'],row['style']),('',''))
        self.assertEqual(row['protected_claims'],[CLAIM])
        self.assertFalse(row['protect'])
        self.assertEqual(old,self.source.read_bytes())
        with self.assertRaises(FileExistsError):start(self.source,folder)

    def test_table_stays_locked(self):
        fixture(self.source,[CLAIM],True)
        rows=story.propose(self.source)
        self.assertTrue(rows[0]['protect'])
        self.assertFalse(plan.outline(rows)['focus'])
        rows[0].update(protect=False,preserve='mapped')
        d=deck.read(self.source)
        self.assertTrue(review.source_check(d,d,rows)[0])

    def test_metric_cannot_be_waived(self):
        fixture(self.source,[CLAIM])
        rows=story.propose(self.source)
        rows[0].update(preserve='mapped',approved_edits=[CLAIM])
        src=deck.read(self.source)
        for change in ['Reference 43%','Reference 42 mm','Forecast 42%']:
            fixture(self.source,[change])
            self.assertTrue(review.source_check(src,deck.read(self.source),rows)[0])

    def test_three_different_actions(self):
        p=sample()
        p['sections'][0]['ideas'][2]['action']='graphic shift'
        with self.assertRaisesRegex(ValueError,'distinct'):plan.validate(p)

    def test_no_focus_needs_one_explanation(self):
        p=sample()
        p.update(focus=[])
        with self.assertRaisesRegex(ValueError,'no_focus_reason'):plan.validate(p)
        p['no_focus_reason']='Direct comparison'
        plan.validate(p)

    def test_metadata_does_not_choose_or_group_pages(self):
        for tag in ['object','time','route','process','environment','math','other']:
            p=plan.outline([dict(slide=i,subjects=[tag],potential='high') for i in (1,2)])
            self.assertEqual(p['focus'],[])
            self.assertEqual([g['pages'] for g in p['sections']],[[1],[2]])
            self.assertEqual([r['potential'] for r in p['pages']],['consider']*2)

    def test_motion_alone_cannot_win_an_ordinary_page(self):
        p=sample()
        p.update(focus=[],no_focus_reason='Compare simultaneously')
        ideas=p['sections'][0]['ideas']
        ideas[0]['ratings'][2]=0
        ideas[1]['ratings'][2]=5
        p['sections'][0]['ideas']=[ideas[1],ideas[0]]
        self.assertEqual(result(p)['selected']['route'],'keep')
        p['sections'][0]['motion_required']=True
        self.assertEqual(result(p)['selected']['route'],'morph')

    def test_require_risk_review(self):
        p=sample()
        del p['pages'][0]['risk_review']
        with self.assertRaisesRegex(ValueError,'risk_review'):plan.validate(p)

    def test_fixed_count(self):
        p=sample()
        p['constraints']['fixed_count']=True
        self.assertEqual(result(p)['selected']['route'],'blender')

    def test_no_static_bonus(self):
        p=sample()
        p['sections'][0]['ideas'][1]['ratings'][3]=5
        self.assertEqual(result(p)['selected']['score'],83)
        self.assertEqual(result(p)['selected']['route'],'morph')

    def test_accuracy_gate(self):
        p=sample()
        p['sections'][0]['ideas'][1].update(accuracy=2,ratings=[5]*6)
        self.assertEqual(result(p)['selected']['route'],'blender')

    def test_native_cannot_win_focus(self):
        p=sample()
        p['sections'][0]['ideas'][3].update(ratings=[5]*6)
        self.assertEqual(result(p)['selected']['route'],'morph')

    def test_explicit_fallback(self):
        p=sample()
        caps={'routes':['keep','native'],'delivery':'pptx'}
        with self.assertRaisesRegex(ValueError,'fallback_reason'):result(p,caps)
        p['sections'][0]['fallback_reason']='No media or adjacent states'
        d=plan.decide(p,caps)
        issues,pending=review.creative_check(d,{1:{'targets':[1]}},[],{})
        self.assertFalse(issues)
        self.assertTrue(pending)
        report=dict(package=dict(compared_to_source=True,videos=[],models=[],jumps=[]),repair=[],creative_pending=pending)
        self.assertIn(pending[0],assess(fresh(),report,self.root)['pending'])

    def test_documented_example(self):
        source=(HERE.parent/'references'/'concepts.md').read_text(encoding='utf8')
        p=sample()
        p['sections'][0]['ideas']=json.loads(source.split(chr(96)*3+'json')[1].split(chr(96)*3)[0])
        self.assertEqual(result(p)['selected']['route'],'blender')
        self.assertEqual(result(p,dict(routes=['keep','native','morph'],delivery='pptx'))['selected']['route'],'morph')

    def test_brief_not_verified(self):
        d=plan.decide(sample(),dict(routes=[],delivery='brief'))
        self.assertEqual(d['sections'][0]['selected']['route'],'brief')
        self.assertTrue(review.creative_check(d,{1:{'targets':[1]}},[],{})[0])

    def test_non_focus_close_score(self):
        p=sample()
        p.update(mode='enhance',focus=[])
        p['sections'][0]['ideas'][1]['ratings'][4]=5
        self.assertEqual(result(p)['selected']['route'],'morph')

    def test_wrong_target(self):
        p=sample()
        p['constraints']['fixed_count']=True
        d=plan.decide(p,CAPS)
        jobs=[dict(slide=2,assets=[dict(file='example.mp4')])]
        self.assertTrue(review.creative_check(d,{1:{'targets':[1]}},jobs,{'videos':[2]})[0])
        self.assertEqual(review.creative_check(d,{1:{'targets':[2]}},jobs,{'videos':[2]}),([],[]))

    def run_cli(self,job,base,extra):
        build=self.root/'output.pptx'
        save(self.root/'job.json',job)
        data=deck.read(base)
        import zipfile
        with zipfile.ZipFile(build,'w') as z:
            for k,v in deck.assemble(data.copy(),job,self.root).items():z.writestr(k,v)
        rc=subprocess.run([sys.executable,HERE/'review.py',build,self.root/'job.json','--base',base,*extra],
                          capture_output=True,text=True)
        self.assertIn(rc.returncode,[0,1],rc.stderr)
        self.assertTrue(rc.stdout,rc.stderr)
        return rc.returncode,json.loads(rc.stdout)

    def test_technical_vs_creative(self):
        fixture(self.source,[CLAIM,'Home'])
        job=dict(slides=[dict(slide=1,reveal=[dict(shapes=['!!Marker'],effect='fade')]),
                         dict(slide=2,links=[dict(shape='!!Marker',to=1)])])
        code,report=self.run_cli(job,self.source,[])
        self.assertEqual(code,0)
        self.assertTrue(report['creative_pending'])
        self.assertEqual(self.run_cli(job,self.source,['--mode','reimagine'])[0],1)
        self.assertFalse(self.run_cli(job,self.source,['--mode','repair'])[1]['creative_pending'])

    def test_morph_build_with_original(self):
        fixture(self.source,[CLAIM])
        base=self.root/'base.pptx'
        rows=story.propose(self.source)
        rows[0].update(preserve='mapped',targets=[1,2])
        save(self.root/'map.json',rows)
        save(self.root/'decisions.json',plan.decide(sample(),CAPS))
        flags=['--original',self.source,'--map',self.root/'map.json','--decisions',self.root/'decisions.json']
        fixture(base,[CLAIM,CLAIM])
        job=dict(slides=[dict(slide=2,morph=['!!Marker'])])
        code,report=self.run_cli(job,base,flags)
        self.assertEqual(code,0,report)
        self.assertTrue(report['art_required'])
        self.assertFalse(report['creative_pending'])
        p=Presentation(base)
        p.slides[1].shapes[0].left=Inches(1)
        p.save(base)
        self.assertEqual(self.run_cli(job,base,flags)[0],1)
        fade=dict(slides=[dict(slide=2,reveal=[dict(shapes=['!!Marker'])])])
        self.assertEqual(self.run_cli(fade,base,flags)[0],1)

if __name__=='__main__':unittest.main(verbosity=2)
