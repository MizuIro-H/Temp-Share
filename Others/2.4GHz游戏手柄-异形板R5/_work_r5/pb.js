const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const cs=await eda.pcb_PrimitiveComponent.getAll(); const r={};
for(const c of cs){const d=c.getState_Designator(); if(!['BT1','H7','SW38'].includes(d))continue;
 const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 r[d]=[]; for(const p of ps){const b=await eda.pcb_Primitive.getPrimitivesBBox([p.getState_PrimitiveId()]); r[d].push([p.getState_PadNumber(),p.getState_Rotation(),b&&[b.minX,b.minY,b.maxX,b.maxY].map(Math.round)]);}}
return JSON.stringify(r);
