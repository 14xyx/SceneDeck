"""Offline round trips on synthetic PPTX packages. No personal material or UI automation."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from pptx import Presentation
from PIL import Image
from deck import read, pages, xp, xml, rels, scan, validate
from directortest import sample
from orchestrate import run, digest
from rebuild import free_box, overlaps
from solid import build as solid
from workbench import build, write, load
from worktest import minimal

HERE=Path(__file__).resolve().parent
MOVIES=shutil.which('ffmpeg') and shutil.which('ffprobe')

class Rebuild(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.job=self.root/'job'
        self.job.mkdir()
        self.dest=self.root/'result'
        self.data=minimal()
        self.data['slides'][0]['objects'][0]['text']='Beam 120 mm'
        self.data['slides'][0]['notes']='Measured in 2020'
        self.source=self.root/'source'/'result.pptx'
        self.img=self.job/'poster.png'
        Image.new('RGB',(160,90),'teal').save(self.img)
        self.config=dict(mode='enhance',slides=[])

    def prepare(self):
        write(self.root/'fixture.json',self.data)
        build(self.root/'fixture.json',self.root/'source')
        self.config['source_sha256']=digest(self.source)

    def execute(self,*jobs):
        if not self.source.exists():self.prepare()
        self.config['slides']=jobs
        write(self.job/'scenes.json',self.config)
        return run(self.source,self.job,self.dest)

    def movie(self,still=False):
        source='color=blue:' if still else 'testsrc2='
        subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i',source+'s=160x90:r=10',
                        '-t','0.6','-an','-c:v','libx264','-pix_fmt','yuv420p',self.job/'demo.mp4'],check=True)
        return dict(name='Film',file='demo.mp4')

    def model(self):
        raw,_=solid(load(HERE.parent/'references'/'dial.json'))
        (self.job/'model.glb').write_bytes(raw)
        return dict(name='Model',file='model.glb',poster='poster.png')

    def test_three_states_keep_chart_notes_and_jump(self):
        report=self.execute(dict(slide=1,states=[[dict(shape='Point',box=[.15,.4,.5,.12])],
                                               [dict(shape='Point',box=[.25,.55,.45,.15])]]))
        self.assertEqual(report['pages'],[[1,2,3],[4]])
        original=read(self.source)
        path=self.dest/'result.pptx'
        result=read(path)
        self.assertEqual(digest(self.source),self.config['source_sha256'])
        self.assertEqual(len(Presentation(path).slides),4)
        self.assertEqual(result[pages(result)[3]],original[pages(original)[1]])
        self.assertEqual(validate(result)['jumps'],[[1,4],[2,4],[3,4]])
        notes=set()
        for i,f in enumerate(pages(result)[:3]):
            n=next(k for k in rels(result,f).values() if k.startswith('ppt/notesSlides/'))
            self.assertIn(f,rels(result,n).values())
            self.assertIn('Measured in 2020',scan(result)['slides'][i]['notes'])
            notes.add(n)
        self.assertEqual(len(notes),3)
        self.assertEqual(load(self.dest/'audit.json')['native_slides'],[2,3])

    def test_multiple_source_numbers(self):
        self.data['slides'].insert(1,dict(slide=2,objects=[dict(name='Label',text='State',box=[.2,.2,.3,.2])]))
        self.data['slides'][2]['slide']=3
        self.data['slides'][0]['links'][0]['to']=3
        summary=self.execute(dict(slide=2,states=[[dict(shape='Label',box=[.1,.45,.25,.15])]]),
                             dict(slide=1,states=[[dict(shape='Point',box=[.14,.4,.5,.13])]],
                                  links=[dict(shape='Head',to=2)]))
        self.assertEqual(summary['pages'],[[1,2],[3,4],[5]])
        self.assertIn([1,3],load(self.dest/'audit.json')['package']['jumps'])

    def test_pair_without_new_pages(self):
        self.data['slides'][1]=dict(slide=2,objects=[dict(name='Second',text='B',box=[.2,.5,.4,.2])])
        summary=self.execute(dict(slide=2,match=[{'from':'Point','to':'Second'}]))
        self.assertEqual(summary['pages'],[[1],[2]])
        result=read(self.dest/'result.pptx')
        for f in pages(result):
            self.assertIn('!!SceneDeckPair1',xp(xml(result[f]),'.//p:cNvPr/@name'))
        self.assertEqual(load(self.dest/'audit.json')['native_slides'],[2])

    def test_match_does_not_unlock_prior_page(self):
        self.data['slides'].append(dict(slide=3,objects=[dict(name='End',text='C',box=[.2,.5,.4,.2])]))
        with self.assertRaisesRegex(ValueError,'editable adjacent'):
            self.execute(dict(slide=3,match=[{'from':'Plot','to':'End'}]))

    def test_fixed_count_refuses_extra_states(self):
        self.data['slides']=self.data['slides'][:1]
        del self.data['slides'][0]['links']
        self.config['mode']='reimagine'
        direction=sample()
        direction['constraints']['fixed_count']=True
        write(self.job/'direction.json',direction)
        write(self.job/'caps.json',dict(routes=['keep','native','blender'],delivery='pptx'))
        with self.assertRaisesRegex(ValueError,'Fixed count'):
            self.execute(dict(slide=1,states=[[dict(shape='Point',box=[.15,.55,.45,.12])]]))

    def test_preserve_hard_lock(self):
        with self.assertRaisesRegex(ValueError,'protected'):
            self.execute(dict(slide=2,scene=self.model()))
        self.assertFalse(self.dest.exists())

    def test_changed_source(self):
        self.prepare()
        self.config['source_sha256']='stale'
        with self.assertRaisesRegex(ValueError,'changed'):
            self.execute(dict(slide=1,scene=self.model()))

    def test_fresh_output(self):
        self.dest.mkdir()
        with self.assertRaisesRegex(ValueError,'fresh'):
            self.execute(dict(slide=1,scene=self.model()))

    def test_reject_text_replacement(self):
        with self.assertRaisesRegex(ValueError,'plain picture'):
            self.execute(dict(slide=1,scene=dict(self.model(),replace='Head')))

    def test_reject_overlap(self):
        with self.assertRaisesRegex(ValueError,'overlaps'):
            self.execute(dict(slide=1,scene=dict(self.model(),box=[.06,.1,.4,.14])))

    def test_deny_external_asset(self):
        with self.assertRaisesRegex(ValueError,'local project'):
            self.execute(dict(slide=1,scene=dict(name='Scene',file='../fixture.json')))

    def test_master_title(self):
        doc=Presentation()
        sl=doc.slides.add_slide(doc.slide_layouts[5])
        sl.shapes.title.text='Heading'
        bottom=(sl.shapes.title.top+sl.shapes.title.height)/doc.slide_height
        self.source.parent.mkdir()
        doc.save(self.source)
        self.config['source_sha256']=digest(self.source)
        summary=self.execute(dict(slide=1,scene=self.model()))
        self.assertGreater(summary['areas'][0]['box'][1],bottom)

    def test_model_fit(self):
        report=self.execute(dict(slide=1,scene=self.model()))
        a=report['areas'][0]['box']
        self.assertAlmostEqual(a[2],a[3],places=4)
        # Use the actual source boxes. The media can sit below a wider title.
        for obj in self.data['slides'][0]['objects']:
            self.assertFalse(overlaps(a,obj['box']))
        self.assertGreaterEqual(a[0]-.62,.025*9/16-1e-6)
        self.assertLessEqual(a[0]+a[2],1-.025*9/16+1e-6)
        self.assertEqual(load(self.dest/'audit.json')['package']['models'],[1])
        self.assertTrue(load(self.dest/'audit.json')['original_checked'])

    def test_reflow_then_fit(self):
        edits=[dict(shape=k,box=[.05,y,.25,.12]) for k,y in zip(['Head','Point','Next'],[.1,.33,.7])]
        summary=self.execute(dict(slide=1,edits=edits,scene=self.model()))
        self.assertGreater(summary['areas'][0]['box'][2],.6)

    def test_real_direction(self):
        self.data['slides']=self.data['slides'][:1]
        del self.data['slides'][0]['links']
        self.config['mode']='reimagine'
        direction=sample()
        write(self.job/'direction.json',direction)
        write(self.job/'caps.json',dict(routes=['keep','native','morph'],delivery='pptx'))
        self.execute(dict(slide=1,states=[[dict(shape='Point',box=[.15,.55,.45,.12])]]))
        audit=load(self.dest/'audit.json')
        self.assertEqual(audit['scope'],'creative-plan')
        self.assertFalse(audit['repair'] or audit['creative_pending'])

    def test_planned_morph_rejects_reveal(self):
        self.data['slides']=self.data['slides'][:1]
        del self.data['slides'][0]['links']
        self.config['mode']='reimagine'
        write(self.job/'direction.json',sample())
        write(self.job/'caps.json',dict(routes=['keep','native','morph'],delivery='pptx'))
        with self.assertRaisesRegex(ValueError,'Review failed'):
            self.execute(dict(slide=1,reveal=[dict(shapes=['Point'])]))
        self.assertFalse(self.dest.exists())

    def test_unchanged_state(self):
        with self.assertRaisesRegex(ValueError,'change position'):
            self.execute(dict(slide=1,states=[[dict(shape='Point',box=[.14,.33,.5,.13])]]))

    def test_busy_region(self):
        with self.assertRaisesRegex(ValueError,'No clear'):
            free_box([1000,500],[[0,0,1000,500]],1.6)

    @unittest.skipUnless(MOVIES,'requires FFmpeg')
    def test_replace_picture_and_decode(self):
        self.data['slides'][0]['objects'].append(dict(kind='image',file='job/poster.png',name='Original',box=[.7,.3,.26,.26]))
        summary=self.execute(dict(slide=1,scene=dict(self.movie(),replace='Original',autoplay=False)))
        self.assertEqual(summary['areas'][0]['box'],[.7,.3,.26,.26])
        self.assertEqual(load(self.dest/'audit.json')['package']['videos'],[1])
        self.assertEqual(load(self.dest/'quality.json')['clips'][0]['frames'],6)
        self.assertEqual(len(list(self.dest.glob('scene-1-key-*.png'))),3)
        self.assertFalse(validate(read(self.dest/'result.pptx'))['loops'])

    @unittest.skipUnless(MOVIES,'requires FFmpeg')
    def test_frozen_video(self):
        with self.assertRaisesRegex(ValueError,'frozen'):
            self.execute(dict(slide=1,scene=self.movie(True)))
        self.assertFalse(self.dest.exists())

if __name__=='__main__':unittest.main(verbosity=2)
