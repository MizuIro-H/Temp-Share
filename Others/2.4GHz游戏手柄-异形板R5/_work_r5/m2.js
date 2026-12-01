const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const P=Object.getPrototypeOf(eda.pcb_Document);
const s=await eda.pcb_Document.save();
let cfg; try{cfg=await eda.pcb_Document.getAutoRoutingUserConfig()}catch(e){cfg=String(e)}
return JSON.stringify({save:s,cfg,sa:P.startAutoRouting.toString().slice(0,1500),st:P.getAutoJobStatus.toString().slice(0,400)});
