let t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);await eda.dmt_EditorControl.waitForDocumentReady?.(t,30000);
const cs=await eda.pcb_PrimitiveComponent.getAll();
const u=cs.find(c=>c.getState_Designator()==='U1');
const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(u.getState_PrimitiveId());
const r=await eda.pcb_Document.getRatlines();
return JSON.stringify({rat:(r.items||[]).filter(i=>i.net!='GND').map(i=>[i.net,i.start,i.end]),x:u.getState_X(),y:u.getState_Y(),rot:u.getState_Rotation(),pins:ps.map(p=>[p.getState_PinNumber?.()??p.getState_PadNumber?.(),p.getState_Net(),Math.round(p.getState_X()),Math.round(p.getState_Y())])});
