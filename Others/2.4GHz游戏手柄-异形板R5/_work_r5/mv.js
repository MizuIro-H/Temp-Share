const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const M={H7:{y:1700},SW38:{x:1700,y:1723,rotation:103.4},R31:{x:1520,y:1680,rotation:90}};
const cs=await eda.pcb_PrimitiveComponent.getAll(); const r={};
for(const c of cs){const d=c.getState_Designator(); if(!M[d])continue;
 await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(),M[d]);
 const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 r[d]=[]; for(const p of ps){const b=await eda.pcb_Primitive.getPrimitivesBBox([p.getState_PrimitiveId()]); r[d].push([p.getState_PadNumber(),b&&[b.minX,b.minY,b.maxX,b.maxY].map(Math.round)]);}}
return JSON.stringify(r);
