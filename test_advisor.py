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
    def test_smooth_gradient(self):
        x=np.linspace(.1,.6,128)
        self.a[:]=np.sqrt(x[None,:,None])
        report=measure(self.a,self.r)
        self.assertNotIn('Prova manuale',diagnose(report,self.m['tools']))
    def test_readonly(self):
        before=self.a.copy()
        r=defaults(self.a)
        render(self.a,r)
        measure(self.a,r)
        self.assertTrue(np.array_equal(before,self.a))

class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.steps=[
            dict(id='NoiseXTerminator',params={'denoise':.9},enabled=True,mask='private'),
            dict(id='HistogramTransformation',params={'H':[[0,.5,1,0,1]]*3+[[0,.32,1,0,1]]},enabled=True),
            dict(id='PixelMath',params={'expression':'private_mix*2.50','rescale':False},enabled=True)]
        self.row=dict(name='private',uid='uid1',index=3,steps=self.steps,mask=None)
        self.state=dict(target='uid1',rows=[self.row],when=1234)
    def test_context(self):
        from recorder import advice
        text=advice(self.state)
        self.assertIn('denoise=0.9',text)
        self.assertIn('mezzitoni 0.32',text)
        self.assertIn('Dopo quel passaggio',text)
    def test_undo_redo(self):
        from recorder import changes,advice
        undone=dict(self.state,rows=[dict(self.row,index=1)])
        self.assertIn('Undo',changes(self.state,undone)[0])
        self.assertIn('Redo',changes(undone,self.state)[0])
        self.assertNotIn('PixelMath',advice(undone))
        self.assertNotIn('mezzitoni',advice(undone))
    def test_branch_same_index(self):
        from recorder import changes
        branch=dict(self.state,rows=[dict(self.row,steps=self.steps[:2]+[dict(id='Convolution',params={})])])
        self.assertIn('ramo',changes(self.state,branch)[0])
    def test_rename_and_replacement(self):
        from recorder import changes
        renamed=dict(self.state,rows=[dict(self.row,name='after')])
        self.assertIn('after',changes(self.state,renamed)[0])
        new=dict(self.state,rows=[dict(self.row,uid='uid2')],target='uid2')
        self.assertEqual(len(changes(self.state,new)),2)
    def test_disabled(self):
        from recorder import safe_history,advice
        self.steps[0]['enabled']=False
        self.assertNotIn('NoiseXTerminator',advice(self.state))
        self.assertEqual(len(safe_history(self.state)['attivi']),2)
    def test_history_privacy(self):
        from recorder import safe_history
        self.steps.append(dict(id='private_plugin',params={'password':123,'sigma':'private'}))
        self.row['index']=4
        public=json.dumps(safe_history(self.state))
        for key in ('private','uid1','password','expression','sigma'):
            self.assertNotIn(key,public)
        self.assertIn('0.9',public)
        self.assertIn('false',public)
    def test_view_scope(self):
        from recorder import advice,describe
        self.state['rows'].append(dict(self.row,uid='uid2',name='other',index=0,steps=[]))
        self.state['target']='uid2'
        self.assertNotIn('NoiseXTerminator',advice(self.state))
        self.assertIn('NoiseXTerminator',describe(self.state))
    def test_no_history(self):
        from recorder import advice
        self.row.update(index=0,steps=[],incomplete=True)
        self.assertIn('incompleta',advice(self.state))
    def test_summary_skips_repeated_smoothing(self):
        from advisor import summary
        a=np.random.default_rng(42).normal(.2,.004,(128,128,3))
        r=measure(a,[[0,0,128,128]]*4)
        text=summary({'sessionState':self.state,'tools':{'Convolution':True}},r,'grana')
        self.assertNotIn('Prova manuale',text)
        self.assertIn('NoiseXTerminator',text)
