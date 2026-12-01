const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t);
const poly=eda.pcb_MathPolygon.createPolygon([0,0,'L',100,0,100,100,0,100]);
const cp=eda.pcb_MathPolygon.createComplexPolygon(poly); const cp2=eda.pcb_MathPolygon.createComplexPolygon([poly]); const res={cp:!!cp,cp2:!!cp2}; 
for(const [k,args] of Object.entries({a:['GND',1,cp],d:['GND',1,cp2],e:['GND',1,poly.polygon],b:['GND',1,poly,'solid',true,'',1,10,false],c:['GND',1,poly,'solid',true]})){try{const p=await eda.pcb_PrimitivePour.create(...args);res[k]=p?p.getState_PrimitiveId():null; if(p) await eda.pcb_PrimitivePour.delete([p.getState_PrimitiveId()]);}catch(e){res[k]=String(e)}}
res.ps=JSON.stringify(poly).slice(0,200);
const ex=await eda.pcb_PrimitivePour.getAll(); res.ex=ex.length;
return JSON.stringify(res);
