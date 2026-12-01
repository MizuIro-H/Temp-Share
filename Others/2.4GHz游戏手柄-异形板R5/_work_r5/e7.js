const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const ps=await eda.pcb_PrimitivePad.getAll(); 
return JSON.stringify(ps.map(p=>[p.getState_PrimitiveId(),p.getState_PadNumber(),Math.round(p.getState_X()),Math.round(p.getState_Y()),p.getState_Layer(),JSON.stringify(p.getState_Pad()),JSON.stringify(p.getState_Hole()),p.getState_Net()]));
