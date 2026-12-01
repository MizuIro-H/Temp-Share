const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const M={H7:{x:-1590,y:1960},SW38:{x:1639,y:1990,rotation:103.4},R31:{x:1450,y:2250,rotation:90},LED1:{x:1550,y:1615},LED2:{x:1550,y:1709}};
const cs=await eda.pcb_PrimitiveComponent.getAll();
for(const c of cs){const d=c.getState_Designator(); if(M[d]) await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(),M[d]);}
await eda.pcb_PrimitivePad.modify('78a1096d9820b863',{x:1431});
const ps=await eda.pcb_PrimitivePad.getAll(); const pads=[];
for(const p of ps){const b=await eda.pcb_Primitive.getPrimitivesBBox([p.getState_PrimitiveId()]); pads.push([p.getState_PrimitiveId(),p.getState_Layer(),!!p.getState_Hole(),b.minX,b.minY,b.maxX,b.maxY]);}
const d=await eda.pcb_Drc.check(true,false,true); const out=[];
(function w(n,p){ if(Array.isArray(n)) return n.forEach(x=>w(x,p)); if(n&&n.list) return w(n.list,(p?p+'/':'')+n.name);
 if(n&&n.errorType&&!/^Connection/.test(p)) out.push(p+': '+(n.obj1?.suffix||'')+' | '+(n.obj2?.suffix||''));})(d,'');
return JSON.stringify({out,pads});
