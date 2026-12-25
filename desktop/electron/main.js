/*
 * 金沙江流域特有鱼类保护智能知识库 · 桌面版主进程（Electron）
 * 职责：显示启动画面 → 启动内置 Python 后端（PyInstaller 打包的 JZwBackend.exe 或开发模式源码）→
 *       健康检查通过后打开主窗口加载前端 → 关闭窗口时结束后端进程。
 */
const { app, BrowserWindow, Menu, dialog } = require('electron');
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const net = require('net');

const APP_TITLE = '金沙江流域特有鱼类保护智能知识库';
const APP_ID = 'JZwDesk';
const isPackaged = app.isPackaged;
const projectRoot = path.resolve(__dirname, '..', '..');
const portableRoot = isPackaged ? path.dirname(process.execPath) : projectRoot;
const resourcesRoot = isPackaged ? path.join(process.resourcesPath, 'jzw') : projectRoot;

let mainWin = null;
let splashWin = null;
let backendProc = null;
let backendLog = null;
let logStream = null;
let quitting = false;
let backendPort = 0;

// --------------------------------------------------------------------------- 工具
function writableDir(dir) {
  try {
    fs.mkdirSync(dir, { recursive: true });
    fs.accessSync(dir, fs.constants.W_OK);
    return true;
  } catch {
    return false;
  }
}

function resolveDataDir() {
  if (process.env.JZW_DATA_DIR) return path.resolve(process.env.JZW_DATA_DIR);
  if (isPackaged) {
    const portable = path.join(portableRoot, 'data');
    if (writableDir(portable)) return portable;
    const fallback = path.join(process.env.LOCALAPPDATA || os.homedir(), APP_ID, 'data');
    fs.mkdirSync(fallback, { recursive: true });
    return fallback;
  }
  return path.join(projectRoot, 'data');
}

const dataDir = resolveDataDir();
try {
  fs.mkdirSync(path.join(dataDir, 'logs'), { recursive: true });
  logStream = fs.createWriteStream(path.join(dataDir, 'logs', 'desktop.log'), { flags: 'a', encoding: 'utf8' });
} catch {
  logStream = null;
}
app.setPath('userData', path.join(dataDir, 'electron'));

function log(...args) {
  const line = `[desktop] ${new Date().toISOString()} ${args.join(' ')}`;
  try {
    if (logStream) logStream.write(line + '\n');
  } catch {
    /* 忽略日志写失败 */
  }
  try {
    if (!isPackaged) console.log(line);
  } catch {
    /* 忽略 */
  }
}

function readEnvFile(file) {
  const out = {};
  try {
    const text = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '');
    for (const raw of text.split(/\r?\n/)) {
      const line = raw.trim();
      if (!line || line.startsWith('#') || !line.includes('=')) continue;
      const i = line.indexOf('=');
      const k = line.slice(0, i).trim();
      let v = line.slice(i + 1).trim();
      if (v.length >= 2 && v[0] === v[v.length - 1] && (v[0] === '"' || v[0] === "'")) v = v.slice(1, -1);
      if (k) out[k] = v;
    }
  } catch {
    /* 文件不存在 */
  }
  return out;
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const port = srv.address().port;
      srv.close(() => resolve(port));
    });
  });
}

function checkHealth(url) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: 1500 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitHealth(baseUrl, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (backendProc && backendProc.exitCode !== null) return false;
    if (await checkHealth(baseUrl + 'api/health')) return true;
    await new Promise((r) => setTimeout(r, 300));
  }
  return false;
}

// --------------------------------------------------------------------------- 后端进程
function resolveBackend(port) {
  const frozenExe = isPackaged ? path.join(resourcesRoot, 'backend', 'JZwBackend.exe') : null;
  if (frozenExe && fs.existsSync(frozenExe)) {
    return { cmd: frozenExe, args: ['--port', String(port)], cwd: path.dirname(frozenExe), kind: 'frozen' };
  }
  if (process.env.JZW_BACKEND_EXE && fs.existsSync(process.env.JZW_BACKEND_EXE)) {
    return {
      cmd: process.env.JZW_BACKEND_EXE,
      args: ['--port', String(port)],
      cwd: path.dirname(process.env.JZW_BACKEND_EXE),
      kind: 'frozen',
    };
  }
  const candidates = [
    path.join(projectRoot, '.venv', 'Scripts', 'python.exe'),
    path.join(projectRoot, '.venv', 'bin', 'python'),
    'python',
  ];
  const py = candidates.find((c) => c === 'python' || fs.existsSync(c)) || 'python';
  return {
    cmd: py,
    args: [path.join(projectRoot, 'desktop', 'backend_main.py'), '--port', String(port)],
    cwd: projectRoot,
    kind: 'source',
  };
}

function startBackend(port) {
  const target = resolveBackend(port);
  const childEnv = { ...process.env };
  delete childEnv.ELECTRON_RUN_AS_NODE;
  // 密钥/配置读取顺序：已有环境变量 > exe 同目录 .env > data/.env（.env 不打进安装包）
  for (const file of [path.join(portableRoot, '.env'), path.join(dataDir, '.env')]) {
    const kv = readEnvFile(file);
    for (const [k, v] of Object.entries(kv)) {
      if (!(k in childEnv) || !childEnv[k]) childEnv[k] = v;
    }
  }
  childEnv.DATA_DIR = dataDir;
  childEnv.JZW_PORT = String(port);
  childEnv.PYTHONUTF8 = '1';
  childEnv.PYTHONIOENCODING = 'utf-8';
  const modelDir = path.join(resourcesRoot, 'models', 'bge-small-zh-v1.5-onnx');
  const distDir = path.join(resourcesRoot, 'frontend', 'dist');
  const seedDir = path.join(resourcesRoot, 'seed');
  if (fs.existsSync(modelDir)) childEnv.EMBED_MODEL_DIR = modelDir;
  if (fs.existsSync(distDir)) childEnv.JZW_FRONTEND_DIST = distDir;
  if (fs.existsSync(seedDir)) childEnv.JZW_SEED_DIR = seedDir;

  log(`启动后端：kind=${target.kind} cmd=${target.cmd} port=${port} data=${dataDir}`);
  backendLog = path.join(dataDir, 'logs', 'backend.log');
  try {
    fs.appendFileSync(backendLog, `\n===== ${new Date().toISOString()} desktop spawn =====\n`);
  } catch {
    /* 忽略 */
  }
  backendProc = spawn(target.cmd, target.args, {
    cwd: target.cwd,
    env: childEnv,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  const pipe = (chunk) => {
    try {
      fs.appendFileSync(backendLog, chunk.toString());
    } catch {
      /* 忽略 */
    }
    if (!isPackaged) process.stdout.write(chunk);
  };
  if (backendProc.stdout) backendProc.stdout.on('data', pipe);
  if (backendProc.stderr) backendProc.stderr.on('data', pipe);
  backendProc.on('error', (err) => log('后端子进程启动失败：' + err.message));
  backendProc.on('exit', (code, signal) => {
    log(`后端进程退出：code=${code} signal=${signal} quitting=${quitting}`);
    if (!quitting && mainWin && !mainWin.isDestroyed()) {
      dialog.showErrorBox('知识库服务已停止', `内置后端进程意外退出（code=${code}）。\n请查看日志：${path.join(dataDir, 'logs', 'backend.log')}`);
    }
  });
}

function stopBackend() {
  if (!backendProc || backendProc.exitCode !== null) return;
  try {
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/PID', String(backendProc.pid), '/T', '/F'], { windowsHide: true });
    } else {
      backendProc.kill('SIGTERM');
    }
  } catch {
    try {
      backendProc.kill();
    } catch {
      /* 忽略 */
    }
  }
}

// --------------------------------------------------------------------------- 窗口
function iconPath() {
  const cands = [path.join(__dirname, 'icon.ico'), path.join(projectRoot, 'desktop', 'icon.ico'), path.join(resourcesRoot, 'icon.ico')];
  return cands.find((p) => fs.existsSync(p)) || undefined;
}

function errorHtml(errText) {
  const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const logFile = path.join(dataDir, 'logs', 'backend.log');
  return (
    '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>启动失败</title><style>' +
    'body{font-family:"Microsoft YaHei","PingFang SC",sans-serif;background:linear-gradient(135deg,rgb(4,37,9) 0%,rgb(9,66,23) 25%,rgb(22,95,57) 50%,rgb(81,143,92) 75%,rgb(188,213,172) 100%);background-attachment:fixed;color:#1f3310;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}' +
    '.card{max-width:600px;padding:32px 34px;border-radius:26px;background:rgba(248,250,240,.9);border:1px solid rgba(255,255,255,.85);box-shadow:0 18px 48px rgba(4,20,8,.28);line-height:1.8}' +
    'h1{font-size:19px;margin:0 0 10px}code{background:rgba(30,56,16,.08);padding:2px 6px;border-radius:6px;word-break:break-all}' +
    'pre{white-space:pre-wrap;word-break:break-all;font-size:12px;color:#8a3a34;background:rgba(252,232,230,.72);padding:10px 12px;border-radius:12px}' +
    '</style></head><body><div class="card"><h1>知识库服务启动失败</h1>' +
    `<p>请查看日志：<code>${esc(logFile)}</code></p>` +
    '<p>可关闭本窗口后重新打开；若仍失败，可改用网页版 <code>scripts\\start.bat</code>。</p>' +
    `<pre>${esc(errText)}</pre></div></body></html>`
  );
}

async function start() {
  Menu.setApplicationMenu(null);
  log(`桌面版启动：packaged=${isPackaged} resources=${resourcesRoot} portable=${portableRoot} data=${dataDir}`);

  splashWin = new BrowserWindow({
    width: 484,
    height: 372,
    frame: false,
    transparent: true,
    resizable: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    show: false,
    webPreferences: { sandbox: true, contextIsolation: true },
  });
  splashWin.loadFile(path.join(__dirname, 'splash.html'));
  splashWin.once('ready-to-show', () => splashWin && !splashWin.isDestroyed() && splashWin.show());

  backendPort = await getFreePort();
  const url = `http://127.0.0.1:${backendPort}/`;
  startBackend(backendPort);

  const ok = await waitHealth(url, 150000);
  if (!ok) {
    log('后端在 150 秒内未就绪，终止启动');
    if (splashWin && !splashWin.isDestroyed()) splashWin.destroy();
    splashWin = null;
    mainWin = new BrowserWindow({
      width: 720,
      height: 520,
      title: APP_TITLE,
      backgroundColor: '#0A3216',
      icon: iconPath(),
      webPreferences: { sandbox: true, contextIsolation: true },
    });
    await mainWin.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(errorHtml('内置后端未能在 150 秒内就绪，详见日志。')));
    return;
  }

  log(`后端就绪：${url}`);
  mainWin = new BrowserWindow({
    width: 1380,
    height: 900,
    minWidth: 1000,
    minHeight: 660,
    show: false,
    title: APP_TITLE,
    backgroundColor: '#0A3216',
    icon: iconPath(),
    autoHideMenuBar: true,
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false },
  });
  if (process.platform === 'win32') mainWin.setMenuBarVisibility(false);
  mainWin.once('ready-to-show', () => {
    if (splashWin && !splashWin.isDestroyed()) splashWin.destroy();
    splashWin = null;
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.show();
      mainWin.focus();
    }
  });
  mainWin.on('closed', () => {
    mainWin = null;
  });

  try {
    await mainWin.loadURL(url);
  } catch (err) {
    log('加载界面失败：' + err.message);
  }

  // 冒烟测试：设置 JZW_AUTOCLOSE 后核对页面加载结果并自动退出（正常使用不会触发）
  const auto = (process.env.JZW_AUTOCLOSE || '').trim();
  if (auto) {
    try {
      const title = await mainWin.webContents.executeJavaScript('document.title');
      const shell = await mainWin.webContents.executeJavaScript("!!document.querySelector('.app-shell')");
      const top = await mainWin.webContents.executeJavaScript(
        "document.querySelector('.chat-top')?.innerText?.slice(0, 60) || ''",
      );
      const check = JSON.stringify({ title, shell, top, url });
      log('DESKTOP_CHECK ' + check);
      if (!isPackaged) console.log('DESKTOP_CHECK ' + check);
    } catch (err) {
      log('DESKTOP_CHECK_ERR ' + err.message);
    }
    const secs = Math.max(0.5, parseFloat(auto) || 3);
    setTimeout(() => {
      quitting = true;
      app.quit();
    }, secs * 1000);
  }
}

// --------------------------------------------------------------------------- 生命周期
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWin) {
      if (mainWin.isMinimized()) mainWin.restore();
      mainWin.focus();
    }
  });

  app.whenReady().then(start).catch((err) => {
    log('启动异常：' + (err && err.stack ? err.stack : err));
    dialog.showErrorBox('启动失败', String(err));
    app.quit();
  });

  app.on('before-quit', () => {
    quitting = true;
    stopBackend();
  });
  app.on('window-all-closed', () => {
    quitting = true;
    stopBackend();
    app.quit();
  });
}
