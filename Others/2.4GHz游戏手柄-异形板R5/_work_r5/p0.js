const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');
await eda.dmt_EditorControl.activateDocument(t);
const s=await eda.pcb_Document.save();
const P=Object.getPrototypeOf(eda.pcb_PrimitivePour);
const pp=Object.getPrototypeOf(eda.pcb_MathPolygon);
return JSON.stringify({s,c:P.create.toString().slice(0,900),mp:Object.getOwnPropertyNames(pp),lines:(await eda.pcb_PrimitiveLine.getAll()).length,vias:(await eda.pcb_PrimitiveVia.getAll()).length});
