'use strict';

require('dotenv').config();

const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const Binance = require('node-binance-api');
const sqlite3 = require('sqlite3').verbose();
const { v4: uuidv4 } = require('uuid');

const {
  detectV4Signals,
  computeV4Features,
} = require('./v4_market_adapter');

const {
  detectMarketStructures,
} = require('./market_structure');

// Import V2 and V3 engines for enhanced structure detection
const { MarketStructureEngine } = require('./market_structure_v2');
const { MarketStructureEngine: MarketStructureEngineV3 } = require('./market_strategy_v3');

const { LabMarketBridge } = require('./lab_market_bridge');

const fs = require('fs');
const path = require('path');

const {
  normalizeQICandidate,
  QIEventRecorder,
  QI_DEFAULT_EXPIRY_BARS,
} = require('./quantitative_intelligence_bridge');

// ============================================================
// CONFIGURATION
// ============================================================

const PORT = Number.parseInt(process.env.LAB_PORT || '3008', 10);

const BINANCE_API_KEY = process.env.BINANCE_API_KEY || '';
const BINANCE_API_SECRET = process.env.BINANCE_API_SECRET || '';
const USE_TESTNET = process.env.USE_TESTNET === 'true';

const STARTING_BALANCE = 10000;
const MAX_LIVE_MODELS = 50;
const MAX_CANDLE_CACHE = 20000;

const SUPPORTED_TIMEFRAMES = new Set([
  '5m',
  '15m',
  '1h',
  '4h',
  '1d',
]);

const SUPPORTED_STRATEGIES = new Set([
  'v1',
  'v2',
  'v4',
]);

// ============================================================
// DATABASE
// ============================================================

const db = new sqlite3.Database('./strategy_lab.db', (err) => {
  if (err) {
    console.error('[Lab DB] Connection error:', err.message);
  } else {
    console.log('✓ Strategy Lab Database connected');
  }
});

db.serialize(() => {
  db.run(`
    CREATE TABLE IF NOT EXISTS strategy_configs (
      id TEXT PRIMARY KEY,
      name TEXT,
      timeframe TEXT,
      strategy TEXT,
      invertLogic INTEGER,
      tpDistance INTEGER,
      createdAt INTEGER,
      isActive INTEGER DEFAULT 1
    )
  `);

  // Add structure fields if they don't exist (migration)
  db.run(`ALTER TABLE strategy_configs ADD COLUMN enableStructures INTEGER DEFAULT 0`, (err) => {
    if (err && !err.message.includes('duplicate column name')) {
      console.log('Migration: enableStructures column already exists or error:', err.message);
    }
  });

  db.run(`ALTER TABLE strategy_configs ADD COLUMN enabledStructures TEXT DEFAULT '{"swing":true,"bos":true,"choch":true}'`, (err) => {
    if (err && !err.message.includes('duplicate column name')) {
      console.log('Migration: enabledStructures column already exists or error:', err.message);
    }
  });

  db.run(`ALTER TABLE strategy_configs ADD COLUMN structureLookback INTEGER DEFAULT 20`, (err) => {
    if (err && !err.message.includes('duplicate column name')) {
      console.log('Migration: structureLookback column already exists or error:', err.message);
    }
  });

  db.run(`ALTER TABLE strategy_configs ADD COLUMN useV2Engine INTEGER DEFAULT 1`, (err) => {
    if (err && !err.message.includes('duplicate column name')) {
      console.log('Migration: useV2Engine column already exists or error:', err.message);
    }
  });

  db.run(`ALTER TABLE strategy_configs ADD COLUMN structureEngine TEXT DEFAULT 'v3'`, (err) => {
    if (err && !err.message.includes('duplicate column name')) {
      console.log('Migration: structureEngine column already exists or error:', err.message);
    }
  });

  db.run(`
    CREATE TABLE IF NOT EXISTS model_performance (
      id TEXT PRIMARY KEY,
      configId TEXT,
      totalTrades INTEGER,
      winRate REAL,
      avgReturn REAL,
      sharpeRatio REAL,
      profitFactor REAL,
      maxDrawdown REAL,
      finalBalance REAL,
      score REAL,
      equityCurve TEXT,
      lastUpdated INTEGER,
      FOREIGN KEY (configId) REFERENCES strategy_configs(id)
    )
  `);

  db.run(`
    CREATE TABLE IF NOT EXISTS candles (
      id TEXT PRIMARY KEY,
      timeframe TEXT,
      openTime INTEGER,
      closeTime INTEGER,
      open REAL,
      high REAL,
      low REAL,
      close REAL,
      volume REAL,
      indicators TEXT,
      isLive INTEGER,
      UNIQUE(timeframe, openTime)
    )
  `);

  db.run(`
    CREATE TABLE IF NOT EXISTS live_sessions (
      id TEXT PRIMARY KEY,
      configIds TEXT,
      startTime INTEGER,
      liveCandles INTEGER,
      isPaused INTEGER,
      lastCandleTime INTEGER
    )
  `);

  db.run(`
    CREATE TABLE IF NOT EXISTS lab_trades (
      id TEXT PRIMARY KEY,
      configId TEXT,
      strategy TEXT,
      direction TEXT,
      entryTime INTEGER,
      entryPrice REAL,
      exitPrice REAL,
      exitTime INTEGER,
      pnl REAL,
      result REAL,
      hit TEXT,
      isLive INTEGER,
      FOREIGN KEY (configId) REFERENCES strategy_configs(id)
    )
  `);
});

// ============================================================
// DATABASE HELPERS
// ============================================================

function dbRun(sql, params = []) {
  return new Promise((resolve, reject) => {
    db.run(sql, params, function onRun(err) {
      if (err) return reject(err);
      resolve(this);
    });
  });
}

function dbGet(sql, params = []) {
  return new Promise((resolve, reject) => {
    db.get(sql, params, (err, row) => {
      if (err) return reject(err);
      resolve(row || null);
    });
  });
}

function dbAll(sql, params = []) {
  return new Promise((resolve, reject) => {
    db.all(sql, params, (err, rows) => {
      if (err) return reject(err);
      resolve(rows || []);
    });
  });
}

function safeNumber(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function candleOpenTime(candle) {
  if (!candle) return NaN;

  if (Number.isFinite(Number(candle.openTime))) {
    return Number(candle.openTime);
  }

  if (candle.t instanceof Date) {
    return candle.t.getTime();
  }

  return Date.parse(candle.t);
}

function normalizeCandle(candle, isLive = false) {
  const openTime = candleOpenTime(candle);

  const normalized = {
    ...candle,
    t: candle.t instanceof Date
      ? candle.t
      : new Date(openTime),
    openTime,
    closeTime: Number(candle.closeTime),
    open: Number(candle.open),
    high: Number(candle.high),
    low: Number(candle.low),
    close: Number(candle.close),
    volume: Number(candle.volume),
    isLive: Boolean(isLive),
  };

  if (
    !Number.isFinite(normalized.openTime) ||
    !Number.isFinite(normalized.closeTime) ||
    ![
      normalized.open,
      normalized.high,
      normalized.low,
      normalized.close,
      normalized.volume,
    ].every(Number.isFinite)
  ) {
    throw new Error('Invalid candle timestamp or OHLCV values');
  }

  if (
    normalized.open <= 0 ||
    normalized.close <= 0 ||
    normalized.high < normalized.low ||
    normalized.high < Math.max(normalized.open, normalized.close) ||
    normalized.low > Math.min(normalized.open, normalized.close) ||
    normalized.volume < 0
  ) {
    throw new Error('Inconsistent OHLCV candle');
  }

  return normalized;
}

function createAccount() {
  return {
    bal: STARTING_BALANCE,
    open: null,
    pending: null,
    trades: [],
    equity: [STARTING_BALANCE],
    peak: STARTING_BALANCE,
    maxDD: 0,
  };
}

// ============================================================
// HISTORICAL BINANCE CLIENT
//
// Used for historical warm-up and backtests.
// Live closed candles come from lab_market_bridge.js.
// ============================================================

const binanceOptions = {
  APIKEY: BINANCE_API_KEY,
  APISECRET: BINANCE_API_SECRET,
  useServerTime: true,
  family: 4,
};

if (USE_TESTNET) {
  binanceOptions.test = true;
  console.log('⚠️ Strategy Lab historical client configured for TESTNET');
}

const binance = new Binance().options(binanceOptions);

// This client does not create a Binance connection of its own.
// It subscribes to the relay exposed by the main trader server.
const marketBridge = new LabMarketBridge();

// ============================================================
// STRATEGY LAB MODEL
// ============================================================

class StrategyLabModel {
  constructor(config) {
    this.id = config.id;
    this.config = config;

    this.candles = [];
    this.account = createAccount();

    this.signals = [];
    this.performance = null;

    this.v4Snapshot = {
      ready: false,
      reason: 'not started',
    };

    // QI Track A: observational candidate/outcome recorder. Never
    // influences trading decisions.
    this.qiRecorder = new QIEventRecorder({ symbol: 'BTCUSDT' });
  }

  // ----------------------------------------------------------
  // BACKTEST
  // ----------------------------------------------------------

  backtest(candles) {
    this.candles = candles.map((candle) => ({
      ...candle,
      t: candle.t instanceof Date
        ? new Date(candle.t.getTime())
        : new Date(candleOpenTime(candle)),
      openTime: candleOpenTime(candle),
      isLive: false,
    }));

    this.account = createAccount();

    this.buildIndicators();
    this.detectSignals();
    this.refreshV4Snapshot();

    for (let i = 0; i < this.candles.length; i += 1) {
      this.processCandle(i, false);
    }

    this._finalizeQIPositions();
    this.calculatePerformance();

    return this.performance;
  }

  // ----------------------------------------------------------
  // LIVE CLOSED-CANDLE INGESTION
  // ----------------------------------------------------------

  processLiveCandle(incomingCandle) {
    let candle;

    try {
      candle = normalizeCandle(incomingCandle, true);
    } catch (error) {
      console.warn('[Lab Model] Invalid candle:', error.message);
      return false;
    }

    const last = this.candles[this.candles.length - 1];
    const lastTime = last
      ? candleOpenTime(last)
      : -Infinity;

    // Avoid duplicate and out-of-order candle processing.
    if (candle.openTime <= lastTime) {
      return false;
    }

    this.candles.push(candle);

    this.buildIndicators();
    this.detectSignals();
    this.refreshV4Snapshot();

    this.processCandle(this.candles.length - 1, true);
    this.calculatePerformance();

    return true;
  }

  // ----------------------------------------------------------
  // V4 SNAPSHOT
  // ----------------------------------------------------------

  refreshV4Snapshot() {
    const last = this.candles.length - 1;

    if (last < 50) {
      this.v4Snapshot = {
        ready: false,
        reason: `warmup ${this.candles.length}/60`,
        candleCount: this.candles.length,
      };

      return;
    }

    const features = computeV4Features(
      this.candles,
      last,
      {
        structureLookback: this.config.structureLookback ?? 20,
        enableStructures: this.config.enableStructures ?? false,
        enabledStructures: this.config.enabledStructures,
      }
    );

    if (!features) {
      this.v4Snapshot = {
        ready: false,
        reason: 'market features unavailable',
        candleCount: this.candles.length,
      };

      return;
    }

    // Detect market structures if enabled
    let structures = null;
    if (this.config.enableStructures) {
      try {
        structures = detectMarketStructures(this.candles.slice(0, last + 1), {
          enabledStructures: this.config.enabledStructures || {
            swing: true,
            bos: true,
            choch: true
          }
        });
      } catch (error) {
        console.warn('[Lab] Structure detection failed:', error.message);
      }
    }

    const lastSignal = [...this.signals]
      .reverse()
      .find((signal) => signal.v4Score != null) || null;

    let bias = 'neutral';

    if (features.score >= 0.50) {  // Updated threshold
      bias = 'bullish';
    } else if (features.score <= -0.50) {
      bias = 'bearish';
    }

    this.v4Snapshot = {
      ready: true,
      close: this.candles[last].close,
      openTime: this.candles[last].openTime,
      candleCount: this.candles.length,
      features,
      structures,
      bias,
      signalCount: this.signals.filter(
        (signal) => signal.v4Score != null
      ).length,
      lastSignal: lastSignal
        ? {
            i: lastSignal.i,
            direction: lastSignal.direction,
            v4Score: lastSignal.v4Score,
            confidence: lastSignal.confidence,
          }
        : null,
    };
  }

  // ----------------------------------------------------------
  // TRADE SIMULATION
  // ----------------------------------------------------------

  processCandle(idx, isLive) {
    const c = this.candles[idx];

    if (!c) return;

    // Enter a pending position at the next candle's open.
    if (!this.account.open && this.account.pending) {
      const sig = this.account.pending;
      const entry = c.open;

      if (!Number.isFinite(entry) || entry <= 0) {
        this.account.pending = null;
        return;
      }

      const size = (this.account.bal * 0.30) / entry;

      this.account.open = {
        dir: sig.direction,
        entry,
        size,
        tp: sig.tp,
        sl: sig.sl,
        entryIdx: idx,
        entryTime: c.t,
        isLive,
        // QI observational fields (do not affect exit logic)
        eventId: sig.qiEventId || null,
        initialSl: sig.sl,
        mfe: 0,
        mae: 0,
      };

      this.account.pending = null;
    }

    // Queue a new signal for a future candle.
    const sigNow = this.signals.find(
      (signal) => signal.i === idx
    );

    if (
      sigNow &&
      !this.account.open &&
      !this.account.pending
    ) {
      this.account.pending = sigNow;
    }

    // Manage an existing position.
    if (!this.account.open) return;

    const position = this.account.open;
    const { dir, entry, size, tp } = position;

    // QI excursion tracking (observational; does not affect exits)
    if (dir === 'bullish') {
      position.mfe = Math.max(position.mfe || 0, c.high - entry);
      position.mae = Math.max(position.mae || 0, entry - c.low);
    } else {
      position.mfe = Math.max(position.mfe || 0, entry - c.low);
      position.mae = Math.max(position.mae || 0, c.high - entry);
    }

    let hitTP = false;
    let hitSL = false;

    const R = Math.max(
      1e-9,
      Math.abs(entry - position.sl)
    );

    if (dir === 'bullish') {
      if (c.high >= entry + R) {
        position.sl = Math.max(position.sl, entry);
      }

      if (c.high >= entry + 2 * R) {
        const trail = c.close - (c.atr || 50) * 1.4;

        if (trail > position.sl) {
          position.sl = trail;
        }
      }

      if (c.high >= tp) hitTP = true;
      if (c.low <= position.sl) hitSL = true;
    } else {
      if (c.low <= entry - R) {
        position.sl = Math.min(position.sl, entry);
      }

      if (c.low <= entry - 2 * R) {
        const trail = c.close + (c.atr || 50) * 1.4;

        if (trail < position.sl) {
          position.sl = trail;
        }
      }

      if (c.low <= tp) hitTP = true;
      if (c.high >= position.sl) hitSL = true;
    }

    // If both TP and SL are touched within one candle, assume SL first.
    if (hitTP && hitSL) {
      hitTP = false;
    }

    if (!hitTP && !hitSL) return;

    const exitPrice = hitTP ? tp : position.sl;

    const pnl = dir === 'bullish'
      ? (exitPrice - entry) * size
      : (entry - exitPrice) * size;

    this.account.bal += pnl;

    if (this.account.bal > this.account.peak) {
      this.account.peak = this.account.bal;
    }

    const drawdown = this.account.peak > 0
      ? (this.account.peak - this.account.bal) / this.account.peak
      : 0;

    if (drawdown > this.account.maxDD) {
      this.account.maxDD = drawdown;
    }

    this.account.equity.push(this.account.bal);

    const trade = {
      id: uuidv4(),
      configId: this.id,
      strategy: this.config.strategy,
      direction: dir,
      entryTime: position.entryTime instanceof Date
        ? position.entryTime.getTime()
        : candleOpenTime({ t: position.entryTime }),
      entryPrice: entry,
      exitPrice,
      exitTime: c.t instanceof Date
        ? c.t.getTime()
        : candleOpenTime(c),
      pnl,
      result: pnl / Math.max(
        1e-9,
        Math.abs(entry * size)
      ),
      hit: hitTP ? 'TP' : 'SL',
      isLive: Boolean(isLive),
      // QI observational fields
      eventId: position.eventId || null,
      mfe: position.mfe || 0,
      mae: position.mae || 0,
      initialSl: position.initialSl ?? position.sl,
      entryIdx: position.entryIdx,
    };

    this.account.trades.push(trade);
    this.account.open = null;

    // QI: record the actual execution outcome for this candidate.
    if (position.eventId) {
      const risk = Math.max(
        1e-9,
        Math.abs(entry - (position.initialSl ?? position.sl))
      );
      const dirSign = dir === 'bullish' ? 1 : -1;

      this.qiRecorder.recordOutcome({
        event_id: position.eventId,
        entry_time: trade.entryTime,
        entry_price: entry,
        exit_time: trade.exitTime,
        exit_price: exitPrice,
        exit_reason: hitTP ? 'TP_FIRST' : 'SL_FIRST',
        hit: hitTP ? 'TP' : 'SL',
        gross_return_r: ((exitPrice - entry) * dirSign) / risk,
        mfe_r: (position.mfe || 0) / risk,
        mae_r: (position.mae || 0) / risk,
        holding_bars: idx - position.entryIdx,
        pnl,
        result: trade.result,
        is_live: Boolean(isLive),
      });
    }

    if (isLive) {
      this.saveTrade(trade).catch((error) => {
        console.error('[Lab Trade] Save failed:', error.message);
      });

      broadcast({
        type: 'trade_closed',
        configId: this.id,
        trade,
        balance: this.account.bal,
      });
    }
  }

  // ----------------------------------------------------------
  // INDICATORS
  //
  // The original V1/V2 indicator definitions are retained.
  // ----------------------------------------------------------

  buildIndicators() {
    const candles = this.candles;

    // Physics
    for (let i = 0; i < candles.length; i += 1) {
      candles[i].vel = i === 0
        ? 0
        : candles[i].close - candles[i - 1].close;

      candles[i].vn = candles[i].vel / candles[i].close;
    }

    for (let i = 0; i < candles.length; i += 1) {
      candles[i].acc = i === 0
        ? 0
        : candles[i].vel - candles[i - 1].vel;

      candles[i].an = candles[i].acc / candles[i].close;
      candles[i].vp = i === 0 ? 0 : candles[i - 1].vn;
    }

    // EMAs — retain the current strategy's original calculation.
    const calcEMA = (p) => {
      const em = [];
      const k = 2 / (p + 1);

      for (let i = 0; i < candles.length; i += 1) {
        if (i < p) {
          em.push(null);
          continue;
        }

        if (em[i - 1] == null) {
          em.push(
            candles
              .slice(0, p + 1)
              .reduce((sum, c) => sum + c.close, 0) / p
          );

          continue;
        }

        em.push(
          candles[i].close * k +
          em[i - 1] * (1 - k)
        );
      }

      return em;
    };

    const ema20 = calcEMA(20);
    const ema50 = calcEMA(50);

    // RSI
    const calcRSI = (p = 14) => {
      const rsi = [];

      for (let i = 0; i < candles.length; i += 1) {
        if (i < p) {
          rsi.push(null);
          continue;
        }

        let g = 0;
        let l = 0;

        for (let j = i - p + 1; j <= i; j += 1) {
          const diff = candles[j].close - candles[j - 1].close;

          if (diff >= 0) g += diff;
          else l -= diff;
        }

        rsi.push(
          100 - 100 / (
            1 + (g / p) / Math.max(l / p, 1e-9)
          )
        );
      }

      return rsi;
    };

    const rsi = calcRSI();

    // ATR
    const calcATR = (p = 14) => {
      const tr = [0];

      for (let i = 1; i < candles.length; i += 1) {
        tr.push(
          Math.max(
            candles[i].high - candles[i].low,
            Math.abs(candles[i].high - candles[i - 1].close),
            Math.abs(candles[i].low - candles[i - 1].close)
          )
        );
      }

      const atr = new Array(candles.length).fill(0);

      if (candles.length <= p) return atr;

      let s = tr
        .slice(1, p + 1)
        .reduce((sum, value) => sum + value, 0) / p;

      atr[p] = s;

      for (let i = p + 1; i < candles.length; i += 1) {
        s = (s * (p - 1) + tr[i]) / p;
        atr[i] = s;
      }

      return atr;
    };

    const atr = calcATR();

    // Volume moving average
    const calcVolMA = (p = 20) => (
      candles.map((_, i) => {
        if (i < p) return null;

        return candles
          .slice(i - p, i)
          .reduce((sum, c) => sum + c.volume, 0) / p;
      })
    );

    const volma = calcVolMA();

    candles.forEach((c, i) => {
      c.ema20 = ema20[i];
      c.ema50 = ema50[i];
      c.rsi = rsi[i];
      c.atr = atr[i];
      c.volma = volma[i];
    });
  }

  // ----------------------------------------------------------
  // SIGNAL DETECTION
  // ----------------------------------------------------------

  detectSignals() {
    const invert = this.config.invertLogic;

    const invDir = (direction) => (
      direction === 'bullish' ? 'bearish' : 'bullish'
    );

    const effDir = (direction) => (
      invert ? invDir(direction) : direction
    );

    const sigs = [];

    if (this.config.strategy === 'v1') {
      for (let i = 2; i < this.candles.length; i += 1) {
        const c = this.candles[i];

        const uw = Math.max(
          0,
          c.high - Math.max(c.open, c.close)
        );

        const lw = Math.max(
          0,
          Math.min(c.open, c.close) - c.low
        );

        const range = Math.max(1e-9, c.high - c.low);
        const uwr = uw / range;
        const lwr = lw / range;

        if (
          lwr > 0.6 &&
          c.vn > 0 &&
          c.vp < 0 &&
          c.an > 0
        ) {
          sigs.push({
            i,
            direction: effDir('bullish'),
          });
        }

        if (
          uwr > 0.6 &&
          c.vn < 0 &&
          c.vp > 0 &&
          c.an < 0
        ) {
          sigs.push({
            i,
            direction: effDir('bearish'),
          });
        }
      }
    } else if (this.config.strategy === 'v2') {
      for (let i = 3; i < this.candles.length; i += 1) {
        const c = this.candles[i];
        const p = this.candles[i - 1];

        if (
          c.ema20 == null ||
          c.ema50 == null ||
          c.rsi == null ||
          c.volma == null
        ) {
          continue;
        }

        const bullReg = c.ema20 > c.ema50;
        const bearReg = c.ema20 < c.ema50;

        const sep =
          Math.abs(c.ema20 - c.ema50) /
          Math.max(1e-9, c.close) > 0.0002;

        const crossUp =
          p.close <= p.ema20 &&
          c.close > c.ema20;

        const touchUp =
          c.low <= c.ema20 * 1.003 &&
          c.close > c.ema20;

        const crossDn =
          p.close >= p.ema20 &&
          c.close < c.ema20;

        const touchDn =
          c.high >= c.ema20 * 0.997 &&
          c.close < c.ema20;

        const pullB = crossUp || touchUp;
        const pullS = crossDn || touchDn;

        const momB =
          (c.vn > 0 || c.close > p.close) &&
          (c.an > 0 || c.close > c.ema20);

        const momS =
          (c.vn < 0 || c.close < p.close) &&
          (c.an < 0 || c.close < c.ema20);

        const rsiB = c.rsi >= 40 && c.rsi <= 80;
        const rsiS = c.rsi <= 60 && c.rsi >= 20;

        const volOk = c.volume >= c.volma * 0.95;

        if (
          bullReg &&
          sep &&
          pullB &&
          momB &&
          rsiB &&
          volOk
        ) {
          sigs.push({
            i,
            direction: effDir('bullish'),
          });
        }

        if (
          bearReg &&
          sep &&
          pullS &&
          momS &&
          rsiS &&
          volOk
        ) {
          sigs.push({
            i,
            direction: effDir('bearish'),
          });
        }
      }
    } else if (this.config.strategy === 'v4') {
      const v4Signals = detectV4Signals(
        this.candles,
        {
          minScore: this.config.v4MinScore ?? 0.50,  // Updated default
          structureLookback:
            this.config.structureLookback ?? 20,  // Updated default
          enableStructures: this.config.enableStructures ?? false,
          enabledStructures: this.config.enabledStructures,
          minATRFraction: this.config.minATRFraction ?? 0.003,
          structureEngine: this.config.structureEngine ?? 'v3',  // Default to V3 engine
        }
      );

      for (const signal of v4Signals) {
        sigs.push({
          ...signal,
          direction: effDir(signal.direction),
        });
      }
    }

    this.signals = sigs.map((s) => {
      const c = this.candles[s.i];
      const a = c.atr || Math.max(50, c.close * 0.002);

      // IMPROVED TP/SL: Use ATR-based sizing with configurable ratio
      // Default to 1.5:1 ratio instead of fixed 2:1 (more realistic)
      const tpATRMultiple = safeNumber(this.config.tpATRMultiple, 2.0);
      const slATRMultiple = safeNumber(this.config.slATRMultiple, 1.3);

      const tpOff = Math.max(
        safeNumber(this.config.tpDistance, 50),
        a * tpATRMultiple
      );

      const slOff = Math.max(
        safeNumber(this.config.tpDistance, 50) / 2,
        a * slATRMultiple
      );

      const base = c.close;

      const tp = s.direction === 'bullish'
        ? base + tpOff
        : base - tpOff;

      const sl = s.direction === 'bullish'
        ? base - slOff
        : base + slOff;

      return {
        ...s,
        tpOff,
        slOff,
        tp,
        sl,
        atr: a,
      };
    });

    this._emitQIEvents();
  }

  // ----------------------------------------------------------
  // QI TRACK A — CANDIDATE EVENT EMISSION
  //
  // Observational only. Every candidate the strategy generates is
  // normalized into the QI event contract, including candidates the
  // execution simulator later vetoes (busy account, no fill). This
  // never changes whether a setup is accepted.
  // ----------------------------------------------------------

  _emitQIEvents() {
    for (const s of this.signals) {
      const c = this.candles[s.i];
      if (!c) continue;

      try {
        const event = normalizeQICandidate({
          eventId: `qi_${this.id}_${s.i}_${s.direction === 'bullish' ? 'L' : 'S'}`,
          timestamp: c.t instanceof Date ? c.t : new Date(c.openTime),
          symbol: 'BTCUSDT',
          timeframe: this.config.timeframe,
          eventBarIdx: s.i,
          strategyId: this.config.strategy,
          side: s.direction,
          entryPrice: c.close,
          stopPrice: s.sl,
          targetPrice: s.tp,
          expiryBars: safeNumber(this.config.qiExpiryBars, QI_DEFAULT_EXPIRY_BARS),
          totalCostBps: safeNumber(this.config.qiCostBps, 0),
          strategyDiagnostics: {
            configId: this.id,
            modelName: this.config.name || this.id,
            invertLogic: Boolean(this.config.invertLogic),
            tpDistance: this.config.tpDistance ?? null,
            structureEngine: this.config.structureEngine || null,
            enableStructures: Boolean(this.config.enableStructures),
            v4Score: s.v4Score ?? null,
            confidence: s.confidence ?? null,
          },
          structure: s.structure && typeof s.structure === 'object' ? s.structure : {},
          smc: s.smc && typeof s.smc === 'object' ? s.smc : {},
        });

        s.qiEventId = event.event_id;
        this.qiRecorder.recordEvent(event);
      } catch (error) {
        // QI export must never break signal detection or trading.
        console.warn('[QI] Candidate normalization failed:', error.message);
      }
    }
  }

  _finalizeQIPositions() {
    const last = this.candles[this.candles.length - 1];
    const pos = this.account.open;

    if (pos && pos.eventId && last) {
      const risk = Math.max(
        1e-9,
        Math.abs(pos.entry - (pos.initialSl ?? pos.sl))
      );
      const dirSign = pos.dir === 'bullish' ? 1 : -1;

      this.qiRecorder.recordOutcome({
        event_id: pos.eventId,
        entry_time: pos.entryTime instanceof Date
          ? pos.entryTime.getTime()
          : candleOpenTime({ t: pos.entryTime }),
        entry_price: pos.entry,
        exit_time: last.openTime,
        exit_price: last.close,
        exit_reason: 'OPEN',
        status: 'OPEN',
        gross_return_r: ((last.close - pos.entry) * dirSign) / risk,
        mfe_r: (pos.mfe || 0) / risk,
        mae_r: (pos.mae || 0) / risk,
        holding_bars: this.candles.length - 1 - pos.entryIdx,
        is_live: false,
      });
    }

    const pending = this.account.pending;
    if (pending && pending.qiEventId) {
      this.qiRecorder.recordOutcome({
        event_id: pending.qiEventId,
        entry_price: null,
        exit_price: null,
        exit_reason: 'UNFILLED',
        status: 'UNFILLED',
      });
    }
  }

  // ----------------------------------------------------------
  // QI DATA EXPORT
  // ----------------------------------------------------------

  exportQIData() {
    const indicatorKeys = [
      'atr', 'ema20', 'ema50', 'rsi', 'volma',
      'vel', 'vn', 'acc', 'an', 'vp',
    ];

    const candles = this.candles.map((c) => {
      const row = {
        timestamp: (c.t instanceof Date ? c.t : new Date(c.openTime))
          .toISOString(),
        openTime: c.openTime,
        closeTime: c.closeTime ?? null,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
        volume: c.volume,
      };
      for (const key of indicatorKeys) {
        const v = c[key];
        if (v != null && Number.isFinite(Number(v))) {
          row[key] = Number(v);
        }
      }
      return row;
    });

    return {
      symbol: 'BTCUSDT',
      timeframe: this.config.timeframe,
      strategy: this.config.strategy,
      configId: this.id,
      candles,
      events: this.qiRecorder.events(),
      outcomes: this.qiRecorder.outcomes(),
    };
  }

  // ----------------------------------------------------------
  // PERFORMANCE
  // ----------------------------------------------------------

  calculatePerformance() {
    const trades = this.account.trades;

    if (!trades.length) {
      this.performance = {
        totalTrades: 0,
        winRate: 0,
        avgReturn: 0,
        sharpeRatio: 0,
        profitFactor: 0,
        maxDrawdown: this.account.maxDD,
        finalBalance: this.account.bal,
        score: 0,
        equityCurve: this.account.equity,
        message: 'No trades',
      };

      return;
    }

    const wins = trades.filter((t) => t.pnl > 0).length;
    const wr = wins / trades.length;

    const returns = trades.map((t) => t.result);

    const avg = returns.reduce(
      (sum, value) => sum + value,
      0
    ) / returns.length;

    const variance = returns.reduce(
      (sum, value) => sum + (value - avg) ** 2,
      0
    ) / returns.length;

    const std = Math.sqrt(variance) || 1e-9;

    const bpd = {
      '5m': 288,
      '15m': 96,
      '1h': 24,
      '4h': 6,
      '1d': 1,
    }[this.config.timeframe] || 24;

    const sharpe = (avg / std) * Math.sqrt(252 * bpd);

    const gw = returns
      .filter((r) => r > 0)
      .reduce((sum, value) => sum + value, 0);

    const gl = Math.abs(
      returns
        .filter((r) => r < 0)
        .reduce((sum, value) => sum + value, 0)
    );

    const pf = gl > 0
      ? gw / gl
      : gw > 0
        ? 999
        : 0;

    const wrS = Math.min(10, wr * 16);
    const shS = Math.min(
      10,
      Math.max(0, (sharpe + 1) * 3.33)
    );

    const avgS = Math.min(
      10,
      Math.max(0, (avg * 1000 + 2) * 2)
    );

    const pfS = Math.min(10, pf * 2.5);
    const cntS = Math.min(10, trades.length / 5);

    const score =
      wrS * 0.30 +
      shS * 0.25 +
      avgS * 0.20 +
      pfS * 0.15 +
      cntS * 0.10;

    this.performance = {
      totalTrades: trades.length,
      winRate: wr,
      avgReturn: avg,
      sharpeRatio: sharpe,
      profitFactor: pf,
      maxDrawdown: this.account.maxDD,
      finalBalance: this.account.bal,
      score,
      equityCurve: this.account.equity,
    };
  }

  // ----------------------------------------------------------
  // SAVE STATE AND TRADES
  // ----------------------------------------------------------

  async saveState() {
    if (!this.performance) return;

    await dbRun(
      `INSERT OR REPLACE INTO model_performance
       (id, configId, totalTrades, winRate, avgReturn, sharpeRatio,
        profitFactor, maxDrawdown, finalBalance, score, equityCurve, lastUpdated)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        this.id,
        this.id,
        this.performance.totalTrades,
        this.performance.winRate,
        this.performance.avgReturn,
        this.performance.sharpeRatio,
        this.performance.profitFactor,
        this.performance.maxDrawdown,
        this.performance.finalBalance,
        this.performance.score,
        JSON.stringify(this.performance.equityCurve),
        Date.now(),
      ]
    );
  }

  async saveTrade(trade) {
    await dbRun(
      `INSERT INTO lab_trades
       (id, configId, strategy, direction, entryTime, entryPrice,
        exitPrice, exitTime, pnl, result, hit, isLive)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        trade.id,
        trade.configId,
        trade.strategy,
        trade.direction,
        trade.entryTime,
        trade.entryPrice,
        trade.exitPrice,
        trade.exitTime,
        trade.pnl,
        trade.result,
        trade.hit,
        trade.isLive ? 1 : 0,
      ]
    );
  }

  toJSON() {
    return {
      id: this.id,
      config: this.config,
      account: this.account,
      signals: this.signals.length,
      performance: this.performance,
      v4: this.v4Snapshot,
    };
  }
}

// ============================================================
// STRATEGY LAB MANAGER
// ============================================================

class StrategyLabManager {
  constructor() {
    this.models = new Map();

    this.liveSession = null;
    this.candleCache = new Map();

    this.isRunning = false;
    this.liveTimeframe = null;
    this.liveStrategyFilter = null;

    this.liveModelIds = [];
    this.liveUnsubscribe = null;
    this.liveListener = null;

    // Serializes closed-candle processing.
    this.liveQueue = Promise.resolve();
  }

  // ----------------------------------------------------------
  // CONFIGURATIONS
  // ----------------------------------------------------------

  generatePermutations() {
    const timeframes = ['5m', '15m', '1h', '4h', '1d'];
    const strategies = ['v1', 'v2', 'v4'];
    const inverts = [false, true];
    const tpDistances = [30, 50, 75];

    // Structure settings for permutations
    const structureSettings = [
      { enableStructures: false, enabledStructures: null, structureLookback: 20, suffix: 'NO_STRUCT' },
      { enableStructures: true, enabledStructures: { swing: true, bos: true, choch: true }, structureLookback: 20, suffix: 'ALL_STRUCT' },
      { enableStructures: true, enabledStructures: { swing: true, bos: true, choch: false }, structureLookback: 20, suffix: 'BOS_ONLY' },
      { enableStructures: true, enabledStructures: { swing: true, bos: false, choch: true }, structureLookback: 20, suffix: 'CHOCH_ONLY' },
    ];

    // Engine settings for permutations (V1, V2, V3)
    const engineSettings = [
      { structureEngine: 'v1', engineSuffix: 'V1_ENGINE' },
      { structureEngine: 'v2', engineSuffix: 'V2_ENGINE' },
      { structureEngine: 'v3', engineSuffix: 'V3_ENGINE' },
    ];

    const configs = [];

    for (const tf of timeframes) {
      for (const strat of strategies) {
        // Only apply structure permutations to v4 strategy
        const applicableStructures = strat === 'v4' ? structureSettings : [structureSettings[0]];
        // Only apply engine permutations to v4 strategy with structures
        const applicableEngines = strat === 'v4' ? engineSettings : [engineSettings[2]]; // Default to V3 for non-v4

        for (const inv of inverts) {
          for (const tp of tpDistances) {
            for (const struct of applicableStructures) {
              for (const engine of applicableEngines) {
                const structSuffix = struct.suffix;
                const engineSuffix = engine.engineSuffix;
                configs.push({
                  id: `${strat}_${tf}_${inv ? 'INV' : 'NORM'}_TP${tp}_${structSuffix}_${engineSuffix}`,
                  name: `${strat.toUpperCase()}_${tf}_${inv ? 'INV' : 'NORM'}_TP${tp}_${structSuffix}_${engineSuffix}`,
                  timeframe: tf,
                  strategy: strat,
                  invertLogic: inv,
                  tpDistance: tp,
                  enableStructures: struct.enableStructures,
                  enabledStructures: struct.enabledStructures ? JSON.stringify(struct.enabledStructures) : null,
                  structureLookback: struct.structureLookback,
                  structureEngine: engine.structureEngine,
                });
              }
            }
          }
        }
      }
    }

    return configs;
  }

  // ----------------------------------------------------------
  // BACKTESTS
  // ----------------------------------------------------------

  async runBacktests(timeframe) {
    if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
      throw new Error('Unsupported timeframe');
    }

    console.log(`\n🔬 Running backtests for ${timeframe}...`);

    const candles = await this.loadCandles(timeframe);

    if (!candles.length) {
      throw new Error('No historical candles available');
    }

    const configs = this.generatePermutations()
      .filter((config) => config.timeframe === timeframe);

    console.log(`📊 Testing ${configs.length} configurations...`);

    // Remove old in-memory models for this timeframe.
    for (const [id, model] of this.models.entries()) {
      if (model.config.timeframe === timeframe) {
        this.models.delete(id);
      }
    }

    for (const config of configs) {
      const model = new StrategyLabModel(config);

      model.backtest(candles);

      await model.saveState();

      this.models.set(config.id, model);
    }

    console.log(`✅ Backtest complete. ${configs.length} models ready.`);

    broadcast({
      type: 'backtest_complete',
      timeframe,
      modelCount: configs.length,
    });
  }

  // ----------------------------------------------------------
  // START LIVE
  //
  // strategyFilter:
  //   null      -> mixed leaderboard
  //   'v1'      -> V1 only
  //   'v2'      -> V2 only
  //   'v4'      -> V4 only
  // ----------------------------------------------------------

  async startLive(timeframe, topN = 10, strategyFilter = null) {
    if (this.isRunning) {
      throw new Error(
        'A live session is already running. Stop it before starting another.'
      );
    }

    if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
      throw new Error('Unsupported timeframe');
    }

    if (
      strategyFilter &&
      !SUPPORTED_STRATEGIES.has(strategyFilter)
    ) {
      throw new Error('Strategy must be v1, v2, or v4');
    }

    console.log(
      `\n🚀 Starting ${strategyFilter ? strategyFilter.toUpperCase() : 'mixed'} live session for ${timeframe}...`
    );

    const ranked = await this.getLeaderboard(timeframe);

    const eligible = strategyFilter
      ? ranked.filter((row) => row.strategy === strategyFilter)
      : ranked;

    const count = Math.max(
      1,
      Math.min(MAX_LIVE_MODELS, Number(topN) || 10)
    );

    const winners = eligible.slice(0, count);

    if (!winners.length) {
      throw new Error(
        `No ranked models found for ${timeframe}. Run a backtest first.`
      );
    }

    console.log(`📈 Selected ${winners.length} model(s):`);

    winners.forEach((winner, i) => {
      console.log(
        `  ${i + 1}. ${winner.name} — score ${Number(winner.performance.score || 0).toFixed(2)}`
      );
    });

    // Historical warm-up uses the existing REST history method.
    // Live candles are not polled from Binance.
    const missing = winners.filter(
      (winner) => !this.models.has(winner.id)
    );

    if (missing.length) {
      console.log(
        `♻️ Hydrating ${missing.length} model(s) from historical candles...`
      );

      const candles = await this.loadCandles(timeframe);

      if (!candles.length) {
        throw new Error('Unable to hydrate models: no history available');
      }

      for (const winner of missing) {
        const model = new StrategyLabModel({
          id: winner.id,
          name: winner.name,
          timeframe: winner.timeframe,
          strategy: winner.strategy,
          invertLogic: winner.invertLogic,
          tpDistance: winner.tpDistance,
          enableStructures: winner.enableStructures,
          enabledStructures: winner.enabledStructures,
          structureLookback: winner.structureLookback,
          structureEngine: winner.structureEngine,
        });

        model.backtest(candles);

        await model.saveState();

        this.models.set(winner.id, model);
      }
    }

    // Establish upstream availability before declaring the session active.
    await marketBridge.connect();

    const modelIds = winners.map((winner) => winner.id);

    const listener = (candle) => {
      this.liveQueue = this.liveQueue
        .then(() => this.handleBridgeCandle(
          timeframe,
          candle,
          modelIds
        ))
        .catch((error) => {
          console.error(
            '[Lab Live] Candle processing error:',
            error.message
          );
        });
    };

    this.liveTimeframe = timeframe;
    this.liveStrategyFilter = strategyFilter || 'mixed';
    this.liveModelIds = modelIds;

    try {
      this.liveUnsubscribe = marketBridge.subscribe(
        'BTCUSDT',
        timeframe,
        listener
      );
    } catch (error) {
      this.liveTimeframe = null;
      this.liveStrategyFilter = null;
      this.liveModelIds = [];
      this.liveListener = null;

      throw error;
    }

    this.liveListener = listener;
    this.isRunning = true;

    this.liveSession = {
      timeframe,
      strategy: strategyFilter || 'mixed',
      modelIds,
      startedAt: Date.now(),
      liveCandles: 0,
      lastCandleTime: null,
    };

    await dbRun(
      `INSERT OR REPLACE INTO live_sessions
       (id, configIds, startTime, liveCandles, isPaused, lastCandleTime)
       VALUES (?, ?, ?, ?, ?, ?)`,
      [
        'current',
        JSON.stringify(modelIds),
        this.liveSession.startedAt,
        0,
        0,
        null,
      ]
    );

    broadcast({
      type: 'live_started',
      timeframe,
      models: modelIds.length,
      strategy: strategyFilter || 'mixed',
      source: 'main_trader_kline_hub',
    });

    return {
      timeframe,
      strategy: strategyFilter || 'mixed',
      models: modelIds.length,
    };
  }

  // ----------------------------------------------------------
  // HANDLE CENTRAL RELAY CANDLES
  // ----------------------------------------------------------

  async handleBridgeCandle(timeframe, incomingCandle, modelIds = []) {
    if (
      !this.isRunning ||
      this.liveTimeframe !== timeframe ||
      !incomingCandle
    ) {
      return;
    }

    let candle;

    try {
      candle = normalizeCandle(incomingCandle, true);
    } catch (error) {
      console.warn('[Lab Live] Rejected candle:', error.message);
      return;
    }

    const cacheKey = `${timeframe}_${candle.openTime}`;

    if (this.candleCache.has(cacheKey)) {
      return;
    }

    // Mark the event before asynchronous database/model operations.
    this.candleCache.set(cacheKey, true);

    while (this.candleCache.size > MAX_CANDLE_CACHE) {
      const oldest = this.candleCache.keys().next().value;

      if (oldest === undefined) break;

      this.candleCache.delete(oldest);
    }

    try {
      await this.saveCandle(candle, timeframe);

      for (const id of modelIds) {
        const model = this.models.get(id);

        if (
          !model ||
          model.config.timeframe !== timeframe
        ) {
          continue;
        }

        const processed = model.processLiveCandle(candle);

        if (processed) {
          await model.saveState();
        }
      }

      if (this.liveSession) {
        this.liveSession.liveCandles += 1;
        this.liveSession.lastCandleTime = candle.openTime;

        await dbRun(
          `UPDATE live_sessions
           SET liveCandles = ?, lastCandleTime = ?
           WHERE id = 'current'`,
          [
            this.liveSession.liveCandles,
            candle.openTime,
          ]
        );
      }

      console.log(
        `🕯 Relayed ${timeframe} candle @ $${candle.close.toFixed(2)}`
      );

      const v4Models = modelIds
        .map((id) => this.models.get(id))
        .filter((model) => (
          model &&
          model.config.strategy === 'v4' &&
          model.config.timeframe === timeframe
        ))
        .map((model) => model.toJSON());

      broadcast({
        type: 'new_candle',
        timeframe,
        candle,
        leaderboard: await this.getLeaderboard(timeframe),
        v4: v4Models,
        source: 'main_trader_kline_hub',
      });
    } catch (error) {
      // Permit a later delivery to retry. Model-level time guards also
      // prevent a retry from processing a candle twice.
      this.candleCache.delete(cacheKey);
      throw error;
    }
  }

  // ----------------------------------------------------------
  // STOP LIVE
  // ----------------------------------------------------------

  stopLive() {
    if (this.liveUnsubscribe) {
      try {
        this.liveUnsubscribe();
      } catch (error) {
        console.warn('[Lab Live] Unsubscribe failed:', error.message);
      }
    }

    this.liveUnsubscribe = null;
    this.liveListener = null;

    const oldSession = this.liveSession;

    this.liveTimeframe = null;
    this.liveStrategyFilter = null;
    this.liveModelIds = [];

    this.isRunning = false;
    this.liveSession = null;

    if (oldSession) {
      dbRun(
        `UPDATE live_sessions SET isPaused = 1 WHERE id = 'current'`
      ).catch((error) => {
        console.warn('[Lab Live] Session update failed:', error.message);
      });
    }

    console.log('⏸ Live session stopped');

    broadcast({ type: 'live_stopped' });
  }

  // ----------------------------------------------------------
  // HISTORICAL CANDLES
  //
  // REST is retained for historical warm-up, not live polling.
  // ----------------------------------------------------------

  // async loadCandles(timeframe) {
  //   if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
  //     throw new Error('Unsupported timeframe');
  //   }

  //   try {
  //     const data = await binance.futuresCandles(
  //       'BTCUSDT',
  //       timeframe,
  //       { limit: 500 }
  //     );

  //     // The live hub emits only closed candles; don't warm up on
  //     // an unfinished candle that might later arrive from the hub.
  //     return data
  //       .filter((k) => Number(k[6]) < Date.now() - 1000)
  //       .map((k) => ({
  //         t: new Date(Number(k[0])),
  //         openTime: Number(k[0]),
  //         closeTime: Number(k[6]),
  //         open: Number(k[1]),
  //         high: Number(k[2]),
  //         low: Number(k[3]),
  //         close: Number(k[4]),
  //         volume: Number(k[5]),
  //         isLive: false,
  //       }));
  //   } catch (error) {
  //     console.error('[Lab History] Failed to load candles:', error.message);
  //     return [];
  //   }
  // }

  async loadCandles(timeframe, limit = 500, startTime = null,
                    endTime = null) {
    const allowed = new Set(['5m', '15m', '1h', '4h', '1d']);

    if (!allowed.has(timeframe)) {
      throw new Error(`Unsupported timeframe: ${timeframe}`);
    }

    const safeLimit = Math.max(1, Math.min(1500, Number(limit) || 500));

    const url = new URL('https://fapi.binance.com/fapi/v1/klines');
    url.searchParams.set('symbol', 'BTCUSDT');
    url.searchParams.set('interval', timeframe);
    url.searchParams.set('limit', String(safeLimit));

    if (startTime !== null && Number.isFinite(Number(startTime))) {
      url.searchParams.set('startTime', String(Number(startTime)));
    }

    if (endTime !== null && Number.isFinite(Number(endTime))) {
      url.searchParams.set('endTime', String(Number(endTime)));
    }

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);

    try {
      const response = await fetch(url, {
        method: 'GET',
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });

      if (!response.ok) {
        const details = await response.text().catch(() => '');
        throw new Error(
          `Binance Futures returned HTTP ${response.status}: ${details.slice(0, 250)}`
        );
      }

      const rows = await response.json();

      if (!Array.isArray(rows)) {
        throw new Error('Binance Futures returned an invalid candle response');
      }

      const now = Date.now();

      const candles = rows
        .filter(k =>
          Array.isArray(k) &&
          k.length >= 7 &&
          Number(k[6]) < now - 1000
        )
        .map(k => ({
          t: new Date(Number(k[0])),
          openTime: Number(k[0]),
          closeTime: Number(k[6]),
          open: Number(k[1]),
          high: Number(k[2]),
          low: Number(k[3]),
          close: Number(k[4]),
          volume: Number(k[5]),
          isLive: false,
        }))
        .filter(c =>
          Number.isFinite(c.openTime) &&
          Number.isFinite(c.closeTime) &&
          [c.open, c.high, c.low, c.close, c.volume].every(Number.isFinite) &&
          c.open > 0 &&
          c.close > 0 &&
          c.high >= Math.max(c.open, c.close) &&
          c.low <= Math.min(c.open, c.close) &&
          c.volume >= 0
        )
        .sort((a, b) => a.openTime - b.openTime);

      if (!candles.length) {
        throw new Error('Binance Futures returned no closed candles');
      }

      return candles;
    } catch (error) {
      if (error.name === 'AbortError') {
        throw new Error('Binance Futures history timed out after 10 seconds');
      }

      throw error;
    } finally {
      clearTimeout(timeout);
    }
  }

  // Page backwards through Binance klines (max 1500 bars/request) until
  // `targetBars` closed candles are collected or history is exhausted.
  async loadCandlesDeep(timeframe, targetBars = 10000,
                        pageSize = 1500) {
    const target = Math.max(1, Number(targetBars) || 10000);
    const page = Math.max(1, Math.min(1500, Number(pageSize) || 1500));
    const all = new Map();
    let endTime = null;
    let previousOldest = null;
    let pages = 0;
    const maxPages = Math.ceil(target / page) + 5;

    while (all.size < target && pages < maxPages) {
      const remaining = target - all.size;
      const batch = await this.loadCandles(
        timeframe,
        Math.min(page, remaining),
        null,
        endTime
      );

      if (!batch.length) break;

      for (const candle of batch) {
        all.set(candle.openTime, candle);
      }

      const oldest = batch[0].openTime;
      pages += 1;

      // Stop when a page makes no backward progress or history ends.
      if (oldest === previousOldest || oldest <= 0) break;
      previousOldest = oldest;

      if (batch.length === 0) break;
      endTime = oldest - 1;

      // Small politeness delay between pages.
      await new Promise((resolve) => setTimeout(resolve, 120));
    }

    return [...all.values()]
      .sort((a, b) => a.openTime - b.openTime);
  }

  async saveCandle(candle, timeframe) {
    const normalized = normalizeCandle(
      candle,
      Boolean(candle.isLive)
    );

    await dbRun(
      `INSERT OR IGNORE INTO candles
       (id, timeframe, openTime, closeTime, open, high, low, close, volume, isLive)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        `${timeframe}_${normalized.openTime}`,
        timeframe,
        normalized.openTime,
        normalized.closeTime,
        normalized.open,
        normalized.high,
        normalized.low,
        normalized.close,
        normalized.volume,
        normalized.isLive ? 1 : 0,
      ]
    );
  }

  // ----------------------------------------------------------
  // LEADERBOARD
  // ----------------------------------------------------------

  async getLeaderboard(timeframe = null) {
    if (
      timeframe &&
      !SUPPORTED_TIMEFRAMES.has(timeframe)
    ) {
      throw new Error('Unsupported timeframe');
    }

    const sql = timeframe
      ? `SELECT c.*, p.*
         FROM strategy_configs c
         JOIN model_performance p ON c.id = p.configId
         WHERE c.timeframe = ? AND c.isActive = 1
         ORDER BY p.score DESC`
      : `SELECT c.*, p.*
         FROM strategy_configs c
         JOIN model_performance p ON c.id = p.configId
         WHERE c.isActive = 1
         ORDER BY p.score DESC`;

    const rows = await dbAll(
      sql,
      timeframe ? [timeframe] : []
    );

    return rows.map((row) => {
      let equityCurve = [STARTING_BALANCE];

      try {
        equityCurve = JSON.parse(
          row.equityCurve || '[10000]'
        );
      } catch {
        equityCurve = [STARTING_BALANCE];
      }

      return {
        id: row.id,
        name: row.name,
        timeframe: row.timeframe,
        strategy: row.strategy,
        invertLogic: row.invertLogic === 1,
        tpDistance: row.tpDistance,
        structureEngine: row.structureEngine || 'v3',
        performance: {
          totalTrades: safeNumber(row.totalTrades),
          winRate: safeNumber(row.winRate),
          avgReturn: safeNumber(row.avgReturn),
          sharpeRatio: safeNumber(row.sharpeRatio),
          profitFactor: safeNumber(row.profitFactor),
          maxDrawdown: safeNumber(row.maxDrawdown),
          finalBalance: safeNumber(row.finalBalance, STARTING_BALANCE),
          score: safeNumber(row.score),
          equityCurve,
        },
      };
    });
  }

  // ----------------------------------------------------------
  // V4 STATUS
  // ----------------------------------------------------------

  getV4Status() {
    const models = [...this.models.values()]
      .filter((model) => model.config.strategy === 'v4')
      .map((model) => model.toJSON());

    return {
      live: this.isRunning,
      liveSession: this.liveSession,
      modelCount: models.length,
      models,
    };
  }

  // ----------------------------------------------------------
  // QI EXPORT (Track A)
  //
  // Runs a fresh observational backtest for one strategy config and
  // writes candles/events/outcomes JSONL for the Python pipeline.
  // Does not touch live models or trading state.
  // ----------------------------------------------------------

  async exportQI({
    timeframe,
    strategy = 'v1',
    invertLogic = false,
    tpDistance = 50,
    limit = 1500,
    enableStructures = false,
    enabledStructures = null,
    structureLookback = 20,
    structureEngine = 'v3',
    qiExpiryBars = null,
    qiCostBps = 0,
    historyBars = null,
    outDir = null,
  }) {
    if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
      throw new Error('Unsupported timeframe');
    }
    if (!SUPPORTED_STRATEGIES.has(strategy)) {
      throw new Error('Strategy must be v1, v2, or v4');
    }

    const config = {
      id: `qi_${strategy}_${timeframe}_${invertLogic ? 'INV' : 'NORM'}_TP${tpDistance}`,
      name: `QI_${strategy.toUpperCase()}_${timeframe}`,
      timeframe,
      strategy,
      invertLogic: Boolean(invertLogic),
      tpDistance: Number(tpDistance) || 50,
      enableStructures: Boolean(enableStructures),
      enabledStructures: enabledStructures
        ? JSON.stringify(enabledStructures)
        : null,
      structureLookback: Number(structureLookback) || 20,
      structureEngine: structureEngine || 'v3',
      qiExpiryBars: qiExpiryBars == null ? undefined : Number(qiExpiryBars),
      qiCostBps: Number(qiCostBps) || 0,
    };

    const deepBars = Number(historyBars);
    const candles = Number.isFinite(deepBars) && deepBars > 1500
      ? await this.loadCandlesDeep(timeframe, deepBars)
      : await this.loadCandles(timeframe, limit);
    if (!candles.length) {
      throw new Error('No historical candles available');
    }

    const model = new StrategyLabModel(config);
    model.backtest(candles);
    const data = model.exportQIData();

    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    const dir = outDir || path.join(
      __dirname, 'qi_data', 'raw',
      `${strategy}_${timeframe}_${stamp}`
    );
    fs.mkdirSync(dir, { recursive: true });

    const writeJsonl = (name, rows) => {
      const file = path.join(dir, name);
      fs.writeFileSync(
        file,
        rows.map((r) => JSON.stringify(r)).join('\n') +
          (rows.length ? '\n' : ''),
        'utf8'
      );
      return file;
    };

    const files = {
      candles: writeJsonl('candles.jsonl', data.candles),
      events: writeJsonl('events.jsonl', data.events),
      outcomes: writeJsonl('outcomes.jsonl', data.outcomes),
    };

    return {
      success: true,
      dir,
      files,
      counts: {
        candles: data.candles.length,
        candlesRequested: Number.isFinite(deepBars) ? deepBars : limit,
        events: data.events.length,
        outcomes: data.outcomes.length,
        trades: model.account.trades.length,
      },
      config,
    };
  }

  // ----------------------------------------------------------
  // SAVE CANONICAL STRATEGY CONFIGURATIONS
  // ----------------------------------------------------------

  async saveAllConfigs() {
    const configs = this.generatePermutations();

    for (const config of configs) {
      await dbRun(
        `UPDATE strategy_configs
         SET isActive = 0
         WHERE name = ? AND id <> ?`,
        [config.name, config.id]
      );

      await dbRun(
        `INSERT OR IGNORE INTO strategy_configs
         (id, name, timeframe, strategy, invertLogic,
          tpDistance, createdAt, isActive, structureEngine)
         VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)`,
        [
          config.id,
          config.name,
          config.timeframe,
          config.strategy,
          config.invertLogic ? 1 : 0,
          config.tpDistance,
          Date.now(),
          config.structureEngine || 'v3',
        ]
      );

      await dbRun(
        `UPDATE strategy_configs
         SET isActive = 1
         WHERE id = ?`,
        [config.id]
      );
    }

    console.log(
      `Saved ${configs.length} canonical strategy configurations`
    );
  }
}

// ============================================================
// EXPRESS + WEBSOCKET SERVER
// ============================================================

const labManager = new StrategyLabManager();

const app = express();
const server = http.createServer(app);
const wss = new WebSocket.Server({ server });

const clients = new Set();

// Keep broadcasts after all server resources are initialized.
function broadcast(data) {
  const message = JSON.stringify(data);

  for (const client of clients) {
    if (client.readyState !== WebSocket.OPEN) continue;

    try {
      client.send(message);
    } catch (error) {
      console.warn('[Lab WS] Broadcast failed:', error.message);
    }
  }
}

wss.on('error', (error) => {
  if (error.code === 'EADDRINUSE') return;

  console.error('[Lab WS] Error:', error.message);
});

wss.on('connection', (ws) => {
  clients.add(ws);

  console.log('✓ Lab WebSocket client connected');

  ws.on('close', () => {
    clients.delete(ws);
  });

  ws.on('error', () => {
    clients.delete(ws);
  });
});

app.use(express.json({ limit: '1mb' }));
app.use(express.static(__dirname));

// ============================================================
// HEALTH
// ============================================================

app.get('/api/health', (req, res) => {
  res.json({
    ok: true,
    service: 'strategy-lab',
    port: PORT,
    live: labManager.isRunning,
    timeframe: labManager.liveTimeframe,
    marketBridge: marketBridge.getStatus(),
  });
});

// ============================================================
// HISTORICAL CANDLE API FOR strategyLab.html
// ============================================================

app.get('/api/lab/candles', async (req, res) => {
  const timeframe = String(req.query.timeframe || '1h');
  const requestedLimit = Number.parseInt(req.query.limit || '500', 10);

  const limit = Math.max(
    1,
    Math.min(1500, Number.isFinite(requestedLimit) ? requestedLimit : 500)
  );

  const startTime = req.query.startTime == null
    ? null
    : Number(req.query.startTime);

  if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
    return res.status(400).json({
      error: `Unsupported timeframe: ${timeframe}`,
    });
  }

  if (startTime !== null && !Number.isFinite(startTime)) {
    return res.status(400).json({
      error: 'Invalid startTime',
    });
  }

  try {
    const candles = await labManager.loadCandles(
      timeframe,
      limit,
      startTime
    );

    if (!candles.length) {
      return res.status(502).json({
        error: 'Binance Futures returned no closed candles',
      });
    }

    res.set('Cache-Control', 'no-store');

    return res.json({
      symbol: 'BTCUSDT',
      market: 'Binance USD-M Futures',
      timeframe,
      source: 'binance_usdm_rest',
      count: candles.length,
      candles,
    });
  } catch (error) {
    console.error('[Lab Candles API]', error.message);

    return res.status(502).json({
      error: 'Could not load fresh Binance Futures history',
      details: error.message,
      timeframe,
    });
  }
});

// app.get('/api/lab/candles', async (req, res) => {
//   const timeframe = String(req.query.timeframe || '1h');
//   const requestedLimit = Number.parseInt(req.query.limit || '500', 10);
//   const limit = Math.max(
//     1,
//     Math.min(1500, Number.isFinite(requestedLimit) ? requestedLimit : 500)
//   );

//   const startTime = req.query.startTime == null
//     ? null
//     : Number(req.query.startTime);

//   if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
//     return res.status(400).json({ error: 'Unsupported timeframe' });
//   }

//   if (
//     startTime !== null &&
//     !Number.isFinite(startTime)
//   ) {
//     return res.status(400).json({ error: 'Invalid startTime' });
//   }

//   try {
//     const cached = await dbAll(
//       `SELECT openTime, closeTime, open, high, low, close, volume
//        FROM candles
//        WHERE timeframe = ? AND closeTime < ?
//        ORDER BY openTime DESC
//        LIMIT ?`,
//       [timeframe, Date.now() - 1000, limit]
//     );

//     let candles;
//     let source;

//     if (cached.length >= limit) {
//       candles = cached.reverse().map((candle) => ({
//         ...candle,
//         openTime: Number(candle.openTime),
//         closeTime: Number(candle.closeTime),
//         t: new Date(Number(candle.openTime)),
//         isLive: false,
//       }));

//       source = 'sqlite';
//     } else {
//       candles = await labManager.loadCandles(timeframe);

//       if (!candles.length) {
//         return res.status(502).json({
//           error: 'Historical candle source returned no data',
//         });
//       }

//       await Promise.all(
//         candles.map((candle) => labManager.saveCandle(candle, timeframe))
//       );

//       source = 'binance_futures';
//     }

//     if (startTime !== null) {
//       candles = candles.filter(
//         (candle) => candle.openTime >= startTime
//       );
//     }

//     res.json({
//       symbol: 'BTCUSDT',
//       timeframe,
//       candles,
//       source,
//     });
//   } catch (error) {
//     console.error('[Lab Candles API] Error:', error.message);

//     res.status(502).json({
//       error: 'Could not load historical candles',
//     });
//   }
// });

// ============================================================
// DASHBOARD CANDLE STREAM
//
// A browser starts this stream through the Lab API. The Lab then
// subscribes to the central market bridge and rebroadcasts candles
// over the existing Lab WebSocket.
// ============================================================

const dashboardStreams = new Map();

function startDashboardStream(timeframe) {
  const existing = dashboardStreams.get(timeframe);

  if (existing) {
    existing.references += 1;
    return existing;
  }

  let lastOpenTime = -Infinity;

  const listener = (incoming) => {
    let candle;

    try {
      candle = normalizeCandle(incoming, true);
    } catch (error) {
      console.warn('[Dashboard Stream] Invalid candle:', error.message);
      return;
    }

    if (candle.openTime <= lastOpenTime) return;

    lastOpenTime = candle.openTime;

    broadcast({
      type: 'market_candle',
      symbol: 'BTCUSDT',
      timeframe,
      candle,
      source: 'main_trader_kline_hub',
    });
  };

  const unsubscribe = marketBridge.subscribe(
    'BTCUSDT',
    timeframe,
    listener
  );

  const stream = {
    listener,
    unsubscribe,
    references: 1,
    startedAt: Date.now(),
  };

  dashboardStreams.set(timeframe, stream);

  console.log(
    `[Dashboard Stream] Started ${timeframe} through central bridge`
  );

  return stream;
}

function stopDashboardStream(timeframe) {
  const stream = dashboardStreams.get(timeframe);

  if (!stream) return;

  stream.references -= 1;

  // A page can stop its own stream reference without immediately
  // stopping another dashboard using the same timeframe.
  if (stream.references > 0) return;

  try {
    stream.unsubscribe();
  } catch (error) {
    console.warn(
      '[Dashboard Stream] Unsubscribe failed:',
      error.message
    );
  }

  dashboardStreams.delete(timeframe);

  console.log(`[Dashboard Stream] Stopped ${timeframe}`);
}

app.post('/api/lab/stream/start', async (req, res) => {
  const timeframe = String(req.body?.timeframe || '');

  if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
    return res.status(400).json({
      success: false,
      error: 'Unsupported timeframe',
    });
  }

  try {
    await marketBridge.connect();

    startDashboardStream(timeframe);

    res.json({
      success: true,
      timeframe,
      source: 'main_trader_kline_hub',
    });
  } catch (error) {
    res.status(503).json({
      success: false,
      error: error.message,
    });
  }
});

app.post('/api/lab/stream/stop', (req, res) => {
  const timeframe = String(req.body?.timeframe || '');

  if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
    return res.status(400).json({
      success: false,
      error: 'Unsupported timeframe',
    });
  }

  stopDashboardStream(timeframe);

  res.json({
    success: true,
    timeframe,
  });
});

app.get('/api/lab/market-bridge/status', (req, res) => {
  res.json({
    bridge: marketBridge.getStatus(),
    dashboardTimeframes: [...dashboardStreams.keys()],
    liveSession: labManager.liveSession,
  });
});

// ============================================================
// V4 STATUS API
// ============================================================

app.get('/api/lab/v4', async (req, res) => {
  try {
    const timeframe = req.query.timeframe
      ? String(req.query.timeframe)
      : null;

    if (
      timeframe &&
      !SUPPORTED_TIMEFRAMES.has(timeframe)
    ) {
      return res.status(400).json({ error: 'Unsupported timeframe' });
    }

    const board = await labManager.getLeaderboard(timeframe);

    const leaderboard = board.filter(
      (row) => row.strategy === 'v4'
    );

    res.json({
      ...labManager.getV4Status(),
      leaderboard,
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// ============================================================
// MARKET STRUCTURE API
// ============================================================

app.get('/api/lab/structures', async (req, res) => {
  try {
    const timeframe = String(req.query.timeframe || '1h');
    const limit = Number.parseInt(req.query.limit || '500', 10);

    if (!SUPPORTED_TIMEFRAMES.has(timeframe)) {
      return res.status(400).json({ error: 'Unsupported timeframe' });
    }

    const candles = await labManager.loadCandles(timeframe);

    if (!candles.length) {
      return res.json({ structures: null, error: 'No candles available' });
    }

    const slicedCandles = candles.slice(-Math.min(limit, candles.length));

    // Build indicators using the StrategyLabModel's buildIndicators logic
    const buildIndicators = (candles) => {
      const calcEMA = (p) => {
        const em = [];
        const k = 2 / (p + 1);
        for (let i = 0; i < candles.length; i += 1) {
          if (i < p) {
            em.push(null);
          } else if (i === p) {
            let sum = 0;
            for (let j = 0; j <= i; j += 1) sum += candles[j].close;
            em.push(sum / (i + 1));
          } else {
            em.push(candles[i].close * k + em[i - 1] * (1 - k));
          }
        }
        return em;
      };

      const calcRSI = (p = 14) => {
        const rsi = [];
        for (let i = 0; i < candles.length; i += 1) {
          if (i < p) {
            rsi.push(null);
          } else {
            let gains = 0, losses = 0;
            for (let j = i - p + 1; j <= i; j += 1) {
              const change = candles[j].close - candles[j - 1].close;
              if (change > 0) gains += change;
              else losses -= change;
            }
            const avgGain = gains / p;
            const avgLoss = losses / p;
            const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
            rsi.push(100 - 100 / (1 + rs));
          }
        }
        return rsi;
      };

      const calcATR = (p = 14) => {
        const tr = [0];
        for (let i = 1; i < candles.length; i += 1) {
          tr.push(
            Math.max(
              candles[i].high - candles[i].low,
              Math.abs(candles[i].high - candles[i - 1].close),
              Math.abs(candles[i].low - candles[i - 1].close)
            )
          );
        }
        const atr = [null];
        for (let i = 1; i < candles.length; i += 1) {
          if (i < p) {
            atr.push(null);
          } else if (i === p) {
            let sum = 0;
            for (let j = 1; j <= i; j += 1) sum += tr[j];
            atr.push(sum / p);
          } else {
            atr.push((atr[i - 1] * (p - 1) + tr[i]) / p);
          }
        }
        return atr;
      };

      const calcVolMA = (p = 20) => (
        candles.map((_, i) => {
          if (i < p) return null;
          let sum = 0;
          for (let j = i - p + 1; j <= i; j += 1) sum += candles[j].volume;
          return sum / p;
        })
      );

      const ema20 = calcEMA(20);
      const ema50 = calcEMA(50);
      const rsi = calcRSI();
      const atr = calcATR();
      const volma = calcVolMA();

      candles.forEach((c, i) => {
        c.ema20 = ema20[i];
        c.ema50 = ema50[i];
        c.rsi = rsi[i];
        c.atr = atr[i];
        c.volma = volma[i];
      });

      return candles;
    };

    buildIndicators(slicedCandles);

    // Extract custom structure parameters from query
    const customParams = {};
    const validParams = [
      'swingSensitivity',
      'minSwingATR',
      'supportTolerance',
      'resistanceTolerance',
      'minSupportTouches',
      'minResistanceTouches',
      'demandBaseLookback',
      'supplyBaseLookback',
      'minFVGATR',
      'minSwingsForLine',
      'trendLineTolerance'
    ];

    for (const key of validParams) {
      if (req.query[key] !== undefined) {
        customParams[key] = parseFloat(req.query[key]);
      }
    }

    // Detect structures with custom parameters
    const structureEngine = req.query.structureEngine || 'v3'; // Default to V3
    let structures;

    if (structureEngine === 'v3') {
      // Use V3 engine (causal, incremental)
      try {
        const engine = new MarketStructureEngineV3(slicedCandles, {
          mode: 'historical',
          ...customParams
        });

        const result = engine.processAll();

        // Convert V3 engine output to match V1 format for compatibility
        structures = {
          engine: 'v3',
          swings: result.swings?.map(s => ({
            index: s.index,
            price: s.price,
            type: s.type,
            scale: s.scale
          })) || [],
          bos: result.events?.filter(e => e.type === 'BOS').map(e => ({
            index: e.originIndex,
            price: e.data?.brokenLevel || 0,
            type: e.data?.direction || 'bullish'
          })) || [],
          choch: result.events?.filter(e => e.type === 'CHoCH').map(e => ({
            index: e.originIndex,
            price: e.data?.brokenLevel || 0,
            type: e.data?.direction || 'bullish'
          })) || [],
          mss: result.events?.filter(e => e.type === 'MSS').map(e => ({
            index: e.originIndex,
            price: e.data?.brokenLevel || 0,
            type: e.data?.direction || 'bullish'
          })) || [],
          sweeps: result.events?.filter(e => e.type === 'SWEEP').map(e => ({
            index: e.originIndex,
            price: e.data?.liquidityPrice || 0,
            type: e.data?.direction || 'bullish'
          })) || [],
          marketState: result.marketState,
          marketRegime: result.marketRegime,
          currentTrend: result.currentTrend,
          externalTrend: result.externalTrend,
          internalTrend: result.internalTrend,
          transitionState: result.transitionState,
          confluence: result.confluence,
          premiumDiscount: result.premiumDiscount,
          events: result.events?.length || 0,
          // V3-specific data
          protectedLevels: result.protectedLevels?.length || 0,
          fvg: result.fvg || [],
          supplyDemand: result.supplyDemand || [],
          demandZones: result.supplyDemand?.filter(z => z.type === 'demand') || [],
          supplyZones: result.supplyDemand?.filter(z => z.type === 'supply') || [],
          orderBlocks: result.orderBlocks || [],
          rejections: result.rejections || [],
          trendlines: result.trendlines || [],
          trendLines: result.trendlines || [], // Alias for V1 compatibility
          volatilityRegime: result.volatilityRegime,
          structureBreaks: result.structureBreaks || [],
          liquidityPools: result.liquidityPools || [],
          eventSequence: result.eventSequence || [],
          dealingRange: result.dealingRange,
          premium: result.dealingRange ? [{ inPremium: false }] : [],
          discount: result.dealingRange ? [{ inDiscount: false }] : [],
        };
      } catch (error) {
        console.error('V3 engine failed, falling back to V1:', error.message);
        structures = detectMarketStructures(slicedCandles, {
          enabledStructures: {
            swing: true,
            bos: true,
            choch: true,
            support: true,
            resistance: true,
            dynamicSR: true,
            demand: true,
            supply: true,
            fvg: true,
            premium: true,
            discount: true,
            trendLines: true,
            emaBreaks: true,
          },
          ...customParams,
        });
        structures.engine = 'v1';
      }
    } else if (structureEngine === 'v2') {
      // Use V2 engine for enhanced structure detection
      try {
        const engine = new MarketStructureEngine(slicedCandles, {
          mode: 'historical',
          ...customParams
        });

        engine.calculateIndicators();
        engine.detectMultiScaleSwings();
        const result = engine.processAll();

        // Convert V2 engine output to match V1 format for compatibility
        structures = {
          engine: 'v2',
          swings: result.swings?.map(s => ({
            index: s.index,
            price: s.price,
            type: s.type,
            scale: s.scale
          })) || [],
          bos: result.events?.filter(e => e.type === 'BOS').map(e => ({
            index: e.originTimestamp,
            price: e.context?.swingBroken?.price || 0,
            type: e.context?.newTrend === 'bullish' ? 'bullish' : 'bearish'
          })) || [],
          choch: result.events?.filter(e => e.type === 'CHoCH').map(e => ({
            index: e.originTimestamp,
            price: e.context?.swingBroken?.price || 0,
            type: e.context?.newTrend === 'bullish' ? 'bullish' : 'bearish'
          })) || [],
          marketState: result.marketState,
          currentTrend: result.currentTrend,
          confluence: result.confluence,
          marketRegime: result.marketRegime,
          events: result.events?.length || 0,
          // V2-specific data - normalized for UI compatibility
          fvg: result.fvg || [],
          supplyDemand: result.supplyDemand || [],
          demandZones: result.supplyDemand?.filter(z => z.type === 'demand') || [],
          supplyZones: result.supplyDemand?.filter(z => z.type === 'supply') || [],
          orderBlocks: result.orderBlocks || [],
          rejections: result.rejections || [],
          trendlines: result.trendlines || [],
          trendLines: result.trendlines || [], // Alias for V1 compatibility
          volatilityRegime: result.volatilityRegime,
          structureBreaks: result.structureBreaks || [],
          eventSequence: result.eventSequence || [],
          dealingRange: result.dealingRange,
          premium: result.dealingRange ? [{ inPremium: false }] : [],
          discount: result.dealingRange ? [{ inDiscount: false }] : [],
        };
      } catch (error) {
        console.error('V2 engine failed, falling back to V1:', error.message);
        structures = detectMarketStructures(slicedCandles, {
          enabledStructures: {
            swing: true,
            bos: true,
            choch: true,
            support: true,
            resistance: true,
            dynamicSR: true,
            demand: true,
            supply: true,
            fvg: true,
            premium: true,
            discount: true,
            trendLines: true,
            emaBreaks: true,
          },
          ...customParams,
        });
        structures.engine = 'v1';
      }
    } else {
      // Use V1 engine (legacy)
      structures = detectMarketStructures(slicedCandles, {
        enabledStructures: {
          swing: true,
          bos: true,
          choch: true,
          support: true,
          resistance: true,
          dynamicSR: true,
          demand: true,
          supply: true,
          fvg: true,
          premium: true,
          discount: true,
          trendLines: true,
          emaBreaks: true,
        },
        ...customParams,
      });
      structures.engine = 'v1';
    }

    res.json({
      structures,
      candleCount: slicedCandles.length,
      timeframe,
      engine: structures.engine,
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// ============================================================
// LEADERBOARD API
// ============================================================

app.get('/api/lab/leaderboard', async (req, res) => {
  try {
    const timeframe = req.query.timeframe
      ? String(req.query.timeframe)
      : null;

    if (
      timeframe &&
      !SUPPORTED_TIMEFRAMES.has(timeframe)
    ) {
      return res.status(400).json({ error: 'Unsupported timeframe' });
    }

    res.json(
      await labManager.getLeaderboard(timeframe)
    );
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// ============================================================
// BACKTEST API
// ============================================================

app.post('/api/lab/backtest', async (req, res) => {
  try {
    const timeframe = String(req.body?.timeframe || '');

    await labManager.runBacktests(timeframe);

    res.json({
      success: true,
      message: 'Backtest complete',
      timeframe,
    });
  } catch (error) {
    res.status(400).json({
      success: false,
      error: error.message,
    });
  }
});

// ============================================================
// START LIVE API
// ============================================================

app.post('/api/lab/live/start', async (req, res) => {
  try {
    const timeframe = String(req.body?.timeframe || '');
    const topN = req.body?.topN || 10;

    const strategy = req.body?.strategy
      ? String(req.body.strategy).toLowerCase()
      : null;

    if (
      strategy &&
      !SUPPORTED_STRATEGIES.has(strategy)
    ) {
      return res.status(400).json({
        success: false,
        error: 'Strategy must be v1, v2, or v4',
      });
    }

    const result = await labManager.startLive(
      timeframe,
      topN,
      strategy
    );

    res.json({
      success: true,
      message: 'Live session started',
      ...result,
    });
  } catch (error) {
    res.status(400).json({
      success: false,
      error: error.message,
    });
  }
});

// ============================================================
// STOP LIVE API
// ============================================================

app.post('/api/lab/live/stop', (req, res) => {
  try {
    labManager.stopLive();

    res.json({
      success: true,
      message: 'Live session stopped',
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// ============================================================
// QI EXPORT API (Track A — observational research data)
// ============================================================

app.post('/api/lab/qi/export', async (req, res) => {
  try {
    const result = await labManager.exportQI({
      timeframe: String(req.body?.timeframe || ''),
      strategy: req.body?.strategy
        ? String(req.body.strategy).toLowerCase()
        : 'v1',
      invertLogic: Boolean(req.body?.invertLogic),
      tpDistance: req.body?.tpDistance ?? 50,
      limit: req.body?.limit ?? 1500,
      enableStructures: Boolean(req.body?.enableStructures),
      enabledStructures: req.body?.enabledStructures || null,
      structureLookback: req.body?.structureLookback ?? 20,
      structureEngine: req.body?.structureEngine || 'v3',
      qiExpiryBars: req.body?.qiExpiryBars ?? null,
      qiCostBps: req.body?.qiCostBps ?? 0,
      historyBars: req.body?.historyBars ?? null,
      outDir: req.body?.outDir || null,
    });

    res.json(result);
  } catch (error) {
    res.status(400).json({
      success: false,
      error: error.message,
    });
  }
});

// ============================================================
// MODEL DETAILS API
// ============================================================

app.get('/api/lab/models/:id', (req, res) => {
  const model = labManager.models.get(req.params.id);

  if (!model) {
    return res.status(404).json({
      error: 'Model not found',
    });
  }

  res.json(model.toJSON());
});

// ============================================================
// UNKNOWN API ROUTES
// ============================================================

app.use('/api', (req, res) => {
  res.status(404).json({
    error: `Unknown API route: ${req.method} ${req.originalUrl}`,
  });
});

// ============================================================
// SHUTDOWN
// ============================================================

let shuttingDown = false;

async function shutdown(signal) {
  if (shuttingDown) return;

  shuttingDown = true;

  console.log(`[Lab] ${signal} received; closing services...`);

  try {
    labManager.stopLive();

    for (const timeframe of [...dashboardStreams.keys()]) {
      const stream = dashboardStreams.get(timeframe);

      if (stream) {
        stream.references = 1;
        stopDashboardStream(timeframe);
      }
    }

    marketBridge.close();
  } catch (error) {
    console.warn('[Lab Shutdown] Cleanup error:', error.message);
  }

  await new Promise((resolve) => {
    server.close(() => resolve());
    setTimeout(resolve, 1500);
  });

  await new Promise((resolve) => {
    db.close((error) => {
      if (error) {
        console.warn('[Lab Shutdown] Database close:', error.message);
      }

      resolve();
    });
  });
}

process.once('SIGINT', () => {
  shutdown('SIGINT')
    .finally(() => process.exit(0));
});

process.once('SIGTERM', () => {
  shutdown('SIGTERM')
    .finally(() => process.exit(0));
});

// ============================================================
// STARTUP
// ============================================================

async function startup() {
  console.log('\n🔬 Market Physics Strategy Lab');
  console.log('════════════════════════════════════════════\n');

  await labManager.saveAllConfigs();

  const { listenWithRetry } = require('./port_listen');

  await listenWithRetry(
    server,
    PORT,
    () => {
      console.log(`\n📡 Lab Server: http://localhost:${PORT}`);
      console.log(`🔌 WebSocket: ws://localhost:${PORT}`);
      console.log('📊 Database: strategy_lab.db');
      console.log('🔗 Live candles: central trader relay');
      console.log('✨ Ready! Visit /StrategyLabManager.html to start\n');
    },
    'LAB'
  );
}

startup().catch((error) => {
  console.error('[Lab Startup] Failed:', error);
  process.exitCode = 1;
});

// Exported for tests and tooling; requiring this file still starts the
// lab server via startup() above (lab_server.js depends on that).
module.exports = {
  StrategyLabModel,
  StrategyLabManager,
  labManager,
  normalizeCandle,
};