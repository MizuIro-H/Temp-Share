const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,30000);
const cs=await eda.pcb_PrimitiveComponent.getAll(); const r=[];
for(const c of cs){let bb=null;try{bb=await eda.pcb_Primitive.getPrimitivesBBox([c.getState_PrimitiveId()])}catch(e){}
r.push([c.getState_Designator(),c.getState_Layer(),+c.getState_X().toFixed(0),+c.getState_Y().toFixed(0),c.getState_Rotation(),bb?[bb.minX,bb.minY,bb.maxX,bb.maxY].map(v=>Math.round(v)):null]);}
const ks=Object.keys(eda).filter(k=>/route|drc|pcb_/i.test(k));
return JSON.stringify({r,ks});
