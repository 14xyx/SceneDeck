"""Synthetic geometry, choreography, framing and calibration contracts."""
import unittest, math, struct, json
from pathlib import Path
from PIL import Image
from solid import build,geometry
from timeline import compile_take
from curves import compile_keys,interpolate,motion_report
from fidelity import compare,propose
from framing import inspect
ROOT=Path(__file__).resolve().parent.parent/'references'
def fixture(name='dial-motion'):
    return json.loads((ROOT/(name+'.json')).read_text(encoding='utf8'))

class Geometry(unittest.TestCase):
    def test_binary(self):
        data,info=build(fixture('dial'))
        magic,v,size,length,chunk=struct.unpack_from('<4sIII4s',data)
        self.assertEqual((magic,v,size,chunk),(b'glTF',2,len(data),b'JSON'))
        doc=json.loads(data[20:20+length])
        self.assertEqual(doc['buffers'][0]['byteLength']+length+28,len(data))
        self.assertEqual(len(doc['nodes']),205)
        self.assertLess(info['meshes'],info['nodes'])
        grip=[n for n in doc['nodes'] if n['name'].startswith('Grip_')]
        self.assertEqual(len(grip),96)
        self.assertEqual(len({n['mesh'] for n in grip}),1)
        self.assertAlmostEqual(grip[0]['translation'][2],.03)
        self.assertAlmostEqual(grip[24]['translation'][0],.03)
    def test_normals(self):
        for obj in fixture('dial')['parts']:
            if obj['kind']=='group':continue
            v,n,ind=geometry(obj)
            self.assertEqual(len(v),len(n))
            self.assertLess(max(ind),len(v))
            for normal in n:self.assertAlmostEqual(math.hypot(*normal),1)
            for j in range(0,len(ind),3):
                a,b,c=ind[j:j+3]
                u=[x-y for x,y in zip(v[b],v[a])]
                w=[x-y for x,y in zip(v[c],v[a])]
                cross=[u[(k+1)%3]*w[(k+2)%3]-u[(k+2)%3]*w[(k+1)%3] for k in range(3)]
                self.assertGreater(sum(x*y for x,y in zip(cross,n[a])),0)
    def test_bad_bevel(self):
        with self.assertRaises(ValueError):geometry(dict(kind='box',size=[5,4,2],bevel=1))
    def test_duplicate(self):
        data=fixture('dial');data['parts'].append(data['parts'][0])
        with self.assertRaises(ValueError):build(data)
    def test_parent(self):
        data=fixture('dial');data['parts'][0]['parent']='absent'
        with self.assertRaises(ValueError):build(data)
    def test_degenerate(self):
        with self.assertRaises(ValueError):geometry(dict(kind='lathe',profile=[[1,1],[1,1]]))

class Cues(unittest.TestCase):
    def test_endpoint(self):
        t,_=compile_take(fixture());report=motion_report(t)
        self.assertEqual(t[1]['cue_frames'],[32,40,44,83])
        for name in ['lift','twist','eye','focus']:
            self.assertEqual(t[0]['frames'][0][name],t[1]['frames'][0][name])
            self.assertEqual(t[1]['frames'][-1][name],t[2]['frames'][0][name])
        self.assertGreater(report[0]['peak_per_second']['lift']['rate'],0)
    def test_holds(self):
        t,_=compile_take(fixture());move=t[1]['frames']
        self.assertTrue(all(f['lift']==0 for f in move[:40]))
        self.assertTrue(all(f['twist']==72 for f in move[44:]))
        self.assertLessEqual(max(f['twist'] for f in move),85)
    def test_conflict(self):
        s=fixture();s['stops'][1]['windows']={'lift':[.1,.9]}
        with self.assertRaises(ValueError):compile_take(s)
    def test_scale(self):
        s=fixture();s['bindings'][1]['property']='scale'
        s['stops'][0]['channels']['twist']=1
        s['stops'][1]['keys']['twist'][0][1]=0
        with self.assertRaises(ValueError):compile_take(s)
    def test_sampling(self):
        s=fixture();s['stops'][1]['keys']['lift']=[[.01,0],[.011,.5]]
        with self.assertRaises(ValueError):compile_take(s)
    def test_round_trip(self):
        s=fixture();x=s['stops'][1];x.update(s['stops'][0]);x['id']='round'
        tracks,_=compile_take(s)
        values=[v['twist'] for v in tracks[1]['frames']]
        self.assertEqual(values[0],values[-1]);self.assertGreater(max(values),80)
    def test_path(self):
        keys=compile_keys(dict(x=0),dict(x=1),{'keys':{'x':[[.1,.7],[.8,.9]]}}, {})
        curve=keys['x'];vals=[interpolate(curve,i/100) for i in range(101)]
        self.assertEqual(vals,sorted(vals));self.assertEqual(vals[10],.7)
    def test_reframe(self):
        s=fixture();s['stops'][1]['keys']['distance']=[[.6,5]]
        inspect(s,[dict(depth=1,center=[.5,.5],box=[.05,.03,.98,.9],clip='a',frame=1,node='x')],.04)
        self.assertGreater(s['stops'][1]['keys']['distance'][0][1],5)
        compile_take(s)

def mask(x=25,w=50):
    im=Image.new('L',(100,100));im.paste(255,(x,25,x+w,75))
    return im
class Fidelity(unittest.TestCase):
    def test_perfect(self):
        m=compare(mask(),mask(),'mask')['metrics']
        self.assertEqual(m['iou'],1);self.assertEqual(m['center_error'],0)
    def test_shift(self):
        report=compare(mask(),mask(35),'mask',targets={'iou':.9})
        self.assertEqual(report['outside_tolerance'],['iou'])
        self.assertEqual(report['metrics']['normalized_iou'],1)
        new=propose(fixture(),report,'assembled')
        self.assertAlmostEqual(new['stops'][0]['shift'],.04)
    def test_border(self):
        with self.assertRaises(ValueError):propose(fixture(),compare(mask(),mask(0),'mask'),'assembled')
    def test_opaque(self):
        with self.assertRaises(ValueError):compare(mask(),mask())
    def test_color(self):
        a=Image.new('RGBA',(100,100),'red');a.putalpha(mask())
        b=Image.new('RGBA',(100,100),'blue');b.putalpha(mask())
        self.assertAlmostEqual(compare(a,b)['metrics']['mean_rgb_error'],2/3)
if __name__=='__main__':unittest.main(verbosity=2)
