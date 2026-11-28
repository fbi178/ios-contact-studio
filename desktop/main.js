// main.js —— Electron 主进程
// 职责：内置 Python 后端随窗口启动，界面通过本地 HTTP 访问
const { app, BrowserWindow, ipcMain, shell, dialog, Menu } = require('electron');
const path = require('path');
const fs = require('fs');
const http = require('http');
const { spawn } = require('child_process');

const PORT = 8731;
const HOST = '127.0.0.1';
const DEV_URL = process.env.DSH_DEV_URL || '';

let mainWindow = null;
let backendProc = null;

/* ---------------- 后端进程 ---------------- */

const LOG_FILE = (() => {
  try {
    const base = app.getPath('userData');
    fs.mkdirSync(base, { recursive: true });
    return path.join(base, 'backend.log');
  } catch (_) {
    return path.join(require('os').tmpdir(), 'contact-studio-backend.log');
  }
})();

function flog(line) {
  const s = `[${new Date().toISOString()}] ${line}\n`;
  try { fs.appendFileSync(LOG_FILE, s); } catch (_) {}
  console.log(line);
}

function backendRoot() {
  // 打包后：resources/backend（extraResources）
  // 开发时：<repo>/backend
  const packaged = path.join(process.resourcesPath || '', 'backend');
  if (process.resourcesPath && fs.existsSync(path.join(packaged, 'run.py'))) return packaged;
  const dev = path.join(__dirname, '..', 'backend');
  if (fs.existsSync(path.join(dev, 'run.py'))) return dev;
  return packaged;
}

function pythonCandidates() {
  const list = [];
  const push = (p) => {
    if (p && fs.existsSync(p)) list.push({ cmd: p, args: [] });
  };
  push(path.join(process.resourcesPath || '', 'runtime', 'python.exe'));
  push(path.join(__dirname, '..', 'runtime', 'python.exe'));
  list.push({ cmd: 'python', args: [] });
  list.push({ cmd: 'py', args: ['-3'] });
  return list;
}

function waitForBackend(timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve, reject) => {
    const tick = () => {
      const req = http.get({ host: HOST, port: PORT, path: '/api/health', timeout: 1500 }, res => {
        res.resume();
        if (res.statusCode === 200) return resolve(true);
        retry();
      });
      req.on('error', retry);
      req.on('timeout', () => { req.destroy(); retry(); });
    };
    const retry = () => {
      if (Date.now() > deadline) return reject(new Error('后端启动超时'));
      setTimeout(tick, 400);
    };
    tick();
  });
}

async function startBackend() {
  const root = backendRoot();
  const runner = path.join(root, 'run.py');
  flog(`后端根目录: ${root}`);
  if (!fs.existsSync(runner)) {
    throw new Error(`后端入口不存在: ${runner}`);
  }
  const env = {
    ...process.env,
    DSH_PORT: String(PORT),
    PYTHONIOENCODING: 'utf-8',
    PYTHONUTF8: '1',
    PYTHONDONTWRITEBYTECODE: '1',
    PYTHONPATH: root,
  };

  let lastErr = null;
  for (const { cmd, args } of pythonCandidates()) {
    try {
      flog(`尝试解释器: ${cmd}`);
      const proc = spawn(cmd, [...args, runner], {
        cwd: root,
        env,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
      let earlyFail = null;
      proc.on('error', e => { earlyFail = e; });
      proc.stdout.setEncoding('utf8');
      proc.stderr.setEncoding('utf8');
      proc.stdout.on('data', d => flog('[out] ' + d.trimEnd()));
      proc.stderr.on('data', d => flog('[err] ' + d.trimEnd()));

      // 给进程一点时间暴露启动失败（如找不到解释器）
      await new Promise(r => setTimeout(r, 800));
      if (earlyFail) { lastErr = earlyFail; flog('解释器启动失败: ' + earlyFail.message); continue; }

      backendProc = proc;
      await waitForBackend();
      flog('后端就绪，解释器: ' + cmd);
      return;
    } catch (e) {
      lastErr = e;
      flog('启动失败: ' + e.message);
      if (backendProc) {
        try { backendProc.kill(); } catch (_) {}
        backendProc = null;
      }
    }
  }
  throw lastErr || new Error('无法启动后端');
}

function stopBackend() {
  if (!backendProc) return;
  try {
    if (process.platform === 'win32') {
      spawn('taskkill', ['/pid', String(backendProc.pid), '/f', '/t'], { windowsHide: true });
    } else {
      backendProc.kill('SIGTERM');
    }
  } catch (e) {
    try { backendProc.kill(); } catch (_) {}
  }
  backendProc = null;
}

/* ---------------- 窗口 ---------------- */

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1320,
    height: 880,
    minWidth: 1060,
    minHeight: 680,
    backgroundColor: '#0e1116',
    show: false,
    autoHideMenuBar: true,
    title: 'iOS 通讯录工坊',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  const url = DEV_URL || `http://${HOST}:${PORT}/`;
  mainWindow.loadURL(url);

  mainWindow.once('ready-to-show', () => mainWindow.show());

  // 外链走系统浏览器
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http://' + HOST) || url.startsWith('file:')) return { action: 'allow' };
    shell.openExternal(url);
    return { action: 'deny' };
  });

  mainWindow.on('closed', () => { mainWindow = null; });

  if (process.env.DSH_DEVTOOLS === '1') {
    mainWindow.webContents.openDevTools({ mode: 'detach' });
  }
}

/* ---------------- IPC ---------------- */

ipcMain.handle('dsh:openPath', async (_e, p) => {
  if (!p || typeof p !== 'string') return false;
  if (!fs.existsSync(p)) return false;
  const dir = path.dirname(p);
  shell.showItemInFolder(p);
  return true;
});

ipcMain.handle('dsh:pickVcf', async () => {
  const r = await dialog.showOpenDialog(mainWindow, {
    title: '选择 vCard 文件',
    filters: [{ name: 'vCard', extensions: ['vcf'] }],
    properties: ['openFile'],
  });
  return r.canceled ? null : r.filePaths[0];
});

ipcMain.handle('dsh:backendPort', () => PORT);

/* ---------------- 生命周期 ---------------- */

// 不用 requestSingleInstanceLock：打包后重命名的主程序在部分环境下
// 会拿不到锁而静默退出（退出码 0、无任何输出）。改用端口探测防重复启动。
function anotherInstanceRunning() {
  return new Promise(resolve => {
    const req = http.get({ host: HOST, port: PORT, path: '/api/health', timeout: 1200 }, res => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => { req.destroy(); resolve(false); });
  });
}

app.on('second-instance', () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  }
});

app.whenReady().then(async () => {
  Menu.setApplicationMenu(null);

  if (await anotherInstanceRunning()) {
    flog('检测到已在运行的实例，切换到该窗口');
    dialog.showMessageBox({
      type: 'info',
      title: '已在运行',
      message: 'iOS 通讯录工坊已在运行。',
      detail: '请查看已有的窗口。',
      buttons: ['好'],
    }).finally(() => app.quit());
    return;
  }

  try {
    await startBackend();
  } catch (e) {
    flog('致命错误: ' + e.message);
    dialog.showErrorBox(
      '后端启动失败',
      `无法启动 Python 后端。\n\n${e.message}\n\n日志: ${LOG_FILE}`
    );
    app.quit();
    return;
  }
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  stopBackend();
  if (process.platform !== 'darwin') app.quit();
});

app.on('before-quit', () => stopBackend());
process.on('exit', () => stopBackend());

process.on('uncaughtException', e => {
  flog('uncaughtException: ' + (e && e.stack || e));
});
