const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const r=await eda.pcb_Document.getRatlines();
return JSON.stringify(r).slice(0,3000);
