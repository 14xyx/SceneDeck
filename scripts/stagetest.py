"""A short generated video fixture checks timing, editable overlays and return navigation."""
import json, unittest,tempfile,subprocess,shutil
from pathlib import Path
from deck import read,scan
from timeline import compile_take
from stage import to_pages, stage
from workbench import write
from PIL import Image

def minimal():
    spec={'fps':12,'stops':[
        dict(id='start',hold=1.,target=[0,0,0],yaw=0,pitch=5,distance=4,links=[dict(shape='Enter',to=2)]),
        dict(id='detail',hold=1.,move=1.,target=[0,0,0],yaw=10,pitch=5,distance=3,links=[dict(shape='Back',to=1)])]}
    tracks,plan=compile_take(spec)
    captions={'stops':{'start':dict(title='Test',notes='Synthetic',actions={'Enter':'Open'}),
                       'detail':dict(title='Detail',side='right',actions={'Back':'Return'})},
              'navigation':{'home':1,'visit':[1,2,3],'return':[3]}}
    return tracks,plan,captions

class Stage(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.path=Path(d.name)
        self.t,self.p,self.c=minimal()
        for shot in self.t:Image.new('RGB',(160,90),'black').save(self.path/(shot['id']+'.png'))
    def test_labels(self):
        self.c['stops']['detail']['actions']={}
        with self.assertRaises(ValueError):to_pages(self.t,self.p,self.c,self.path)
    def test_aspect(self):
        Image.new('RGB',(80,80),'yellow').save(self.path/(self.t[1]['id']+'.png'))
        with self.assertRaises(ValueError):to_pages(self.t,self.p,self.c,self.path)
    def test_missing_stop(self):
        self.c['stops'].pop('detail')
        with self.assertRaises(ValueError):to_pages(self.t,self.p,self.c,self.path)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'requires FFmpeg and ffprobe')
    def test_three_clips(self):
        import math
        for shot in self.t:
            stem=self.path/shot['id']
            stem.with_suffix('.png').unlink()
            frames=b''.join(bytes([30+round(3*math.sin(2*math.pi*j/12))])*160*90*3 for j in range(12))
            subprocess.run(['ffmpeg','-loglevel','error','-f','rawvideo','-s','160x90','-r','12','-pix_fmt','rgb24','-i','-',
                       '-pix_fmt','yuv420p','-c:v','libx264','-threads','1',str(stem.with_suffix('.mp4'))],input=frames,check=True)
            subprocess.run(['ffmpeg','-loglevel','error','-i',str(stem.with_suffix('.mp4')),'-frames:v','1',
                            str(stem.with_suffix('.png'))],check=True)
        for key,value in [('tracks',self.t),('plan',self.p),('captions',self.c)]:write(self.path/(key+'.json'),value)
        result=stage(self.path,self.path/'captions.json',self.path/'output')
        self.assertEqual(result['package']['videos'],[1,2,3])
        self.assertEqual(result['package']['loops'],[1,3])
        self.assertEqual(result['package']['jumps'],[[1,2],[3,1]])
        self.assertEqual(result['package']['timed_ms'],{2:1080})
        slides=scan(read(self.path/'output/result.pptx'))['slides']
        self.assertIn('Synthetic',slides[0]['notes'])
        self.assertIn('Detail',slides[2]['text'])
        self.assertFalse(slides[1]['text'])
if __name__=='__main__':unittest.main(verbosity=2)
