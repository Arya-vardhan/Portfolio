import fs from 'fs';
import http from 'http';
import path from 'path';
import { spawn } from 'child_process';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');
const OUTPUT_PDF = path.join(ROOT_DIR, 'public', 'Arya_Vardhan_Gelli_Resume.pdf');
const OUTPUT_PDF_ROOT = path.join(ROOT_DIR, 'Arya_Vardhan_Gelli_Resume.pdf');

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.json': 'application/json',
};

function findBrowserExecutable() {
  const candidates = [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ];
  return candidates.find((p) => fs.existsSync(p));
}

function startStaticServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const reqPath = (req.url || '/').split('?')[0];
      let filePath = path.join(ROOT_DIR, reqPath === '/' ? 'index.html' : reqPath);

      if (!fs.existsSync(filePath) && fs.existsSync(path.join(ROOT_DIR, 'public', reqPath))) {
        filePath = path.join(ROOT_DIR, 'public', reqPath);
      }

      if (!filePath.startsWith(ROOT_DIR) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }

      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME_TYPES[ext] || 'application/octet-stream' });
      fs.createReadStream(filePath).pipe(res);
    });

    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, port });
    });
  });
}

function waitForDebugPort(port, timeoutMs = 10000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const poll = async () => {
      try {
        const res = await fetch(`http://127.0.0.1:${port}/json/list`);
        if (res.ok) {
          const targets = await res.json();
          const page = targets.find((t) => t.type === 'page');
          if (page?.webSocketDebuggerUrl) {
            resolve(page.webSocketDebuggerUrl);
            return;
          }
        }
      } catch {
        // Still starting
      }
      if (Date.now() - start > timeoutMs) {
        reject(new Error('Timed out waiting for headless browser DevTools endpoint.'));
        return;
      }
      setTimeout(poll, 150);
    };
    poll();
  });
}

function createCdpClient(wsUrl) {
  const ws = new globalThis.WebSocket(wsUrl);
  let nextId = 1;
  const pending = new Map();
  const listeners = new Map();

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else resolve(msg.result);
    } else if (msg.method && listeners.has(msg.method)) {
      for (const fn of listeners.get(msg.method)) fn(msg.params);
    }
  };

  const ready = new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = reject;
  });

  return {
    ready,
    send(method, params = {}) {
      const id = nextId++;
      return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });
        ws.send(JSON.stringify({ id, method, params }));
      });
    },
    once(method) {
      return new Promise((resolve) => {
        const arr = listeners.get(method) || [];
        const fn = (params) => {
          listeners.set(method, (listeners.get(method) || []).filter((f) => f !== fn));
          resolve(params);
        };
        arr.push(fn);
        listeners.set(method, arr);
      });
    },
    close() {
      ws.close();
    },
  };
}

async function generateResumePdf() {
  const browserPath = findBrowserExecutable();
  if (!browserPath) {
    throw new Error('Could not locate Chrome or Edge executable for PDF generation.');
  }

  fs.mkdirSync(path.dirname(OUTPUT_PDF), { recursive: true });

  const { server, port: serverPort } = await startStaticServer();
  const debugPort = 9333 + Math.floor(Math.random() * 500);
  const url = `http://127.0.0.1:${serverPort}/pages/resume.html`;

  const browser = spawn(browserPath, [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--no-default-browser-check',
    `--remote-debugging-port=${debugPort}`,
    '--remote-allow-origins=*',
    'about:blank',
  ]);

  let client;
  try {
    const wsUrl = await waitForDebugPort(debugPort);
    client = createCdpClient(wsUrl);
    await client.ready;

    await client.send('Page.enable');
    await client.send('Runtime.enable');
    await client.send('Emulation.setDeviceMetricsOverride', {
      width: 1200,
      height: 1600,
      deviceScaleFactor: 2,
      mobile: false,
    });

    const loadDone = client.once('Page.loadEventFired');
    await client.send('Page.navigate', { url });
    await loadDone;

    // Wait for Tailwind CDN compilation & Google Fonts to finish loading
    await client.send('Runtime.evaluate', {
      expression: `(async () => {
        await document.fonts.ready;
        await new Promise(r => setTimeout(r, 800));
        return true;
      })()`,
      awaitPromise: true,
      returnByValue: true,
    });

    const { data } = await client.send('Page.printToPDF', {
      landscape: false,
      displayHeaderFooter: false,
      printBackground: true,
      preferCSSPageSize: true,
      scale: 1,
      paperWidth: 8.27,   // A4 width in inches (210mm)
      paperHeight: 11.69, // A4 height in inches (297mm)
      marginTop: 0,
      marginBottom: 0,
      marginLeft: 0,
      marginRight: 0,
      generateTaggedPDF: true,
    });

    const pdfBuffer = Buffer.from(data, 'base64');
    fs.writeFileSync(OUTPUT_PDF, pdfBuffer);
    fs.writeFileSync(OUTPUT_PDF_ROOT, pdfBuffer);
    console.log(`Generated ${path.relative(ROOT_DIR, OUTPUT_PDF)} and root copy (${pdfBuffer.length} bytes)`);
  } finally {
    if (client) client.close();
    browser.kill();
    server.close();
  }
}

generateResumePdf().catch((err) => {
  console.error('PDF generation failed:', err);
  process.exit(1);
});
