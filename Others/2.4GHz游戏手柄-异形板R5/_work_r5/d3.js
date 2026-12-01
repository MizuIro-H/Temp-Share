const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const d=await eda.pcb_Drc.check(true,false,true); const out=[];
(function w(n,p){ if(Array.isArray(n)) return n.forEach(x=>w(x,p)); if(n&&n.list) return w(n.list,(p?p+'/':'')+n.name);
 if(n&&n.errorType&&/Slot|Outline|RIGHT5/.test(p)) out.push({p,n:JSON.stringify(n).slice(0,700)});})(d,'');
return JSON.stringify(out);
