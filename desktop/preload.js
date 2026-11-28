// preload.js —— 暴露受限桥接给前端
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('dshBridge', {
  openPath: (p) => ipcRenderer.invoke('dsh:openPath', p),
  pickVcf: () => ipcRenderer.invoke('dsh:pickVcf'),
  backendPort: () => ipcRenderer.invoke('dsh:backendPort'),
  isElectron: true,
});
