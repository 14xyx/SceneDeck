"""Synthetic contracts for visual direction. No user files, model calls or presentation renderer."""
import unittest,tempfile,copy
from pathlib import Path
import artboard,cinema,critique,refine,timeline

def sample():
    return dict(sections=[dict(section=1,selected={'route':'blender','idea':{'effect':'process'}})])
def setup_board():
    d=sample()
    b=artboard.template(d)
    b.update(brief='test',mode='concept',limitation='no frame',references=[dict(id='x',kind='principle',basis='test',observation='line',transfer='angle',avoid='letters')])
    for i,v in enumerate(b['options']):
        v.update(refs=['x'],composition='view'+str(i),light='light'+str(i),typography='caption',
                 movement='slow',palette=dict(paper='#111111',ink='#FFFFFF',accent='#EE9900'),
                 observation='unit test',ratings={key:5-i for key in v['ratings']})
    return b
def compare(b):
    return artboard.compare(b,sample(),Path.cwd())
def take():
    return dict(fps=12,stops=[dict(id='one',target=[0,0,0],yaw=0,pitch=15,distance=6),
                              dict(id='two',target=[0,0,0],yaw=35,pitch=18,distance=5,subject='process')])
class Compare(unittest.TestCase):
    def test_no_proof(self):
        self.assertEqual(compare(setup_board())['status'],'provisional')
    def test_tie(self):
        b=setup_board();a,c,_=b['options'];c['ratings']=a['ratings']
        self.assertEqual(compare(b)['status'],'compare_again')
        b.update(prefer='B',tradeoff='better alignment');self.assertEqual(compare(b)['chosen']['id'],'B')
    def test_no_colour_only_variation(self):
        b=setup_board();a,c,_=b['options'];c['light']=a['light']
        with self.assertRaises(ValueError):compare(b)
    def test_off_brief(self):
        b=setup_board();b['based_on']='wrong'
        with self.assertRaises(ValueError):compare(b)
    def test_low_contrast(self):
        b=setup_board();b['options'][0]['palette']['ink']='#121212'
        self.assertEqual(compare(b)['chosen']['id'],'B')
    def test_preferences(self):
        with self.assertRaises(ValueError):artboard.preferences(dict(like=['spin'],avoid=['Spin']))
        b=setup_board();b['preferences']['avoid']=['spin']
        self.assertEqual(compare(b)['status'],'redesign')
    def test_source(self):
        b=setup_board();b['options'][1]['refs']=['missing']
        with self.assertRaises(ValueError):compare(b)
    def test_locks(self):
        b=setup_board();b['scope']=[6]
        with self.assertRaises(ValueError):compare(b)
class Motion(unittest.TestCase):
    def test_pace(self):
        self.assertLess(cinema.duration('travel','brisk'),cinema.duration('travel','slow'))
        self.assertLess(cinema.fov(85),cinema.fov(20))
    def test_endpoint(self):
        b=setup_board();b['preferences']['motion']='reduced';s=take()
        s['stops'][1]['move']=3.75
        styled=cinema.apply(s,compare(b))
        self.assertNotIn('intensity',s);self.assertLessEqual(styled['intensity'],.2)
        t,_=timeline.compile_take(styled)
        self.assertEqual(len(t[1]['frames']),45)
        for i in [0,1]:
            for prop in ['eye','focus','exposure','ambient_motion']:
                self.assertEqual(t[i]['frames'][-1][prop],t[i+1]['frames'][0][prop])
    def test_repair_copy(self):
        r=dict(status='repair',action='polish',sha256='before',pending=[],repair=[dict(axis='camera',where=[2])])
        s=take();report,new=refine.propose(r,1,s,[2])
        self.assertNotIn('camera_gain',s['stops'][1]);self.assertEqual(report['rerender'],[2])
        self.assertLess(new['stops'][1]['camera_gain'],1)
        self.assertIsNone(refine.propose(r,3,s,[2])[1])
        with self.assertRaises(ValueError):refine.propose(r,1,s,[1])
    def test_ambiguous_lens(self):
        s=take();s['stops'][0].update(lens_mm=45,fov=31)
        with self.assertRaises(ValueError):cinema.apply(s,compare(setup_board()))
class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        import base64
        (self.root/'p.png').write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='))
        self.a=dict(package=dict(slides=1,videos=[],models=[]),sha256='test',repair=[])
        self.f=critique.fresh(self.a)
        self.f['observations']={k:'test' for k in critique.QUESTIONS}
        self.f['evidence']={'a':dict(kind='image',page=1,file='p.png')}
        for v in self.f['checks'].values():v.update(score=9,observation='fixture',refs=['a'])
    def report(self):
        return critique.assess(self.f,self.a,self.root)
    def test_thresholds(self):
        self.assertEqual(sum(critique.WEIGHTS.values()),100)
        self.assertEqual([critique.grade(x) for x in (95,90,85,75,60,59)],list('SABCDF'))
        self.assertEqual(self.report()['grade'],'A')
    def test_missing_image(self):
        self.f['evidence']={}
        self.assertIsNone(self.report()['score'])
    def test_motion_still(self):
        self.a['package']['videos']=[1]
        self.assertEqual(self.report()['status'],'partial')
    def test_fatal(self):
        self.f['blockers']=['hidden labels']
        self.assertEqual(self.report()['status'],'repair')
        self.assertIsNone(self.report()['grade'])
    def test_low_axis(self):
        self.f['checks']['finish']['score']=4
        self.assertEqual(self.report()['status'],'repair')
    def test_stale(self):
        review=self.report()
        with self.assertRaises(ValueError):critique.verify_report(review,'different',self.root)
        with (self.root/'p.png').open('ab') as f:f.write(b'changed')
        with self.assertRaises(ValueError):critique.verify_report(review,'test',self.root)
    def test_recheck(self):
        self.f['checks']['type']['score']=6
        old=self.report()
        self.f['checks']['type']['score']=10
        self.f['sha256']=self.a['sha256']='updated'
        self.assertEqual(critique.assess(self.f,self.a,self.root,prior=old)['status'],'partial')
        self.f['recheck']={'type':dict(observation='recheck',refs=['a'])}
        self.assertEqual(critique.assess(self.f,self.a,self.root,prior=old)['status'],'target_met')
    def test_path(self):
        self.f['evidence']['a']['file']='../other.png'
        with self.assertRaises(ValueError):self.report()
    def test_renormalized(self):
        self.f['checks']['model']['score']='na'
        self.assertEqual(self.report()['applicable_weight'],87)
        self.assertEqual(self.report()['score'],90)
if __name__=='__main__':unittest.main(verbosity=2)
