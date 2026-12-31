#engine v8
#feature-id GIGAAdvisor : NAAMAH Systems > GIGA Advisor
#feature-icon Advisor.svg
#feature-info Consulenza locale in sola lettura
#include <pjsr/StdButton.jsh>
#include <pjsr/StdIcon.jsh>
#include "Session.jsh"
(function(){
"use strict";
const dir=File.extractDrive(#__FILE__)+File.extractDirectory(#__FILE__)+"/";
const root=File.homeDirectory+"/AppData/Local/GIGA-Advisor";
if(!File.directoryExists(root)) File.createDirectory(root);
const pid=CoreApplication.pid, instance=CoreApplication.instance, session=root+"/"+instance+"-"+pid;
if(!File.directoryExists(session)) File.createDirectory(session);
const views=ImageWindow.windows.map(w=>w.mainView);
const active=ImageWindow.activeWindow;
function warn(s){new MessageBox(s,"GIGA Advisor",StdIcon_Warning,StdButton_Ok).execute();}
if(!views.length){warn("Apri una copia e seleziona la vista da analizzare.");return;}
const current=active.isNull?views[0]:active.currentView;
const pinFile=session+"/pin.txt";
const saved=File.exists(pinFile)?File.readLines(pinFile)[0].replace(/^-$/,""):"";
const d=new Dialog;
d.windowTitle="GIGA Advisor   |   NAAMAH Systems";
const title=new Label(d);
title.text="PI #"+instance+"    •    Attiva: "+current.fullId+"    •    Sola lettura";
const main=new ComboBox(d), sub=new ComboBox(d), pin=new CheckBox(d);
views.forEach(v=>main.addItem(v.id));
pin.text="Fissa questa vista per i prossimi aggiornamenti";
pin.checked=!!saved;
let candidates;
function select(i,id){
   candidates=[views[i]].concat(views[i].window.previews);
   sub.clear();
   candidates.forEach((v,j)=>sub.addItem(j?"Preview   "+v.id:"Campo intero"));
   sub.currentItem=Math.max(0,candidates.findIndex(v=>v.fullId===id));
}
const wanted=saved||current.fullId;
let index=views.findIndex(v=>v.id===wanted.split("->")[0]);
if(index<0) index=Math.max(0,views.findIndex(v=>v.window.mainView.id===current.window.mainView.id));
main.currentItem=index; select(index,wanted);
if(saved && candidates[sub.currentItem].fullId!==saved){
   pin.checked=false; title.text+="\nVista fissata assente. Seleziona di nuovo.";
}
main.onItemSelected=i=>select(i,"");
const go=new PushButton(d), cancel=new PushButton(d);
go.text="Analizza"; go.defaultButton=true; go.onClick=()=>d.ok();
cancel.text="Annulla";cancel.onClick=()=>d.cancel();
d.sizer=new VerticalSizer;d.sizer.margin=16;d.sizer.spacing=9;
[title,main,sub,pin,go,cancel].forEach(c=>d.sizer.add(c));
d.setMinWidth(420);d.adjustToContents();
if(!d.execute())return;
const v=candidates[sub.currentItem];
const stamp=Date.now(), job=session+"/"+stamp;
const raw=job+"/pixels.raw";
try{
   const py=root+"/runtime/Scripts/pythonw.exe";
   if(!File.exists(py))throw Error("Esegui setup.ps1 con PowerShell nella cartella "+dir);
   gaSnapshot(v,current,job);
   File.writeTextFile(pinFile,pin.checked?v.fullId:"-");
   if(!ExternalProcess.startDetached(py,["-B",dir+"advisor.py",job]))throw Error("Avvio Python fallito");
}catch(e){if(File.exists(raw))File.remove(raw);warn(String(e));}
})();
