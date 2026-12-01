const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const d=await eda.pcb_Drc.check(true,false,true);
const out={};
(function w(n,p){ if(Array.isArray(n)) return n.forEach(x=>w(x,p)); if(n&&n.list) return w(n.list,(p?p+'/':'')+n.name);
 if(n&&n.errorType){(out[p]=out[p]||[]).push((n.obj1?.suffix||'')+' | '+(n.obj2?.suffix||'')+' '+(n.explanation?.param?.minDistance??''));}})(d,'');
const r={}; for(const k in out){const u=[...new Set(out[k])]; r[k]={n:out[k].length,ex:u.slice(0,40)};}
return JSON.stringify(r);
