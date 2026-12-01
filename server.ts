import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import express, { type Request, type Response } from 'express';
import { createServer as createViteServer } from 'vite';
import dotenv from 'dotenv';

dotenv.config();

const PORT = 3000;
const REQUESTED_PYTHON_PORT = process.env.SMC_BACKEND_PORT || '0';

let pythonProc: ChildProcess | null = null;
let pythonOrigin = '';
let startingPromise: Promise<string> | null = null;

function killPython(): void {
  if (pythonProc && !pythonProc.killed) {
    try {
      pythonProc.kill('SIGTERM');
    } catch {
      // Ignore already exited
    }
  }
  pythonProc = null;
  pythonOrigin = '';
}

function startAndDiscoverPythonBackend(): Promise<string> {
  if (startingPromise) return startingPromise;
  startingPromise = new Promise<string>((resolve, reject) => {
    const proc = spawn(
      'python3',
      ['-m', 'backend.server', '--host', '127.0.0.1', '--port', String(REQUESTED_PYTHON_PORT)],
      {
        cwd: process.cwd(),
        env: process.env,
        stdio: ['ignore', 'pipe', 'pipe'],
      }
    );
    pythonProc = proc;

    let resolved = false;
    let stderrBuf = '';
    const timer = setTimeout(() => {
      if (!resolved) {
        resolved = true;
        startingPromise = null;
        killPython();
        reject(new Error(`Python SMC backend timed out during startup. ${stderrBuf}`));
      }
    }, 10000);

    proc.stdout?.on('data', (chunk) => {
      const text = chunk.toString();
      process.stdout.write(`[python] ${text}`);
      const match = text.match(/SMC_READY_PORT=(\d+)/);
      if (match && !resolved) {
        resolved = true;
        clearTimeout(timer);
        pythonOrigin = `http://127.0.0.1:${match[1]}`;
        startingPromise = null;
        resolve(pythonOrigin);
      }
    });

    proc.stderr?.on('data', (chunk) => {
      const text = chunk.toString();
      stderrBuf += text;
      process.stderr.write(`[python] ${text}`);
    });

    proc.on('exit', (code) => {
      console.error(`[python] backend exited with code ${code}`);
      if (pythonProc === proc) {
        pythonProc = null;
        pythonOrigin = '';
      }
      if (!resolved) {
        resolved = true;
        clearTimeout(timer);
        startingPromise = null;
        reject(new Error(`Python backend exited early with code ${code}: ${stderrBuf}`));
      }
    });
  });
  return startingPromise;
}

async function waitForHealth(origin: string, retries = 25): Promise<void> {
  for (let i = 0; i < retries; i++) {
    try {
      const res = await fetch(`${origin}/api/health`);
      if (res.ok) return;
    } catch {
      // Wait for socket accept
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error(`Python backend health check failed at ${origin}`);
}

async function ensurePythonOrigin(): Promise<string> {
  if (pythonOrigin && pythonProc && !pythonProc.killed) {
    return pythonOrigin;
  }
  const origin = await startAndDiscoverPythonBackend();
  await waitForHealth(origin);
  return origin;
}

async function main() {
  const app = express();
  app.use(express.raw({ type: '*/*', limit: '2mb' }));

  // Proxy all /api/* requests directly to the real Python backend
  app.all('/api/*', async (req: Request, res: Response) => {
    try {
      const origin = await ensurePythonOrigin();
      const targetUrl = `${origin}${req.originalUrl}`;
      const forwardHeaders: Record<string, string> = {};
      for (const [k, v] of Object.entries(req.headers)) {
        if (typeof v === 'string' && !['host', 'connection', 'content-length'].includes(k.toLowerCase())) {
          forwardHeaders[k] = v;
        }
      }
      const hasBody = !['GET', 'HEAD'].includes(req.method.toUpperCase());
      const upstream = await fetch(targetUrl, {
        method: req.method,
        headers: forwardHeaders,
        body: hasBody && Buffer.isBuffer(req.body) && req.body.length > 0 ? new Uint8Array(req.body) : undefined,
      });

      res.status(upstream.status);
      const contentType = upstream.headers.get('content-type');
      if (contentType) res.setHeader('Content-Type', contentType);
      res.setHeader('Cache-Control', 'no-store');
      const buf = Buffer.from(await upstream.arrayBuffer());
      res.send(buf);
    } catch (err) {
      console.error('[proxy error]', err);
      res.status(502).json({
        ok: false,
        error: 'تعذر الوصول إلى خادم Python الخلفي.',
      });
    }
  });

  // Serve installable Android APK directly when built
  app.get('/downloads/SMC-BRAIN-AI.apk', (_req: Request, res: Response) => {
    const candidates = [
      path.resolve(process.cwd(), 'android_app', 'dist', 'SMC-BRAIN-AI-v1.0.0.apk'),
      path.resolve(process.cwd(), 'public', 'downloads', 'SMC-BRAIN-AI.apk'),
      path.resolve(process.cwd(), 'dist', 'downloads', 'SMC-BRAIN-AI.apk'),
    ];
    const apkPath = candidates.find((p) => fs.existsSync(p));
    if (!apkPath) {
      res.status(404).json({ ok: false, error: 'ملف APK غير متوفر حالياً.' });
      return;
    }
    const stat = fs.statSync(apkPath);
    res.setHeader('Content-Type', 'application/vnd.android.package-archive');
    res.setHeader('Content-Disposition', 'attachment; filename="SMC-BRAIN-AI.apk"');
    res.setHeader('Content-Length', String(stat.size));
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Cache-Control', 'no-store');
    res.sendFile(apkPath);
  });

  const isProd = process.env.NODE_ENV === 'production' && fs.existsSync(path.resolve(process.cwd(), 'dist'));
  if (isProd) {
    app.use(express.static(path.resolve(process.cwd(), 'dist')));
    app.get('*', (_req, res) => {
      res.sendFile(path.resolve(process.cwd(), 'dist', 'index.html'));
    });
  } else {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  // Bind Express port 3000 BEFORE spawning Python so EADDRINUSE never leaves orphan Python processes
  const server = await new Promise<ReturnType<typeof app.listen>>((resolve, reject) => {
    const s = app.listen(PORT, '0.0.0.0', () => resolve(s));
    s.on('error', reject);
  });

  await ensurePythonOrigin();
  console.log(`SMC BRAIN AI Control Server running on http://0.0.0.0:${PORT} -> ${pythonOrigin}`);

  const shutdown = () => {
    server.close();
    killPython();
    process.exit(0);
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
  process.on('exit', killPython);
}

main().catch((err) => {
  console.error(err);
  killPython();
  process.exit(1);
});
