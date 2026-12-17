"""Synthetic tests for scene review, bounded repairs and real package round trips."""
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from PIL import Image

from acceptance import assess, fresh
from deck import read, scan
from orchestrate import digest,run
from qualitygate import motion,measure,verify,fps
from refit import nearest,strictly_better,undo_risky_edits
from workbench import write,load,build

def inspect(values):
    return motion(BytesIO(bytes(values)),len(values),10,1)

class Signals(unittest.TestCase):
    def test_flash_beyond_keyframes(self):
        stats=inspect([40,42,255,42,43,44,45,46,47])
        self.assertEqual(stats['flags'],[dict(code='single_frame_flash',frame=2,seconds=.2)])

    def test_discontinuity(self):
        self.assertEqual(inspect([34,40,180,186])['flags'][0]['code'],'abrupt_change')

    def test_mid_hold(self):
        self.assertEqual(inspect([10]+[11]*8+[12,13])['flags'][0]['code'],'internal_hold')

    def test_end_pauses(self):
        self.assertFalse(inspect([10]*12+[12,15]+[17]*20)['flags'])

    def test_smooth(self):
        self.assertFalse(inspect(list(range(10,90)))['flags'])

    def test_frozen(self):
        self.assertEqual(inspect([11]*5)['flags'][0]['code'],'frozen')

    def test_rate_fallback(self):
        self.assertEqual(fps(dict(avg_frame_rate='0/0',r_frame_rate='24/1')),24)

    def test_truncated(self):
        with self.assertRaises(ValueError):motion(BytesIO(bytes(4)),10,10,1)

    def test_no_room(self):
        self.assertIsNone(nearest([0,0,80,80],(100,100),[(0,0,100,100)]))

    def test_no_new_problem_allowed(self):
        a=dict(pages=[[1]],issues=[dict(slide=1,code='faint_text'),dict(slide=1,code='outside')])
        b=dict(pages=[[1]],issues=[dict(slide=1,code='possible_blank')])
        self.assertFalse(strictly_better(a,b))
        self.assertTrue(strictly_better(a,dict(pages=[[1]],issues=[])))

    def test_keep_unrelated_edit(self):
        data=dict(slides=[dict(slide=1,edits=[dict(shape=3),dict(shape='Other')],reveal=[{}])])
        retry,changed=undo_risky_edits(data,dict(pages=[[1,2]],issues=[dict(slide=2,shape='Head',object_id='3',code='faint_text')]))
        self.assertEqual(changed,[1])
        self.assertEqual(retry['slides'][0]['edits'],[dict(shape='Other')])
        self.assertEqual(len(data['slides'][0]['edits']),2)

    def test_blank_render(self):
        before=Image.new('RGB',(100,100),'white')
        after=before.copy()
        before.paste('black',(5,5,40,40))
        self.assertTrue(measure(before,after)['possible_blank'])
        self.assertFalse(measure(after,after)['possible_blank'])

class Pipeline(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.out=self.root/'checked'
        self.source=self.root/'original'/'result.pptx'
        spec=dict(slides=[dict(slide=1,notes='Evidence 123',objects=[
            dict(name='Heading',text='Check 120 mm',box=[.05,.05,.55,.13],pt=32,color='#112244',bold=True),
            dict(name='Mover',text='A',box=[.05,.4,.1,.1],pt=20),
            dict(name='Middle',text='B',box=[.4,.4,.1,.1],pt=20)])])
        write(self.root/'input.json',spec)
        build(self.root/'input.json',self.root/'original')
        self.original=digest(self.source)
        self.job=self.root/'job'
        self.job.mkdir()

    def execute(self,preview=False,repair=True,**job):
        config=dict(source_sha256=self.original,mode='enhance',slides=[dict(slide=1,**job)])
        write(self.job/'scenes.json',config)
        result=run(self.source,self.job,self.out,preview,repair)
        self.assertEqual(self.original,digest(self.source))
        self.assertEqual(config,load(self.job/'scenes.json'))
        return result

    def clip(self,name,signal):
        if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):self.skipTest('FFmpeg needed')
        args=['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pixel_format','gray','-video_size',
              '128x72','-framerate','10','-i','pipe:0','-an','-c:v','libx264','-pix_fmt','yuv420p',self.job/name]
        subprocess.run(args,check=True,input=b''.join(bytes([v])*(128*72) for v in signal))

    def test_morph_crossing(self):
        summary=self.execute(states=[[dict(shape='Mover',box=[.8,.4,.1,.1])]])
        self.assertEqual(summary['issues'][0]['code'],'possible_crossing')
        self.assertEqual(summary['issues'][0]['slide'],2)

    def test_clear_path_missing_proof(self):
        result=self.execute(states=[[dict(shape='Mover',box=[.2,.7,.1,.1])]])
        self.assertEqual(result['inspection'],'partial')
        self.assertFalse(result['issues'])
        review=assess(fresh(),load(self.out/'audit.json'),self.out)
        self.assertIn('Source and output renders not compared',review['pending'])

    def test_translate_edited_text(self):
        result=self.execute(edits=[dict(shape='Middle',box=[.06,.4,.1,.1])],reveal=[dict(shapes=['Middle'])])
        self.assertEqual(result['repairs'][0]['action'],'move_edited_text')
        self.assertFalse(result['layout_review'])

    def test_video_refit(self):
        self.clip('shot.mp4',range(40,90,5))
        result=self.execute(scene=dict(name='Shot',file='shot.mp4',box=[.05,.05,.3,.3]))
        self.assertEqual(result['repairs'][0]['action'],'refit_scene')
        self.assertAlmostEqual(result['areas'][0]['box'][2],.3,places=4)
        self.assertFalse(result['issues'])

    def test_risky_clip_and_stale_proof(self):
        self.clip('shot.mp4',[31,32,250,32,33,34,35,36,37])
        self.execute(scene=dict(name='Shot',file='shot.mp4'))
        gate=load(self.out/'inspection.json')
        self.assertEqual(gate['issues'][0]['code'],'single_frame_flash')
        self.assertTrue(load(self.out/'quality.json')['review'])
        verify(gate,self.out,digest(self.out/'result.pptx'))
        self.assertTrue(list(self.out.glob('*risk-*.png')))
        (self.out/'scene-1-key-1.png').write_bytes(b'edited')
        with self.assertRaisesRegex(ValueError,'changed'):verify(gate,self.out,gate['sha256'])

    @unittest.skipUnless(shutil.which('soffice') and shutil.which('pdftoppm'),'requires local page renderer')
    def test_visual_retry_reuses_movie(self):
        self.clip('shot.mp4',range(40,90,5))
        result=self.execute(preview=True,edits=[dict(shape='Heading',color='#FFFFFF')],
                            scene=dict(name='Shot',file='shot.mp4'))
        self.assertTrue(result['repairs'][-1]['accepted'])
        reuse=next(entry for entry in result['repairs'] if entry['action']=='reuse_checked_scene')
        self.assertEqual(reuse['sha256'],digest(self.job/'shot.mp4'))
        self.assertEqual(load(self.out/'audit.json')['video_sha256'],[reuse['sha256']])

    def test_alternate(self):
        self.clip('shot.mp4',[30,32,200,32,36,37])
        self.clip('clean.mp4',[30,32,33,34,36,37])
        result=self.execute(scene=dict(name='S',file='shot.mp4',alternates=['clean.mp4']))
        self.assertEqual(result['repairs'][0]['action'],'select_alternate')
        self.assertEqual(load(self.out/'audit.json')['video_sha256'],[digest(self.job/'clean.mp4')])
        self.assertFalse(result['issues'])

    def test_no_bad_alternate(self):
        self.clip('shot.mp4',[30,32,200,32,36,37])
        self.clip('bad.mp4',[10]*8)
        result=self.execute(scene=dict(name='S',file='shot.mp4',alternates=['bad.mp4']))
        self.assertEqual(result['repairs'][0]['action'],'keep_original')
        self.assertEqual(load(self.out/'audit.json')['video_sha256'],[digest(self.job/'shot.mp4')])
        self.assertTrue(result['issues'])

    @unittest.skipUnless(shutil.which('soffice') and shutil.which('pdftoppm'),'requires local page renderer')
    def test_actual_visual_retry(self):
        result=self.execute(preview=True,edits=[dict(shape='Heading',color='#FFFFFF')],
                            reveal=[dict(shapes=['Middle'])])
        self.assertTrue(result['repairs'][-1]['accepted'])
        self.assertFalse(result['issues'])
        self.assertTrue((self.out/'rejected-compare-001-001.png').exists())
        self.assertTrue((self.out/'compare-001-001.png').exists())
        audit=load(self.out/'audit.json')
        self.assertEqual(audit['inspection'],load(self.out/'inspection.json'))
        verify(audit['inspection'],self.out,digest(self.out/'result.pptx'))
        self.assertEqual(scan(read(self.source))['slides'][0]['text'],scan(read(self.out/'result.pptx'))['slides'][0]['text'])

if __name__=='__main__':unittest.main(verbosity=2)
