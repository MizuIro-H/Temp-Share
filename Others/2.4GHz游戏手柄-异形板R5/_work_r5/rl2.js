let t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.closeDocument(t);
t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);await eda.dmt_EditorControl.waitForDocumentReady?.(t,30000);
const r=await eda.pcb_Document.getRatlines();
return JSON.stringify({n:(await eda.pcb_PrimitiveLine.getAll()).length,rat:(r.items||[]).map(i=>[i.net,i.startId,i.endId,i.start,i.end])});
