const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t);
const r={};
try{const polygon = eda.pcb_MathPolygon.createPolygon(['R', 0, 0, 500, 300, 0, 0]);
const p=await eda.pcb_PrimitivePour.create('GND', 1, polygon, 'solid', false, 'T', 5, 10, false); r.a=p.getState_PrimitiveId(); r.m=Object.getOwnPropertyNames(Object.getPrototypeOf(p)).filter(x=>!x.startsWith('getState')&&!x.startsWith('setState')); await eda.pcb_PrimitivePour.delete([r.a]);}catch(e){r.e=String(e)}
r.cur=await eda.dmt_EditorControl.getCurrentDocumentInfo?.();
return JSON.stringify(r);
