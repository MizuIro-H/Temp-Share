const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const d=await eda.pcb_Drc.check(true,false,true); const c={}; const ex=[];
(function w(n,p){ if(Array.isArray(n)) return n.forEach(x=>w(x,p)); if(n&&n.list) return w(n.list,(p?p+'/':'')+n.name);
 if(n&&n.errorType){c[p]=(c[p]||0)+1; if(!/GND/.test(JSON.stringify(n))&&ex.length<15) ex.push(p+' '+JSON.stringify(n).slice(0,400));}})(d,'');
const r=await eda.pcb_Document.getRatlines(); const nets={}; const rr=Array.isArray(r)?r:Object.values(r||{}); for(const x of rr){const n=x?.net??x?.getState_Net?.()??"?"; nets[n]=(nets[n]||0)+1;} const rk=JSON.stringify(r).slice(0,300);
return JSON.stringify({c,nets,ex,rk});
