let st=await eda.pcb_Document.getAutoJobStatus("autoroute-2"); let log; try{log=await eda.pcb_Document.getAutoJobLog("autoroute-2")}catch(e){log=String(e)}
return JSON.stringify({st,log:JSON.stringify(log).slice(-600)});
