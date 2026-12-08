'use strict';

/**
 * Quantitative Intelligence bridge — Track A event contract.
 *
 * Normalizes candidate signals from the existing strategy engines into
 * the QI event schema consumed by the Python research pipeline.
 *
 * This module is observational only: it must be called at the actual
 * signal-generation point, must not change whether a strategy accepts a
 * setup, and must not wait for an order fill.
 *
 * Contract mirror: quantitative_intelligence/data/contracts.py
 */

const QI_FEATURE_VERSION = '1.0';

// Bars used as the labeling horizon when a strategy has no natural
// expiry. This is metadata for the Triple-Barrier benchmark only — it
// does NOT change the strategy's exit mechanics.
const QI_DEFAULT_EXPIRY_BARS = 288;

function normalizeSide(side) {
  if (side === 'long' || side === 'bullish') return 1;
  if (side === 'short' || side === 'bearish') return -1;
  const n = Number(side);
  if (n === 1 || n === -1) return n;
  throw new Error(`Candidate side must be long or short, got: ${side}`);
}

function normalizeQICandidate({
  eventId,
  timestamp,
  symbol,
  timeframe,
  eventBarIdx,
  strategyId,
  side,
  entryPrice,
  stopPrice,
  targetPrice,
  expiryBars = QI_DEFAULT_EXPIRY_BARS,
  totalCostBps = 0,
  regimeProbabilities = {},
  structure = {},
  smc = {},
  strategyDiagnostics = {},
  featureVersion = QI_FEATURE_VERSION,
}) {
  const normalizedSide = normalizeSide(side);

  const event = {
    event_id: String(eventId),
    timestamp: new Date(timestamp).toISOString(),
    symbol: String(symbol),
    timeframe: String(timeframe),

    event_bar_idx: Number(eventBarIdx),
    strategy_id: String(strategyId),
    side: normalizedSide,

    entry_price: Number(entryPrice),
    stop_price: Number(stopPrice),
    target_price: Number(targetPrice),
    expiry_bars: Number(expiryBars),

    total_cost_bps: Number(totalCostBps),

    regime_probabilities: regimeProbabilities || {},
    structure: structure || {},
    smc: smc || {},
    strategy_diagnostics: strategyDiagnostics || {},

    feature_version: String(featureVersion),
  };

  if (!event.event_id || event.event_id === 'undefined') {
    throw new Error('Candidate requires a unique event ID');
  }

  if (![1, -1].includes(event.side)) {
    throw new Error('Candidate side must be long or short');
  }

  const numericValues = [
    event.event_bar_idx,
    event.entry_price,
    event.stop_price,
    event.target_price,
    event.expiry_bars,
    event.total_cost_bps,
  ];

  if (!numericValues.every(Number.isFinite)) {
    throw new Error('Invalid numeric candidate field');
  }

  if (
    event.entry_price <= 0 ||
    event.stop_price <= 0 ||
    event.target_price <= 0 ||
    event.expiry_bars <= 0 ||
    event.total_cost_bps < 0
  ) {
    throw new Error('Invalid candidate parameters');
  }

  return event;
}

/**
 * QIEventRecorder — collects normalized candidate events and actual
 * execution outcomes for later export. Dedupes events by event_id so
 * repeated detectSignals() passes (live mode rebuilds signals per
 * candle) do not duplicate candidates.
 */
class QIEventRecorder {
  constructor({ symbol = 'BTCUSDT', featureVersion = QI_FEATURE_VERSION } = {}) {
    this.symbol = symbol;
    this.featureVersion = featureVersion;
    this._events = new Map();   // event_id -> event
    this._outcomes = new Map(); // event_id -> outcome
    this._order = [];
  }

  recordEvent(event) {
    if (!event || !event.event_id) return null;
    if (!this._events.has(event.event_id)) {
      this._events.set(event.event_id, event);
      this._order.push(event.event_id);
    }
    return event;
  }

  recordOutcome(outcome) {
    if (!outcome || !outcome.event_id) return null;
    this._outcomes.set(outcome.event_id, outcome);
    return outcome;
  }

  events() {
    return this._order.map((id) => this._events.get(id));
  }

  outcomes() {
    return [...this._outcomes.values()];
  }

  reset() {
    this._events.clear();
    this._outcomes.clear();
    this._order = [];
  }
}

module.exports = {
  QI_FEATURE_VERSION,
  QI_DEFAULT_EXPIRY_BARS,
  normalizeQICandidate,
  QIEventRecorder,
};
