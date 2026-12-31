import json, threading, time, unittest
from unittest.mock import patch
from metrics import np, recipe, measure, validate, defaults, render, diagnose, identity, fine
from provider import ask, decode, expired, payload, topic, OPTIONS

class AdvisorTests(unittest.TestCase):
    def setUp(self):
        self.a=np.full((128,128,3),.15)
        self.r=[[0,0,96,96]]*4
        self.rng=np.random.default_rng(42)
        self.m=dict(pid=123,instance=1,view='a',revision=0,parentRevision=0,x=0,y=0,width=128,height=128,channels=3,tools={'Convolution':True})
    def bg(self):
        return measure(self.a,self.r)['regioni']['Fondo']
    def test_uniform(self):
        self.assertEqual(self.bg()['R']['fine'],0)
        self.assertEqual(self.bg()['copertura'],1)
    def test_diffuse_red(self):
        self.a[:48,:48,0]+=.03
        self.assertLess(self.bg()['copertura'],.8)
        self.assertGreater(measure(self.a,self.r)['regioni']['Debole']['R']['contrasto90_10'],.02)
    def test_red_noise(self):
        self.a[:,:,0]+=self.rng.normal(0,.01,(128,128))
        self.assertAlmostEqual(self.bg()['R']['fine'],2.55,delta=.14)
        self.assertIn('R prevale',diagnose(measure(self.a,self.r),self.m['tools']))
    def test_saturated(self):
        self.a[32,32]=1
        self.assertEqual(self.bg()['saturi'],1)
        self.assertAlmostEqual(self.bg()['copertura'],1-25/96**2,places=4)
        self.a[:]=1
        self.assertTrue(self.bg()['insufficiente'])
        self.assertIsNone(self.bg()['G']['fine'])
    def test_mono(self):
        self.a=self.a[:,:,:1]
        self.assertIn('K',self.bg())
        self.assertEqual(render(self.a,self.r)[0][1].size,(96,96))
    def test_preview(self):
        for rect in [[-1,0,8,8],[100,10,30,30],[0,0,1,1]]:
            with self.assertRaises(ValueError): validate(rect,128,128)
    def test_recipe(self):
        self.assertIn('assente',recipe(None))
        self.assertIn('non interpretabile',recipe('bad'))
        mix={'recipe':{'ids':['S','Ha','OH','OS'],'matrix':[[2.5,0,0,0],[0,.44,0,0],[0,0,.68,0]]}}
        self.assertNotIn('OS',recipe(json.dumps(mix)))
        self.assertIn('0.68 × OH',recipe(json.dumps(mix)))
    def test_two_instances_and_changes(self):
        base=identity(self.m,self.a)
        for key in ['instance','pid','revision','view','parentRevision']:
            self.assertNotEqual(base,identity(dict(self.m,**{key:4}),self.a))
        self.a[0,0,0]+=.01
        self.assertNotEqual(base,identity(self.m,self.a))
    def test_cancel_timeout(self):
        e=threading.Event()
        with self.assertRaises(TimeoutError):expired(time.monotonic()-121,e)
        e.set()
        with self.assertRaises(InterruptedError):expired(time.monotonic(),e)
    def test_absent(self):
        with patch('provider.cli',return_value=None):
            with self.assertRaises(RuntimeError):ask({},[],threading.Event())
    def test_privacy(self):
        self.m.update(view='PRIVATE',history=['PRIVATE'],recipe='PRIVATE')
        self.assertNotIn('PRIVATE',json.dumps(payload(self.m,measure(self.a,self.r),topic('grana PRIVATE'))))
    def test_schema(self):
        def event(obj):
            return json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(obj))))
        with self.assertRaises(ValueError):decode(event({'code':'run()'}))
        r=decode(event({k:v[0] for k,v in OPTIONS.items()})+'\n'+json.dumps(dict(type='turn.completed',usage={'input_tokens':0})))
        self.assertEqual(r[1]['input_tokens'],0)
        self.assertIsNone(r[1]['output_tokens'])
    def test_large_scale(self):
        self.a+=np.arange(128)[None,:,None]*.0003
        self.assertGreater(measure(self.a,self.r)['regioni']['Debole']['G']['scala16'],1)
    def test_readonly(self):
        before=self.a.copy()
        r=defaults(self.a)
        render(self.a,r)
        measure(self.a,r)
        self.assertTrue(np.array_equal(before,self.a))
