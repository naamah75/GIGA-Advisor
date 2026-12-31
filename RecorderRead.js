#engine v8
#include "Session.jsh"
(function(){
   const pid=String(CoreApplication.pid),slot=CoreApplication.instance;
   const dir=File.homeDirectory+"/AppData/Local/GIGA-Advisor/"+slot+"-"+pid+"/";
   const path=dir+"request.json";
   if(!File.exists(path))return;
   const q=JSON.parse(File.readTextFile(path));
   if(q.pid!==pid||q.slot!==slot||!/^\d{18}$/.test(q.id)||Date.now()>q.until)return;
   const job=dir+q.id;
   if(!File.directoryExists(job)||File.exists(job+"/done.json"))return;
   let result={id:q.id,pid,slot};
   try{
      const views=[];
      for(const w of ImageWindow.windows)views.push(w.mainView,...w.previews);
      const v=views.find(view=>view.uniqueId===q.target);
      if(!v)result.closed=true;
      else if(q.pixels){
         gaSnapshot(v,ImageWindow.activeWindow.isNull?v:ImageWindow.activeWindow.currentView,job);
      }else result.state=gaState(v,!q.selectedOnly);
   }catch(e){result.error="Lettura PJSR non riuscita";}
   File.writeTextFile(job+"/done.tmp",JSON.stringify(result));
   File.move(job+"/done.tmp",job+"/done.json");
})();
