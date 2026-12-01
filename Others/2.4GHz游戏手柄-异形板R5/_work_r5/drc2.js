const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const d=await eda.pcb_Drc.check(true,false,true); const out=[];
(function w(n,p){ if(Array.isArray(n)) return n.forEach(x=>w(x,p)); if(n&&n.list) return w(n.list,(p?p+'/':'')+n.name);
 if(n&&n.errorType&&!/^Connection/.test(p)) out.push(p+': '+(n.obj1?.suffix||'')+' | '+(n.obj2?.suffix||''));})(d,'');
const cs=await eda.pcb_PrimitiveComponent.getAll(); let bb;
for(const c of cs) if(c.getState_Designator()=='SW38') {const b=await eda.pcb_Primitive.getPrimitivesBBox([c.getState_PrimitiveId()]); bb=[b.minX,b.minY,b.maxX,b.maxY].map(Math.round);}
return JSON.stringify({out,bb});
