const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const o=(await eda.pcb_PrimitivePolyline.getAll()).filter(p=>p.getState_Layer()==11).map(p=>p.getState_Polygon());
const r=await eda.pcb_Drc.getCurrentRuleConfiguration?.();
return JSON.stringify({o,r:JSON.stringify(r).slice(0,1500)});
