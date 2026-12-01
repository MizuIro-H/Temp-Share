const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const r=await eda.pcb_Document.getPrimitivesInRegion(-200,2600,200,2420);
return JSON.stringify((r||[]).map(p=>{try{return [p.getState_PrimitiveType(),p.getState_PrimitiveId(),p.getState_Layer?.(),JSON.stringify(p.getState_ComplexPolygon?.()??p.getState_Polygon?.()??'').slice(0,200)]}catch(e){return String(e)}}));
