const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t);
const poly=eda.pcb_MathPolygon.createPolygon([0,0,'L',500,0,500,500,0,500]);
const res={};
const tries={l1s:['GND',1,poly,'solid',false,'G',0,10,false],nonet:['',1,poly],strL:['GND','TOP',poly],arr:['GND',1,[0,0,'L',500,0,500,500,0,500]],cp:['GND',1,eda.pcb_MathPolygon.createComplexPolygon([0,0,'L',500,0,500,500,0,500])]};
for(const [k,a] of Object.entries(tries)){try{const p=await eda.pcb_PrimitivePour.create(...a);res[k]=p?p.getState_PrimitiveId():null;}catch(e){res[k]=String(e).slice(0,30)}}
res.methods=Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitivePour));
res.fill=Object.getPrototypeOf(eda.pcb_PrimitiveFill).create.toString().slice(0,150);
return JSON.stringify(res);
