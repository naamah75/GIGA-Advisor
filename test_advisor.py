import json, threading, time, unittest
from unittest.mock import patch
from metrics import np, recipe, measure, validate, defaults, render, diagnose, identity, fine
from provider import ask, decode, expired, payload, topic, FIELDS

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
        self.assertNotIn('PRIVATE',json.dumps(payload(self.m,measure(self.a,self.r),'Domanda libera')))
    def test_schema(self):
        def event(obj):
            return json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(obj))))
        with self.assertRaises(ValueError):decode(event({'code':'run()'}))
        r=decode(event({k:'risposta' for k in FIELDS})+'\n'+json.dumps(dict(type='turn.completed',usage={'input_tokens':0})))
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
        self.assertNotIn('denoise=',text)
        self.assertNotIn('ultimo',text.lower())
        self.assertIn('regolazioni successive',text)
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
        self.assertNotIn('NoiseXTerminator',text)

class InterfaceTests(unittest.TestCase):
    def test_drag_limits(self):
        from regions import moved
        self.assertEqual(moved([2,4,50,45],5000,-10,200,100),[150,0,50,45])
        self.assertEqual(moved([2,4,50,45],-99,900,200,100,True),[2,4,2,96])

    def test_label_overlap(self):
        from regions import label_box
        labels=[]
        for i in range(4):
            box=label_box(399,299,400,300,labels)
            self.assertLessEqual(box[2],400)
            self.assertTrue(all(b[1]>=box[3] or b[3]<=box[1] for b in labels))
            labels.append(box)

    def test_question_verbatim(self):
        q='Comment corriger un reflet violet près du centre ?'
        m=dict(width=400,height=300,channels=3,tools={},view='private')
        self.assertEqual(payload(m,{},q)['domanda'],q)
        self.assertEqual(topic(q),'libera')
        self.assertEqual(payload(m,{},'La grana cambia dopo la fusione HDR?')['domanda'],'La grana cambia dopo la fusione HDR?')

    def test_question_secrets(self):
        from provider import checked_question
        for question in ('','analizza C:/dati/', 'password=abc','a'*3001,'45.12345, 10.55789'):
            with self.assertRaises(ValueError):checked_question(question)

    def test_technical_details(self):
        from recorder import describe
        row=dict(uid='123',name='Test',index=1,steps=[dict(id='NoiseXTerminator',params={'denoise':.9})])
        state=dict(target='123',rows=[row],when=1780000000000)
        self.assertNotIn('denoise =',describe(state,False))
        self.assertEqual(describe(state,True).count('denoise ='),1)

    def test_measurement_table(self):
        from advisor import measurements,summary
        m=dict(tools={},sessionState=dict(target='1',rows=[dict(uid='1',index=0,steps=[])]))
        r=measure(np.full((128,128,3),.25),[[0,0,96,96]]*4)
        self.assertIn('Mediana',measurements(r))
        self.assertNotIn('Mediana',summary(m,r,'grana'))
        self.assertIn('Chiedi a Codex',summary(m,r,'libera'))

    def test_answer_schema(self):
        def event(obj):
            return json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(obj))))
        answer=dict(risposta='Controlla il riflesso.',evidenza='Fondo uniforme.',limiti='Manca una preview.',verifica='Confronta due zone.')
        self.assertEqual(decode(event(answer))[0],answer)
        for obj in [dict(answer,risposta=''),dict(answer,script='()'),dict(answer,verifica=10)]:
            with self.assertRaises(ValueError):decode(event(obj))

class CoachTests(unittest.TestCase):
    def setUp(self):
        from coach import INVENTORY
        self.img=np.random.default_rng(365).normal(.2,.005,(256,256,3))
        self.box=[[0,0,96,96],[128,128,96,96],[128,0,96,96],[0,128,96,96]]
        self.row=dict(uid='v',steps=[],index=0)
        self.m=dict(sessionState=dict(target='v',rows=[self.row]),tools=dict.fromkeys(INVENTORY,True))
    def plan(self,key='auto',delta=None):
        from coach import plan
        return plan(self.m,measure(self.img,self.box),key,delta)
    def test_select_denoise(self):
        self.assertEqual(self.plan()['tool'],'NoiseXTerminator')
        self.assertIn('0,45',self.plan()['trial'])
    def test_no_repeat(self):
        self.row.update(index=1,steps=[dict(id='NoiseXTerminator',params={})])
        self.assertNotIn(self.plan()['tool'],['NoiseXTerminator','Convolution'])
        self.row.update(index=0)
        self.assertEqual(self.plan()['tool'],'NoiseXTerminator')
    def test_missing_tool(self):
        self.m['tools']['NoiseXTerminator']=False
        self.assertEqual(self.plan()['tool'],'Convolution')
        self.m['tools']={}
        self.assertEqual(self.plan()['tool'],'')
    def test_oriented(self):
        self.img[:]=(.3+.03*np.sin(np.arange(256)))[None,:,None]
        self.assertIn('orientata',self.plan()['title'])
    def test_disjoint_controls(self):
        self.img[:,:,0]=.2+(self.img[:,:,0]-.2)*4
        r=measure(self.img,self.box)
        self.assertTrue(r['controlli'])
        for c in r['controlli']:
            x,y,w,h=c['xywh']
            self.assertTrue(x>=96 or y>=96)
        self.assertEqual(self.plan()['tool'],'ChannelExtraction')
    def test_only_local_dominance(self):
        self.img[:96,:96,0]=.2+(self.img[:96,:96,0]-.2)*4
        self.assertIn('circoscritto',self.plan()['title'])
    def test_gradient(self):
        self.img+=np.linspace(0,.15,256)[None,:,None]
        self.m['fase']='Lineare'
        self.assertEqual(self.plan('gradiente')['tool'],'GradientCorrection')
        self.m['fase']='Stretch applicato'
        self.assertNotEqual(self.plan('gradiente')['tool'],'GradientCorrection')
    def test_preferences(self):
        self.m['fase']='Stretch applicato'
        for goal,tool in [('colore','CurvesTransformation'),('strutture','LocalHistogramEqualization'),('stelle','StarXTerminator')]:
            self.assertEqual(self.plan(goal)['tool'],tool)
        self.m['fase']='Lineare'
        self.assertEqual(self.plan('nitidezza')['tool'],'BlurXTerminator')
    def test_clipping(self):
        self.assertEqual(self.plan('grana',{'saturi':50,'neri':0})['tool'],'HistogramTransformation')
    def test_loss(self):
        result=self.plan(delta={'Fondo':{'G':-43},'Debole':{'G':-22}})
        self.assertIn('filamenti',result['title'])
    def test_phase(self):
        from coach import phase
        self.row.update(index=1,steps=[dict(id='ScreenTransferFunction',params={})])
        self.assertEqual(phase(self.m),'Fase incerta')
        self.row['steps'][0]=dict(id='HistogramTransformation',params={'H':[[0,.3,1,0,1]]})
        self.assertEqual(phase(self.m),'Stretch probabile')
    def test_delta_scope(self):
        from coach import can_compare,compare
        from copy import deepcopy
        new=deepcopy(self.m)
        new['sessionState']['rows'][0].update(index=1,steps=[dict(id='HistogramTransformation',params={})])
        self.assertTrue(can_compare(self.m,new))
        new['sessionState']['rows'][0]['steps'][0]['id']='DynamicCrop'
        self.assertFalse(can_compare(self.m,new))
        a=measure(self.img,self.box)
        b=measure(self.img*.5,self.box)
        self.assertAlmostEqual(compare(a,b)['Fondo']['R'],-50,delta=.1)
        b['regioni']['Debole']['xywh']=[2,2,64,64]
        self.assertFalse(compare(a,b))
    def test_codex_context(self):
        self.m.update(width=256,height=256,channels=3,fase='Lineare')
        self.m['tools']['PRIVATE']=True
        obj=payload(self.m,{},'Che faccio ora?',{'saturi':2})
        self.assertNotIn('PRIVATE',str(obj))
        self.assertIn('GradientCorrection',obj['strumenti'])
        self.assertEqual(obj['fase'],'Lineare')
        self.assertEqual(obj['confronto']['saturi'],2)
