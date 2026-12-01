const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const comps=await eda.pcb_PrimitiveComponent.getAll();
const lines=await eda.pcb_PrimitiveLine.getAll(); const vias=await eda.pcb_PrimitiveVia.getAll();
let rat=null; try{rat=await eda.pcb_Document.getRatlines?.()}catch(e){rat=String(e)}
let drc=null; try{drc=await eda.pcb_Drc.check(true,false,true)}catch(e){drc=String(e)}
const s=JSON.stringify(drc);
return JSON.stringify({nc:comps.length,nl:lines.length,nv:vias.length,rat:Array.isArray(rat)?rat.length:rat,drcLen:s.length,drc:s.slice(0,3000)});
