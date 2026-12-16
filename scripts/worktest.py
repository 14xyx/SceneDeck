"""Local synthetic OOXML tests, including both creation and patching."""
import unittest,tempfile,json,copy
from pathlib import Path
from deck import scan,read,pages,rp,xp,xml
from workbench import build,rect
def minimal():
    return {'slides':[
        {'slide':1,'notes':'fixture', 'objects':[
            {'name':'Head','text':'A','box':[.06,.1,.6,.12],'pt':30},
            {'name':'Point','text':'B','box':[.14,.33,.5,.13]},
            {'name':'Next','text':'C','box':[.12,.78,.5,.10]}],
         'links':[{'shape':'Next','to':2}]},
        {'slide':2,'objects':[{'name':'Heading','text':'D','box':[.08,.09,.8,.1]},
            {'kind':'table','name':'Cells','box':[.08,.37,.36,.36],'rows':[['A','B'],['1','2']]},
            {'kind':'chart','name':'Plot','chart':'column','box':[.53,.3,.39,.5],
             'categories':['A','B'],'series':[{'name':'N','values':[1,2]}]}]}]}
class Workbench(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
    def runjob(self,data,name='work'):
        spec=self.root/(name+'.json');spec.write_text(json.dumps(data))
        return build(spec,self.root/name)
    def test_editable(self):
        self.runjob(minimal())
        d=read(self.root/'work/result.pptx')
        a,b=scan(d)['slides']
        self.assertIn('fixture',a['notes']);self.assertEqual((b['charts'],b['tables']),(1,1))
        self.assertTrue(any(k.endswith('.xlsx') for k in d))
    def test_patch(self):
        self.runjob(minimal())
        job=dict(source='work/result.pptx',locked=[2],slides=[dict(slide=1,
                 edits=[dict(shape='Head',color='#AA0012',bold=True,pt=33,font='Arial'),
                        dict(shape='Point',expect='B',text='new')],
                 align=[dict(mode='left',shapes=['Head','Point','Next']),dict(mode='space-y',shapes=['Head','Point','Next'])],
                 reveal=[dict(shapes=['Point'])])])
        r=self.runjob(job,'patch')
        self.assertEqual(r['package']['jumps'],[[1,2]])
        d=read(self.root/'patch/result.pptx');orig=read(self.root/'work/result.pptx')
        self.assertEqual(d[pages(d)[1]],orig[pages(orig)[1]])
        self.assertIn('new',scan(d)['slides'][0]['text'])
        self.assertEqual(len({n['xywh'][0] for n in scan(d)['slides'][0]['objects']}),1)
        self.assertTrue(xp(xml(d[pages(d)[0]]),'p:timing'))
    def test_reject_locked(self):
        self.runjob(minimal())
        with self.assertRaises(ValueError):self.runjob(dict(source='work/result.pptx',locked=[2],slides=[dict(slide=2)]),'bad')
        self.assertFalse((self.root/'bad').exists())
    def test_stale(self):
        self.runjob(minimal())
        with self.assertRaises(ValueError):self.runjob(dict(source='work/result.pptx',slides=[dict(slide=1,edits=[dict(shape='Head',expect='wrong',text='x')])]),'bad')
    def test_invalid_chart(self):
        s=minimal();s['slides'][1]['objects'][-1]['series'][0]['values']=[5]
        with self.assertRaises(ValueError):self.runjob(s)
    def test_overflow(self):
        with self.assertRaises(ValueError):rect([.8,.5,.5,.2],[100,100])
    def test_overlap(self):
        s=minimal();s['slides'][0]['objects'][1]['box']=[.07,.11,.46,.08]
        self.assertTrue(self.runjob(s)['layout_review'])
    def test_repeat(self):
        self.runjob(minimal())
        with self.assertRaises(ValueError):self.runjob(minimal())
    def test_bad_destination(self):
        s=minimal();s['slides'][0]['links'][0]['to']=99
        with self.assertRaises(ValueError):self.runjob(s)
        self.assertFalse((self.root/'work').exists())
if __name__=='__main__':unittest.main(verbosity=2)
