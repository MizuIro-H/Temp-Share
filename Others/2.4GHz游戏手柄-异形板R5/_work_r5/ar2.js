const t=await eda.dmt_EditorControl.openDocument('48cc1fbec43cb499');await eda.dmt_EditorControl.activateDocument(t);
await eda.pcb_PrimitivePour.delete(['5756f8c84ad9a2ae','ca9e2e1b7f69dd3c']);
await eda.pcb_PrimitiveLine.delete(['4bf38892accd8808','b11bc7ee9dff54d8','e71165323011616d','bd76d85dfb333006']);
await eda.pcb_Document.save();
const j=await eda.pcb_Document.startAutoRouting({RoutingNets:['USB_VBUS','RIGHT5'],existingPrimitiveMode:'keep',optimization:1});
return JSON.stringify(j);
