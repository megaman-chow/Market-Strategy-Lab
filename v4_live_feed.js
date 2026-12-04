'use strict';

/**
 * V4 Live Feed
 *
 * Connects:
 *   - TraderEngine candle snapshots
 *   - V4 experimental market-model features
 *   - Strategy Lab status and leaderboard
 *   - Python V4 theory self-test
 *
 * Important:
 * The market adapter is an experimental application of market features.
 * Its output is not proof that the canonical V4 field-theory equation
 * predicts financial markets.
 */

const http = require('http');
const path = require('path');
const { spawn } = require('child_process');

const {
  computeV4Features,
  detectV4Signals,
} = require('./v4_market_adapter');

// server.js starts the Strategy Lab on LAB_PORT, defaulting to 3008.
const LAB_HOST = process.env.LAB_HOST || '127.0.0.1';
const LAB_PORT = Number.parseInt(process.env.LAB_PORT || '3008', 10);
const THEORY_SCRIPT = path.join(__dirname, 'v4_theory_v0_2.py');

const THEORY_REFRESH_MS = Math.max(
  10000,
  Number.parseInt(process.env.V4_THEORY_REFRESH_MS || '60000', 10)
);

const HTTP_TIMEOUT_MS = Math.max(
  500,
  Number.parseInt(process.env.V4_LAB_HTTP_TIMEOUT_MS || '2500', 10)
);

let theoryTimer = null;
let theoryRefreshPromise = null;

let theoryCache = {
  ok: false,
  ready: false,
  running: false,
  error: 'self-test has not run',
  updatedAt: null,
};

/**
 * Produce a snapshot of the latest closed candle.
 *
 * Requires 60 candles to match the V4 signal engine's warm-up.
 * Callers should provide chronological candles with indicators already
 * calculated by the owning TraderEngine.
 */
function snapshotFromCandles(candles, options = {}) {
  const candleCount = Array.isArray(candles) ? candles.length : 0;

  if (candleCount < 60) {
    return {
      ready: false,
      reason: candleCount
        ? `warmup ${candleCount}/60`
        : 'no candles',
      candleCount,
    };
  }

  const index = candleCount - 1;

  const features = computeV4Features(
    candles,
    index,
    options
  );

  if (!features) {
    return {
      ready: false,
      reason: 'indicators or market features unavailable',
      candleCount,
      index,
      close: candles[index] && candles[index].close,
    };
  }

  const signals = detectV4Signals(candles, options);

  const lastSignals = signals
    .slice(-8)
    .map((signal) => ({
      i: signal.i,
      direction: signal.direction,
      v4Score: signal.v4Score,
      confidence: signal.confidence,
      v4Features: signal.v4Features,
    }));

  // Save the latest signal before reversing the display list.
  const lastSignal = lastSignals.length
    ? lastSignals[lastSignals.length - 1]
    : null;

  const candle = candles[index];

  let bias = 'neutral';

  if (features.score >= 0.42) {
    bias = 'bullish';
  } else if (features.score <= -0.42) {
    bias = 'bearish';
  }

  return {
    ready: true,
    reason: null,
    index,
    candleCount,
    close: candle.close,
    openTime: candle.openTime ?? candle.t,
    features,
    lastSignals: lastSignals.reverse(),
    signalCount: signals.length,
    lastSignal,
    bias,
  };
}

/**
 * Convert one TraderEngine into a dashboard-safe V4 feed record.
 */
function engineFeed(engine) {
  if (!engine) return null;

  const candles = Array.isArray(engine.candles)
    ? engine.candles
    : [];

  const snapshot = engine.v4Snapshot ||
    snapshotFromCandles(candles);

  const signalList =
    engine.signals && Array.isArray(engine.signals.v4)
      ? engine.signals.v4
      : [];

  const lastV4 = signalList.slice(-5);

  const balance = engine.account
    ? Number(engine.account.bal)
    : 10000;

  const accountTrades =
    engine.account && Array.isArray(engine.account.trades)
      ? engine.account.trades
      : [];

  return {
    id: engine.id,
    name: engine.config && engine.config.name,
    strategy: engine.config && engine.config.strategy,
    timeframe: engine.config && engine.config.timeframe,
    symbol: engine.symbol || (engine.config && engine.config.symbol),

    isRunning: !!engine.isRunning,

    balance,
    pnl: balance - 10000,
    trades: accountTrades.length,

    openPosition: engine.account
      ? engine.account.open
      : null,

    pendingSignal: engine.account
      ? engine.account.pending
      : null,

    v4: snapshot,

    lastV4Signals: lastV4.map((signal) => ({
      i: signal.i,
      direction: signal.direction,
      v4Score: signal.v4Score,
      tp: signal.tp,
      sl: signal.sl,
    })),
  };
}

/**
 * Choose the most useful current engine snapshot.
 *
 * Prefer a ready V4-strategy engine when available. Otherwise use
 * the first ready engine, then fall back to the first engine.
 */
function pickLatest(engines) {
  const feeds = engines
    .map(engineFeed)
    .filter(Boolean);

  const ready = feeds.filter(
    (feed) => feed.v4 && feed.v4.ready
  );

  if (ready.length) {
    return (
      ready.find((feed) => feed.strategy === 'v4') ||
      ready[0]
    );
  }

  return feeds[0] || null;
}

/**
 * Local HTTP JSON helper with timeout and HTTP status validation.
 */
function httpJson(url, timeoutMs = HTTP_TIMEOUT_MS) {
  return new Promise((resolve, reject) => {
    const req = http.get(
      url,
      {
        headers: {
          Accept: 'application/json',
        },
      },
      (res) => {
        let body = '';

        res.on('data', (chunk) => {
          body += chunk;

          // Protect against an unexpected oversized response.
          if (body.length > 5 * 1024 * 1024) {
            req.destroy(
              new Error('HTTP response exceeded 5 MB')
            );
          }
        });

        res.on('end', () => {
          let data;

          try {
            data = JSON.parse(body || '{}');
          } catch (error) {
            reject(
              new Error(`Invalid JSON response: ${error.message}`)
            );
            return;
          }

          const statusCode = Number(res.statusCode || 0);

          if (statusCode < 200 || statusCode >= 300) {
            reject(
              new Error(
                data.error || `HTTP ${statusCode}`
              )
            );
            return;
          }

          resolve(data);
        });
      }
    );

    req.on('error', reject);

    req.setTimeout(timeoutMs, () => {
      req.destroy(new Error('timeout'));
    });
  });
}

/**
 * Fetch the V4 leaderboard and live status from Strategy Lab.
 */
async function fetchLabV4() {
  const url =
    `http://${LAB_HOST}:${LAB_PORT}/api/lab/v4`;

  try {
    const data = await httpJson(url);

    return {
      ...data,
      ok: true,
      error: null,
    };
  } catch (error) {
    return {
      ok: false,
      error: error.message,
      live: false,
      modelCount: 0,
      models: [],
      leaderboard: [],
    };
  }
}

/**
 * Select Python launch commands for the current operating system.
 */
function pythonCommands() {
  return process.platform === 'win32'
    ? ['py', 'python', 'python3']
    : ['python3', 'python'];
}

/**
 * Run the V4 theory script and parse its JSON report.
 */
function spawnTheory(command) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      command,
      ['-u', THEORY_SCRIPT, '--json'],
      {
        cwd: __dirname,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      }
    );

    let stdout = '';
    let stderr = '';
    let settled = false;

    const timer = setTimeout(() => {
      child.kill();

      finish(
        new Error('theory self-test timed out')
      );
    }, 25000);

    function finish(error, result) {
      if (settled) return;

      settled = true;
      clearTimeout(timer);

      if (error) {
        reject(error);
      } else {
        resolve(result);
      }
    }

    child.stdout.on('data', (chunk) => {
      stdout += chunk.toString();

      if (stdout.length > 5 * 1024 * 1024) {
        child.kill();

        finish(
          new Error('theory output exceeded 5 MB')
        );
      }
    });

    child.stderr.on('data', (chunk) => {
      stderr += chunk.toString();
    });

    child.on('error', (error) => {
      finish(error);
    });

    child.on('close', (code) => {
      if (settled) return;

      if (!stdout.trim()) {
        finish(
          new Error(
            stderr.trim() || `Python exited with code ${code}`
          )
        );
        return;
      }

      try {
        // Some scripts may print diagnostic text before the JSON.
        const start = stdout.indexOf('{');
        const end = stdout.lastIndexOf('}');

        if (start < 0 || end < start) {
          throw new Error('no JSON object in output');
        }

        const report = JSON.parse(
          stdout.slice(start, end + 1)
        );

        if (code !== 0) {
          finish(
            new Error(
              stderr.trim() || `Python exited with code ${code}`
            )
          );
          return;
        }

        finish(null, report);
      } catch (error) {
        finish(
          new Error(
            `theory JSON parse failed: ${error.message}`
          )
        );
      }
    });
  });
}

/**
 * Refresh the theory self-test.
 *
 * Concurrent refresh requests share the same promise.
 */
async function refreshTheory() {
  if (theoryRefreshPromise) {
    return theoryRefreshPromise;
  }

  theoryCache = {
    ...theoryCache,
    running: true,
  };

  theoryRefreshPromise = (async () => {
    let lastError = 'Python was not found';

    for (const command of pythonCommands()) {
      try {
        const report = await spawnTheory(command);

        theoryCache = {
          ...report,
          ready: true,
          running: false,
          ok: !!report.ok,
          error: report.ok
            ? null
            : (report.error || 'theory self-test failed'),
          updatedAt: Date.now(),
        };

        return theoryCache;
      } catch (error) {
        lastError = error.message;
      }
    }

    theoryCache = {
      ...theoryCache,
      ready: true,
      running: false,
      ok: false,
      error: lastError,
      updatedAt: Date.now(),
    };

    return theoryCache;
  })();

  try {
    return await theoryRefreshPromise;
  } finally {
    theoryRefreshPromise = null;
  }
}

/**
 * Start the periodic theory self-test.
 * Calling this repeatedly does not create additional timers.
 */
function startTheoryLoop() {
  if (theoryTimer) {
    return theoryTimer;
  }

  refreshTheory().catch((error) => {
    console.error('[V4 theory] Initial refresh failed:', error.message);
  });

  theoryTimer = setInterval(() => {
    refreshTheory().catch((error) => {
      console.error('[V4 theory] Refresh failed:', error.message);
    });
  }, THEORY_REFRESH_MS);

  // The self-test timer should not keep Node alive during shutdown.
  if (typeof theoryTimer.unref === 'function') {
    theoryTimer.unref();
  }

  return theoryTimer;
}

/**
 * Aggregate current engines, theory status, and Strategy Lab status.
 */
async function buildStatus(engines) {
  const list = Array.from(engines || []);
  const lab = await fetchLabV4();
  const latest = pickLatest(list);

  return {
    updatedAt: Date.now(),

    theory: theoryCache,

    lab,

    latest,

    engineCount: list.length,

    engines: list
      .map(engineFeed)
      .filter(Boolean),
  };
}

module.exports = {
  snapshotFromCandles,
  engineFeed,
  pickLatest,
  buildStatus,
  startTheoryLoop,
  refreshTheory,
  fetchLabV4,
  getTheory: () => theoryCache,
};