const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId('8c0ee25a5730548e');
const o=ps.map(p=>({id:p.getState_PrimitiveId(),n:p.getState_PadNumber(),net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y(),r:p.getState_Rotation(),pad:p.getState_Pad(),hole:p.getState_Hole(),layer:p.getState_Layer()}));
const lines=(await eda.pcb_PrimitiveLine.getAll()).filter(l=>l.getState_Net()=='USB_VBUS').map(l=>[l.getState_PrimitiveId(),l.getState_Layer(),l.getState_StartX(),l.getState_StartY(),l.getState_EndX(),l.getState_EndY(),l.getState_LineWidth()]);
const vias=(await eda.pcb_PrimitiveVia.getAll()).filter(l=>l.getState_Net()=='USB_VBUS').map(v=>[v.getState_X(),v.getState_Y(),v.getState_Diameter(),v.getState_HoleDiameter()]);
return JSON.stringify({o,lines,vias});
