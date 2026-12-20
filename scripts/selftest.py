"""Synthetic contract checks. No personal content, media render, network or host automation."""
import unittest, copy
from pathlib import Path
from plan import outline, decide, validate
from acceptance import assess, fresh
from visual import evaluate

def idea(name,effect,values):
    return dict(concept=name,effect=effect,ratings=values,gain='compare',risk='inspect',
                start='closed',action='show',end='open')

def sample():
    # Previously saved five-score plans retain the 3.1 behavior.
    p=outline([dict(slide=i,subjects=['other']) for i in (1,2)])
    p['sections']=p['sections'][:1]
    p['sections'][0]['pages']=[1,2]
    for key in ('schema','mode','focus'):del p[key]
    p.update(audience='test',purpose='inspect',takeaway='two states',arc='before to after')
    p['sections'][0].update(question='where',answer='inside',anchor='lid',handoff='finish',
        ideas=[idea('compare','still',[3,5,4,3,5]),idea('explode','explode',[5]*5),idea('show','type',[5,4,4,4,4])])
    return p

def winner(p,*routes,delivery='pptx'):
    return decide(p,dict(routes=['keep',*routes],delivery=delivery))['sections'][0]['selected']['route']

class Decisions(unittest.TestCase):
    def test_available(self):
        self.assertEqual(winner(sample(),'blender','native'),'blender')
    def test_lighter(self):
        self.assertEqual(winner(sample(),'native'),'native')
    def test_no_writer(self):
        self.assertEqual(winner(sample(),delivery='brief'),'brief')
    def test_static(self):
        self.assertEqual(winner(sample()),'keep')
    def test_source_order(self):
        s=sample();s['sections'][0]['pages']=[1,1]
        with self.assertRaises(ValueError):validate(s)
    def test_locked(self):
        s=sample()
        for page in s['pages']:page['policy']='locked'
        with self.assertRaises(ValueError):validate(s)
    def test_real_source(self):
        s=sample();s['sections'][0]['real_world']=True
        with self.assertRaises(ValueError):validate(s)
    def test_near_tie(self):
        s=sample();s['sections'][0]['ideas'][0]['ratings']=[5,5,5,4,5]
        self.assertEqual(winner(s,'blender'),'keep')
    def test_reject_low_fidelity(self):
        s=sample();s['sections'][0]['ideas'][1]['ratings'][1]=1
        self.assertEqual(winner(s,'blender'),'keep')
    def test_fixed(self):
        s=sample();s['constraints']['fixed_count']=True
        s['sections'][0]['ideas'][1]['extra_pages']=1
        self.assertEqual(winner(s,'blender'),'keep')
    def test_offline(self):
        s=sample();s['sections'][0]['ideas'][1]['external_dependency']=True
        self.assertEqual(winner(s,'blender'),'keep')
    def test_user_requires_motion(self):
        s=sample();s['sections'][0]['motion_required']=True
        with self.assertRaises(ValueError):winner(s)

class Quality(unittest.TestCase):
    def test_visibility(self):
        r=dict(color='#FFFFFF',xywh=[0,0,1,1])
        self.assertAlmostEqual(evaluate(bytes(12),2,2,r),21)
        self.assertAlmostEqual(evaluate(bytes([255]*12),2,2,r),1)
    def test_missing_record(self):
        r={'repair':[],'package':dict(compared_to_source=True,videos=[],models=[],jumps=[])}
        f=fresh()
        self.assertEqual(assess(f,r,Path.cwd())['status'],'partial')
        self.assertIsNone(assess(f,r,Path.cwd())['editorial_score'])
        f['critical']['dead_end']='fail'
        self.assertEqual(assess(f,r,Path.cwd())['status'],'repair')
    def test_wrong_media(self):
        r={'repair':[],'package':dict(compared_to_source=True,videos=[1],models=[],jumps=[]),'video_sha256':['a']}
        out=assess(fresh(),r,Path.cwd(),dict(clips=[dict(sha256='b',frames=2)]))
        self.assertIn('verify exact movies',out['pending'])

try:
    import native
    from lxml import etree as E
except ImportError:native=None

@unittest.skipUnless(native,'requires lxml')
class Native(unittest.TestCase):
    def setUp(self):
        sl=E.Element('{'+native.P+'}sld')
        tree=native.el(native.el(sl,'cSld'),'spTree')
        for i,name in enumerate(['!!Key','Piece','Note'],2):
            native.el(native.el(native.el(tree,'sp'),'nvSpPr'),'cNvPr',id=i,name=name)
        self.sl=sl
        self.job={'reveal':[dict(shapes=['Piece','Note'],effect='fade',ms=300)]}
    def test_group(self):
        native.reveal(self.sl,self.job['reveal']);native.verify(self.sl,self.job)
        self.job['reveal'][0]['ms']=200
        with self.assertRaises(ValueError):native.verify(self.sl,self.job)
    def test_duplicate(self):
        with self.assertRaises(ValueError):native.reveal(self.sl,self.job['reveal']*2)
    def test_old_timing(self):
        native.el(self.sl,'timing')
        with self.assertRaises(ValueError):native.reveal(self.sl,self.job['reveal'])
    def test_transition(self):
        prev=copy.deepcopy(self.sl)
        native.morph(self.sl,prev,['!!Key']);native.verify(self.sl,{'morph':['!!Key']},prev)
    def test_missing_pair(self):
        with self.assertRaises(ValueError):native.morph(self.sl,copy.deepcopy(self.sl),['!!Missing'])

def load_tests(loader, tests, pattern):
    # Include file-based Director checks in a full installation and in CI.
    import importlib.util
    if native is not None and importlib.util.find_spec('pptx') is not None:
        import directortest
        tests.addTests(loader.loadTestsFromModule(directortest))
        import rebuildtest
        tests.addTests(loader.loadTestsFromModule(rebuildtest))
        import qualitytest
        tests.addTests(loader.loadTestsFromModule(qualitytest))
    return tests

if __name__=='__main__':unittest.main(verbosity=2)
