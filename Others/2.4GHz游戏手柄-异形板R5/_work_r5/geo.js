const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const L=(await eda.pcb_PrimitiveLine.getAll()).map(l=>[l.getState_PrimitiveId(),l.getState_Net(),l.getState_Layer(),l.getState_StartX(),l.getState_StartY(),l.getState_EndX(),l.getState_EndY(),l.getState_LineWidth()]);
const V=(await eda.pcb_PrimitiveVia.getAll()).map(v=>[v.getState_PrimitiveId(),v.getState_Net(),v.getState_X(),v.getState_Y(),v.getState_Diameter()]);
const P=[];
for(const c of await eda.pcb_PrimitiveComponent.getAll()){const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())||[];
 for(const p of ps) P.push([c.getState_Designator()+'_'+p.getState_PadNumber(),p.getState_Net(),p.getState_Layer(),p.getState_X(),p.getState_Y(),p.getState_Rotation(),p.getState_Pad(),p.getState_Hole()]);}
return JSON.stringify({L,V,P});
