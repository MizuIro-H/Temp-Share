const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
const n={l:(await eda.pcb_PrimitiveLine.getAll()).length,v:(await eda.pcb_PrimitiveVia.getAll()).length};
const f=await eda.pcb_ManufactureData.getDsnFile();
return JSON.stringify({n,d:await f.text()});
