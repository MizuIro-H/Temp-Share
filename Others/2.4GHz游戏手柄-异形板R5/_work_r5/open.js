const info=await eda.dmt_Project.getCurrentProjectInfo();
const pcbs=await eda.dmt_Pcb.getAllPcbsInfo().catch(e=>String(e));
return JSON.stringify({d:info.data,pcbs});
