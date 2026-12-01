const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const cs=await eda.pcb_PrimitiveComponent.getAll(); const r={};
for(const c of cs){const d=c.getState_Designator(); if(!['BT1','H7','SW38','SW26','SW27','SW32','SW33','Q2','R42','LED3','U20'].includes(d))continue;
 const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 r[d]=ps.map(p=>[p.getState_PadNumber(),Math.round(p.getState_X()),Math.round(p.getState_Y()),p.getState_Layer(),JSON.stringify(p.getState_Pad()).slice(0,60),p.getState_Hole()?JSON.stringify(p.getState_Hole()).slice(0,40):'']);}
return JSON.stringify(r);
