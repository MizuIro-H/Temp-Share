const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const r=await eda.pcb_Document.startAutoRouting({ignoreNets:['GND'],routingCorner:0,isKeep:true});
await new Promise(z=>setTimeout(z,5000));
return JSON.stringify({r,st:await eda.pcb_Document.getAutoJobStatus()});
