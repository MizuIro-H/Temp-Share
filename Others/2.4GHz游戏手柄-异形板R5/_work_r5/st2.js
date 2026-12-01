let st=await eda.pcb_Document.getAutoJobStatus("autoroute-1"); let log; try{log=await eda.pcb_Document.getAutoJobLog("autoroute-1")}catch(e){log=String(e)}
return JSON.stringify({st,log:JSON.stringify(log).slice(-600)});
