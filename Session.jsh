// Read-only bridge. Never execute, eval or store the generated process source.
function gaOptional(fn,fallback=null){try{return fn() ?? fallback;}catch(e){return fallback;}}
function gaStep(container,i){
   const item={id:"?",params:{},mask:gaOptional(()=>container.maskId(i),""),
      inverted:gaOptional(()=>container.maskInverted(i)),enabled:gaOptional(()=>container.enabled(i))};
   try{
      const p=container[i];
      item.id=p.processId();
      const src=p.toSource();
      const t=src.match(/Start time:\s*([\dT:.Z-]+)/), duration=src.match(/Execution time:\s*([\d.]+\s*(?:ms|s|us|min))\b/);
      if(t)item.time=t[1];
      if(duration)item.duration=duration[1];
      let omitted=0;
      const lines=src.matchAll(/^P\.(\w+)\s*=\s*(.+?);\s*$/gm);
      for(const match of lines){
         const k=match[1], val=match[2];
         if(/path|directory|password|token|key|latitude|longitude|location|credential|secret|account|url|observer|script|file/i.test(k)
            || Object.keys(item.params).length>=128 || val.length>4096){omitted++;continue;}
         if(/^(?:true|false|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)$/i.test(val)){
            const x=gaOptional(()=>JSON.parse(val));
            if(x!==null)item.params[k]=x;
         }else if(/^\w+\.\w+$/.test(val))item.params[k]=val;
         else if(item.id==="PixelMath" && /^(expression[123]?|symbols)$/.test(k)){
            const expression=gaOptional(()=>JSON.parse(val));
            if(expression && !/["'\\]|:\/\/|[a-z]:\/|secret|password|token/i.test(expression))
               item.params[k]=expression;
            else if(val!=='""')omitted++;
         }else if(val!=='""')omitted++;
      }
      const tables={HistogramTransformation:["H"],CurvesTransformation:["R","G","B","K","A","L","a","b","c","H","S"]};
      for(const k of (tables[item.id]||[])){
         const rows=gaOptional(()=>p[k]);
         if(Array.isArray(rows)&&rows.length<=256&&rows.every(r=>Array.isArray(r)&&r.every(Number.isFinite)))
            item.params[k]=rows;
      }
      if(omitted||(src.includes("= [")&&item.id!=="HistogramTransformation"))item.partial=true;
   }catch(e){item.partial=true;}
   return item;
}

function gaHistory(v){
   const row={uid:v.uniqueId,name:v.fullId,index:v.historyIndex,steps:[],preview:v.isPreview,
      mask:gaOptional(()=>v.window.mask.isNull?null:[v.window.mask.mainView.id,v.window.maskEnabled,v.window.maskInverted])};
   try{
      const c=v.processing;
      for(let i=0;i<c.length;i++)row.steps.push(gaStep(c,i));
      if(row.index>c.length)row.incomplete=true;
   }catch(e){row.incomplete=true;}
   return row;
}

function gaState(v,all){
   const rows=[], parent=v.window.mainView;
   for(const w of ImageWindow.windows){
      if(all||w.mainView.uniqueId===parent.uniqueId)rows.push(gaHistory(w.mainView));
   }
   if(v.isPreview)rows.push(gaHistory(v));
   return {when:Date.now(),target:v.uniqueId,parent:parent.uniqueId,rows};
}


function gaTools(){
   return {
      NoiseXTerminator:typeof NoiseXTerminator==="function",
      BlurXTerminator:typeof BlurXTerminator==="function",
      StarXTerminator:typeof StarXTerminator==="function",
      PixelMath:typeof PixelMath==="function",
      Convolution:typeof Convolution==="function",
      HistogramTransformation:typeof HistogramTransformation==="function",
      CurvesTransformation:typeof CurvesTransformation==="function",
      ScreenTransferFunction:typeof ScreenTransferFunction==="function",
      LocalHistogramEqualization:typeof LocalHistogramEqualization==="function",
      GradientCorrection:typeof GradientCorrection==="function",
      DynamicBackgroundExtraction:typeof DynamicBackgroundExtraction==="function",
      ChannelExtraction:typeof ChannelExtraction==="function",
      ChannelCombination:typeof ChannelCombination==="function",
      RangeSelection:typeof RangeSelection==="function",
      StarMask:typeof StarMask==="function",
      MultiscaleLinearTransform:typeof MultiscaleLinearTransform==="function",
      ColorSaturation:typeof ColorSaturation==="function",
      HDRMultiscaleTransform:typeof HDRMultiscaleTransform==="function",
      SCNR:typeof SCNR==="function",
      SpectrophotometricColorCalibration:typeof SpectrophotometricColorCalibration==="function",
      GeneralizedHyperbolicStretch:typeof GeneralizedHyperbolicStretch==="function",
      MaskedStretch:typeof MaskedStretch==="function",
      ArcsinhStretch:typeof ArcsinhStretch==="function",
      Rescale:typeof Rescale==="function",
      LinearFit:typeof LinearFit==="function",
      ExponentialTransformation:typeof ExponentialTransformation==="function",
      UnsharpMask:typeof UnsharpMask==="function",
      Deconvolution:typeof Deconvolution==="function",
      DynamicCrop:typeof DynamicCrop==="function",
      AutomaticBackgroundExtractor:typeof AutomaticBackgroundExtractor==="function"
   };
}

function gaSnapshot(v,current,job){
   const w=v.window,a=v.image,parent=w.mainView,stamp=Date.now(),raw=job+"/pixels.raw";
   const pid=CoreApplication.pid,instance=CoreApplication.instance;
   const channels=a.isColor?3:1;
   const box=v.isPreview?w.previewRect(v):new Rect(0,0,a.width,a.height);
   const meta={instance,pid,stamp,exe:CoreApplication.filePath,sessionState:gaState(v,false),view:v.fullId,active:current.fullId,revision:v.historyIndex,
      parentRevision:parent.historyIndex,x:box.x0,y:box.y0,width:a.width,height:a.height,
      bits:a.bitsPerSample,real:a.isReal,channels,total:a.numberOfChannels,
      stf:v.stf,stfEnabled:gaOptional(()=>v.stfEnabled ?? null),
      mask:w.mask.isNull?null:[w.mask.mainView.id,w.maskEnabled,w.maskInverted],
      tools:gaTools(),
      properties:parent.properties.filter(k=>!/URL|Path|Location|Coordinates/i.test(k)),
      recipe:gaOptional(()=>parent.properties.includes("SHORGBAIP:Recipe")?String(parent.propertyValue("SHORGBAIP:Recipe")).slice(0,64000):null),
      keywords:{},history:[]};
   w.keywords.forEach(k=>{
      if(/^(FILTER|EXPTIME|GAIN|XBINNING|YBINNING|BITPIX|IMAGETYP)$/.test(k.name))meta.keywords[k.name]=String(k.value).slice(0,120);
      if(k.name==="HISTORY" && /PixelMath|SHORGB|stars|expression|Terminator/i.test(k.comment))meta.history.push(String(k.comment).slice(0,300));
   });
   if(!File.directoryExists(job))File.createDirectory(job);
   const f=new File;
   f.createForWriting(raw);
   try{
      for(let c=0;c<channels;c++)for(let y=0;y<a.height;y+=256){
         if(console.abortRequested || Date.now()-stamp>60000)throw Error("Acquisizione annullata o scaduta");
         const end=Math.min(a.height,y+256);
         const b=new Float64Array((end-y)*a.width);
         a.getSamples(b,new Rect(0,y,a.width,end),c);
         f.write(b);
      }
   }finally{f.close();}
   if(v.historyIndex!==meta.revision||parent.historyIndex!==meta.parentRevision)throw Error("Vista cambiata");
   meta.captureMs=Date.now()-stamp;
   File.writeTextFile(job+"/context.json",JSON.stringify(meta));
}
