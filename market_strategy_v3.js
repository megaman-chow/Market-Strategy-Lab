'use strict';

/**
 * Market Structure Intelligence Engine V3
 *
 * Design goals
 * - Causal, candle-by-candle processing: no event may use information from a
 *   candle later than its confirmationIndex.
 * - Stateful structure: swings, protected levels, breaks and price-delivery
 *   zones persist and have explicit lifecycles.
 * - Deterministic replay: the same closed-candle stream produces the same
 *   event stream in historical and incremental modes.
 * - SMC/ICT-style vocabulary, with quantitative evidence used as filters and
 *   context rather than pretending that heuristic scores are probabilities.
 *
 * CommonJS:
 *   const { MarketStructureEngine } = require('./market_strategy_v3');
 *   const engine = new MarketStructureEngine(candles);
 *   const result = engine.processAll();
 *
 * Streaming:
 *   const engine = new MarketStructureEngine([]);
 *   const result = engine.appendCandle(closedCandle);
 */

const SCALE_ORDER = Object.freeze({ minor: 1, internal: 2, intermediate: 3, major: 4 });

const defaultV3Params = Object.freeze({
  atrPeriod: 14,
  volumePeriod: 20,
  swingScales: {
    major: { sensitivity: 10, minATR: 1.8 },
    intermediate: { sensitivity: 7, minATR: 1.0 },
    internal: { sensitivity: 4, minATR: 0.55 },
    minor: { sensitivity: 2, minATR: 0.25 }
  },
  // The pivot is not known until all right-side candles have closed.
  minPivotDisplacementATR: 0.25,
  minDisplacementATR: 0.45,
  requireBodyClose: true,
  requireVolumeConfirmation: false,
  minVolumeRatio: 1.15,
  protectedLevelMinAge: 2,
  equalLevelToleranceATR: 0.18,
  minEqualLevelTouches: 2,
  sweepWickRatio: 0.35,
  dealingRangeLookback: 120,
  premiumThreshold: 0.70,
  discountThreshold: 0.30,
  srATRMultiplier: 0.45,
  minSRTouches: 2,
  maxStructureAge: 250,
  fvgMinGapATR: 0.15,
  zoneBaseLookback: 4,
  zoneMaxBaseATR: 2.2,
  minZoneDisplacementATR: 1.25,
  minZoneVolumeRatio: 1.15,
  maxEvents: 2000,
  maxZones: 500,
  maxSwings: 2000,
  mode: 'historical'
});

function isFiniteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value);
}

function clamp(value, min = 0, max = 1) {
  return Math.max(min, Math.min(max, value));
}

function mean(values) {
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function median(values) {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function clonePlain(value) {
  if (value === null || value === undefined) return value;
  if (Array.isArray(value)) return value.map(clonePlain);
  if (typeof value !== 'object') return value;
  const output = {};
  for (const [key, item] of Object.entries(value)) {
    if (key === 'swingBroken' || key === 'swing') {
      output[key] = item && typeof item.toJSON === 'function' ? item.toJSON() : clonePlain(item);
    } else if (item && typeof item.toJSON === 'function') {
      output[key] = item.toJSON();
    } else {
      output[key] = clonePlain(item);
    }
  }
  return output;
}

function normalizeTimestamp(value, fallback) {
  if (value === undefined || value === null) return fallback;
  if (value instanceof Date) return value.getTime();
  if (typeof value === 'string') {
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? parsed : value;
  }
  return value;
}

function normalizeCandle(candle, index) {
  if (!candle || typeof candle !== 'object') {
    throw new TypeError(`Candle at index ${index} must be an object`);
  }

  const open = Number(candle.open);
  const high = Number(candle.high);
  const low = Number(candle.low);
  const close = Number(candle.close);
  const volume = candle.volume === undefined || candle.volume === null ? 0 : Number(candle.volume);

  if (![open, high, low, close].every(Number.isFinite)) {
    throw new TypeError(`Candle ${index} has invalid OHLC values`);
  }
  if (high < low || high < Math.max(open, close) || low > Math.min(open, close)) {
    throw new RangeError(`Candle ${index} has inconsistent OHLC values`);
  }
  if (!Number.isFinite(volume) || volume < 0) {
    throw new TypeError(`Candle ${index} has invalid volume`);
  }

  return {
    ...candle,
    open,
    high,
    low,
    close,
    volume,
    timestamp: normalizeTimestamp(
      candle.timestamp ?? candle.time ?? candle.openTime ?? candle.closeTime,
      index
    ),
    index
  };
}

class MarketEvent {
  constructor(type, originTimestamp, data = {}, metadata = {}) {
    this.id = metadata.id || `${type}:${String(originTimestamp)}:${data.direction || 'na'}`;
    this.type = type;
    this.originTimestamp = originTimestamp;
    this.originIndex = metadata.originIndex ?? null;
    this.data = data;
    this.status = 'confirmed';
    this.confirmationTimestamp = metadata.confirmationTimestamp ?? originTimestamp;
    this.confirmationIndex = metadata.confirmationIndex ?? this.originIndex;
    this.detectionTimestamp = metadata.detectionTimestamp ?? this.confirmationTimestamp;
    this.invalidationTimestamp = null;
    this.invalidationIndex = null;
    this.context = {
      previousTrend: null,
      newTrend: null,
      displacement: data.displacement ?? null,
      volumeRatio: data.volumeRatio ?? null,
      volumeConfirmed: Boolean(data.volumeConfirmed),
      liquiditySweep: type === 'SWEEP',
      premiumDiscount: null,
      ...metadata.context
    };
    // This is a heuristic evidence score, not a win probability.
    this.confidence = clamp(metadata.confidence ?? 0.5);
    this.evidence = metadata.evidence || {};
  }

  invalidate(timestamp, index = null, reason = null) {
    if (this.status === 'invalidated') return;
    this.status = 'invalidated';
    this.invalidationTimestamp = timestamp;
    this.invalidationIndex = index;
    if (reason) this.invalidationReason = reason;
  }

  expire(timestamp, index = null) {
    if (this.status !== 'confirmed') return;
    this.status = 'expired';
    this.invalidationTimestamp = timestamp;
    this.invalidationIndex = index;
  }

  toJSON() {
    return {
      id: this.id,
      type: this.type,
      originTimestamp: this.originTimestamp,
      originIndex: this.originIndex,
      status: this.status,
      confirmationTimestamp: this.confirmationTimestamp,
      confirmationIndex: this.confirmationIndex,
      detectionTimestamp: this.detectionTimestamp,
      invalidationTimestamp: this.invalidationTimestamp,
      invalidationIndex: this.invalidationIndex,
      invalidationReason: this.invalidationReason || null,
      data: clonePlain(this.data),
      context: clonePlain(this.context),
      confidence: this.confidence,
      evidence: clonePlain(this.evidence)
    };
  }
}

class SwingPoint {
  constructor(index, price, type, scale, atr, metadata = {}) {
    this.id = metadata.id || `swing:${scale}:${type}:${index}`;
    this.index = index;
    this.price = price;
    this.type = type;
    this.scale = scale;
    this.atr = atr;
    this.originTimestamp = metadata.originTimestamp ?? index;
    this.confirmationIndex = metadata.confirmationIndex ?? null;
    this.confirmationTimestamp = metadata.confirmationTimestamp ?? null;
    this.isConfirmed = false;
    this.displacement = metadata.displacement ?? 0;
    this.volumeAtPivot = metadata.volumeAtPivot ?? 0;
    this.brokenBy = null;
    this.status = 'candidate';
  }

  confirm(index, timestamp) {
    this.isConfirmed = true;
    this.status = 'confirmed';
    this.confirmationIndex = index;
    this.confirmationTimestamp = timestamp;
  }

  toJSON() {
    return {
      id: this.id,
      index: this.index,
      price: this.price,
      type: this.type,
      scale: this.scale,
      atr: this.atr,
      originTimestamp: this.originTimestamp,
      confirmationIndex: this.confirmationIndex,
      confirmationTimestamp: this.confirmationTimestamp,
      isConfirmed: this.isConfirmed,
      displacement: this.displacement,
      volumeAtPivot: this.volumeAtPivot,
      brokenBy: this.brokenBy,
      status: this.status
    };
  }
}

class ProtectedLevel {
  constructor(swing, role) {
    this.id = `protected:${role}:${swing.id}`;
    this.swing = swing;
    this.role = role;
    this.status = 'active'; // active | broken | superseded
    this.broken = false; // compatibility property
    this.brokenIndex = null;
    this.brokenTimestamp = null;
    this.brokenBy = null;
    this.createdIndex = swing.confirmationIndex;
    this.createdTimestamp = swing.confirmationTimestamp;
  }

  break(index, timestamp, event) {
    if (this.status !== 'active') return;
    this.status = 'broken';
    this.broken = true;
    this.brokenIndex = index;
    this.brokenTimestamp = timestamp;
    this.brokenBy = event ? event.id : null;
  }

  supersede() {
    if (this.status === 'active') this.status = 'superseded';
  }

  toJSON() {
    return {
      id: this.id,
      swing: this.swing.toJSON(),
      role: this.role,
      status: this.status,
      broken: this.broken,
      brokenIndex: this.brokenIndex,
      brokenTimestamp: this.brokenTimestamp,
      brokenBy: this.brokenBy,
      createdIndex: this.createdIndex,
      createdTimestamp: this.createdTimestamp
    };
  }
}

class MarketStructureEngine {
  constructor(candles = [], options = {}) {
    if (!Array.isArray(candles)) throw new TypeError('candles must be an array');
    this.options = {
      ...defaultV3Params,
      ...options,
      swingScales: {
        ...defaultV3Params.swingScales,
        ...(options.swingScales || {})
      }
    };
    this.mode = this.options.mode || 'historical';
    this.candles = candles.map((candle, index) => normalizeCandle(candle, index));
    this.indicators = { atr: [], trueRange: [], volMA: [] };
    this._swingKeys = new Set();
    this._eventIds = new Set();
    this._brokenSwingIds = new Set();
    this._sweptPoolIds = new Set();
    this._zoneIds = new Set();
    this.resetState();
    this.calculateIndicators();
  }

  resetState() {
    this.swings = [];
    this.protectedLevels = [];
    this.events = [];
    this.eventSequence = [];
    this.currentIndex = -1;
    this.lastProcessedIndex = -1;
    this.currentTrend = 'neutral';
    this.externalTrend = 'neutral';
    this.internalTrend = 'neutral';
    this.transitionState = 'none';
    this.marketState = 'neutral';
    this.marketRegime = 'neutral';
    this.dealingRange = null;
    this.fvgGaps = [];
    this.supplyDemandZones = [];
    this.orderBlocks = [];
    this.rejections = [];
    this.trendlines = [];
    this.volatilityRegime = null;
    this.structureBreaks = [];
    this.liquidityPools = [];
    this.supportResistance = [];
    this.multiTimeframeAnalysis = null;
    this.confidenceCalibration = {
      historicalAccuracy: null,
      recentAccuracy: null,
      totalPredictions: 0,
      correctPredictions: 0,
      note: 'No calibrated probability model is included; event confidence is heuristic.'
    };
    this.validationMetrics = {};
    this._swingKeys = new Set();
    this._eventIds = new Set();
    this._brokenSwingIds = new Set();
    this._sweptPoolIds = new Set();
    this._zoneIds = new Set();
  }

  calculateIndicators() {
    this.indicators = { atr: [], trueRange: [], volMA: [] };
    let rollingVolume = 0;
    const period = Math.max(1, Number(this.options.atrPeriod) || 14);
    const volumePeriod = Math.max(1, Number(this.options.volumePeriod) || 20);

    for (let i = 0; i < this.candles.length; i += 1) {
      this._calculateIndicatorAt(i, rollingVolume, period, volumePeriod);
      if (i >= volumePeriod) rollingVolume -= this.candles[i - volumePeriod].volume || 0;
      rollingVolume += this.candles[i].volume || 0;
    }

    return this.indicators;
  }

  _calculateIndicatorAt(index, rollingVolumeBefore = null, period = null, volumePeriod = null) {
    const c = this.candles[index];
    const atrPeriod = period || Math.max(1, Number(this.options.atrPeriod) || 14);
    const volPeriod = volumePeriod || Math.max(1, Number(this.options.volumePeriod) || 20);
    const previous = index > 0 ? this.candles[index - 1] : null;
    const tr = previous
      ? Math.max(c.high - c.low, Math.abs(c.high - previous.close), Math.abs(c.low - previous.close))
      : c.high - c.low;
    this.indicators.trueRange[index] = tr;

    let atr;
    if (index < atrPeriod) {
      atr = mean(this.indicators.trueRange.slice(0, index + 1));
    } else if (index === atrPeriod) {
      atr = mean(this.indicators.trueRange.slice(index - atrPeriod + 1, index + 1));
    } else {
      atr = ((this.indicators.atr[index - 1] * (atrPeriod - 1)) + tr) / atrPeriod;
    }
    this.indicators.atr[index] = atr;

    const start = Math.max(0, index - volPeriod + 1);
    const volumeWindow = this.candles.slice(start, index + 1).map(item => item.volume || 0);
    const volMA = mean(volumeWindow);
    this.indicators.volMA[index] = volMA;
    c.atr = atr;
    c.volMA = volMA;
    c.index = index;
    return { atr, trueRange: tr, volMA };
  }

  appendCandle(candle, options = {}) {
    const index = this.candles.length;
    const normalized = normalizeCandle(candle, index);
    this.candles.push(normalized);
    this._calculateIndicatorAt(index);
    if (options.process === false) return normalized;
    return this.processUpTo(index);
  }

  _timestamp(index) {
    return this.candles[index]?.timestamp ?? index;
  }

  _candle(index) {
    return this.candles[index] || null;
  }

  _atr(index) {
    return this.indicators.atr[index] || 0;
  }

  _volumeRatio(index) {
    const candle = this._candle(index);
    const average = this.indicators.volMA[index] || 0;
    if (!candle || average <= 0) return 0;
    return candle.volume / average;
  }

  _event(type, index, data, evidence = {}) {
    const timestamp = this._timestamp(index);
    const levelKey = data.levelId || data.swingId || data.poolId || data.zoneId || 'na';
    const id = `${type}:${data.direction || 'na'}:${levelKey}:${index}`;
    if (this._eventIds.has(id)) return null;

    const displacementScore = clamp((Number(data.displacement) || 0) / 2.0);
    const volumeScore = clamp(((Number(data.volumeRatio) || 0) - 1) / 1.5);
    const wickScore = clamp(Number(data.wickRatio) || 0);
    const contextBonus = evidence.liquiditySweep ? 0.08 : 0;
    const score = clamp(
      0.35 + displacementScore * 0.30 + volumeScore * 0.15 + wickScore * 0.12 + contextBonus
    );

    const event = new MarketEvent(type, timestamp, data, {
      id,
      originIndex: index,
      confirmationIndex: index,
      confirmationTimestamp: timestamp,
      detectionTimestamp: timestamp,
      confidence: score,
      evidence
    });
    event.context.previousTrend = this.currentTrend;
    event.context.newTrend = data.direction || this.currentTrend;
    event.context.premiumDiscount = this.getPremiumDiscountZone(this._candle(index)?.close);
    this.events.push(event);
    this._eventIds.add(id);
    if (this.events.length > this.options.maxEvents) this.events.splice(0, this.events.length - this.options.maxEvents);
    return event;
  }

  _pivotAt(pivotIndex, sensitivity, type) {
    const pivot = this._candle(pivotIndex);
    if (!pivot || pivotIndex - sensitivity < 0 || pivotIndex + sensitivity >= this.candles.length) return false;
    const price = type === 'high' ? pivot.high : pivot.low;

    for (let j = pivotIndex - sensitivity; j <= pivotIndex + sensitivity; j += 1) {
      if (j === pivotIndex) continue;
      const other = this._candle(j);
      if (!other) return false;
      if (type === 'high' && other.high >= price) return false;
      if (type === 'low' && other.low <= price) return false;
    }
    return true;
  }

  _pivotDisplacement(pivotIndex, type, confirmationIndex) {
    const pivot = this._candle(pivotIndex);
    const atr = this._atr(pivotIndex) || this._atr(confirmationIndex) || 0;
    if (!pivot || atr <= 0) return 0;
    let excursion = 0;
    for (let i = pivotIndex + 1; i <= confirmationIndex; i += 1) {
      const candle = this._candle(i);
      if (!candle) continue;
      const move = type === 'high' ? pivot.high - candle.low : candle.high - pivot.low;
      excursion = Math.max(excursion, move);
    }
    return excursion / atr;
  }

  _confirmPivotsAt(index) {
    const created = [];
    for (const [scale, config] of Object.entries(this.options.swingScales)) {
      const sensitivity = Math.max(1, Math.floor(Number(config.sensitivity) || 1));
      const pivotIndex = index - sensitivity;
      if (pivotIndex < sensitivity) continue;

      for (const type of ['high', 'low']) {
        const key = `${scale}:${type}:${pivotIndex}`;
        if (this._swingKeys.has(key) || !this._pivotAt(pivotIndex, sensitivity, type)) continue;
        const pivotCandle = this._candle(pivotIndex);
        const displacement = this._pivotDisplacement(pivotIndex, type, index);
        const required = Math.max(
          Number(config.minATR) || 0,
          Number(this.options.minPivotDisplacementATR) || 0
        );
        if (displacement < required) continue;

        const swing = new SwingPoint(
          pivotIndex,
          type === 'high' ? pivotCandle.high : pivotCandle.low,
          type,
          scale,
          this._atr(pivotIndex),
          {
            originTimestamp: this._timestamp(pivotIndex),
            displacement,
            volumeAtPivot: pivotCandle.volume || 0
          }
        );
        swing.confirm(index, this._timestamp(index));
        this.swings.push(swing);
        this._swingKeys.add(key);
        created.push(swing);
      }
    }

    this.swings.sort((a, b) => a.index - b.index || SCALE_ORDER[a.scale] - SCALE_ORDER[b.scale]);
    if (this.swings.length > this.options.maxSwings) {
      const removed = this.swings.splice(0, this.swings.length - this.options.maxSwings);
      for (const swing of removed) this._swingKeys.delete(`${swing.scale}:${swing.type}:${swing.index}`);
    }
    return created;
  }

  _confirmedSwings(upToIndex = this.currentIndex, options = {}) {
    return this.swings.filter(swing =>
      swing.isConfirmed &&
      swing.confirmationIndex <= upToIndex &&
      (options.excludeCurrentConfirmation ? swing.confirmationIndex < upToIndex : true)
    );
  }

  _chooseStructuralScale(swings) {
    const available = Object.keys(this.options.swingScales).sort((a, b) => SCALE_ORDER[b] - SCALE_ORDER[a]);
    for (const scale of available) {
      const items = swings.filter(swing => swing.scale === scale);
      const highs = items.filter(swing => swing.type === 'high');
      const lows = items.filter(swing => swing.type === 'low');
      if (highs.length >= 2 && lows.length >= 2) return scale;
    }
    return available[available.length - 1] || 'minor';
  }

  _latestOfType(swings, type, scale = null) {
    const selected = swings.filter(swing => swing.type === type && (!scale || swing.scale === scale));
    return selected.length ? selected[selected.length - 1] : null;
  }

  _latestTwoOfType(swings, type, scale = null) {
    const selected = swings.filter(swing => swing.type === type && (!scale || swing.scale === scale));
    return selected.slice(-2);
  }

  determineTrend(swings = this._confirmedSwings()) {
    if (!swings.length) return 'neutral';
    const scale = this._chooseStructuralScale(swings);
    const [previousHigh, currentHigh] = this._latestTwoOfType(swings, 'high', scale);
    const [previousLow, currentLow] = this._latestTwoOfType(swings, 'low', scale);
    if (!previousHigh || !currentHigh || !previousLow || !currentLow) return 'neutral';

    const higherHigh = currentHigh.price > previousHigh.price;
    const higherLow = currentLow.price > previousLow.price;
    const lowerHigh = currentHigh.price < previousHigh.price;
    const lowerLow = currentLow.price < previousLow.price;

    if (higherHigh && higherLow) return 'bullish';
    if (lowerHigh && lowerLow) return 'bearish';
    return 'neutral';
  }

  _updateStructuralTrend(index) {
    const known = this._confirmedSwings(index);
    this.externalTrend = this.determineTrend(known.filter(s => s.scale === 'major'));
    this.internalTrend = this.determineTrend(known.filter(s => s.scale === 'internal' || s.scale === 'minor'));
    const derived = this.determineTrend(known);
    if (derived !== 'neutral') this.currentTrend = derived;

    if (this.transitionState !== 'none' && derived === this.transitionState) {
      this.transitionState = 'none';
    }
    this._updateProtectedLevels(known, derived);
  }

  _updateProtectedLevels(knownSwings, trend) {
    if (trend !== 'bullish' && trend !== 'bearish') return;
    const scale = this._chooseStructuralScale(knownSwings);
    const type = trend === 'bullish' ? 'low' : 'high';
    const [previous, latest] = this._latestTwoOfType(knownSwings, type, scale);
    if (!previous || !latest) return;

    const isProtected = trend === 'bullish'
      ? latest.price > previous.price
      : latest.price < previous.price;
    if (!isProtected) return;

    const role = trend === 'bullish' ? 'protected_low' : 'protected_high';
    const id = `protected:${role}:${latest.id}`;
    if (this.protectedLevels.some(level => level.id === id)) return;

    // Newer higher-low/lower-high replaces the previous active protected pivot.
    for (const level of this.protectedLevels) {
      if (level.role === role && level.status === 'active') level.supersede();
    }
    this.protectedLevels.push(new ProtectedLevel(latest, role));
  }

  identifyProtectedLevels() {
    // Compatibility method: state is updated incrementally by processUpTo.
    return this.protectedLevels;
  }

  _activeProtectedLevel(role = null) {
    const active = this.protectedLevels.filter(level =>
      level.status === 'active' && (!role || level.role === role)
    );
    return active.length ? active[active.length - 1] : null;
  }

  _latestUnbrokenSwing(type, index) {
    const known = this._confirmedSwings(index, { excludeCurrentConfirmation: true });
    const candidates = known.filter(swing =>
      swing.type === type &&
      !this._brokenSwingIds.has(swing.id) &&
      index - swing.confirmationIndex <= this.options.maxStructureAge
    );
    return candidates.length ? candidates[candidates.length - 1] : null;
  }

  _breakDisplacement(candle, levelPrice, direction, atr) {
    if (atr <= 0) return 0;
    const distance = direction === 'bullish' ? candle.close - levelPrice : levelPrice - candle.close;
    return distance / atr;
  }

  _isBodyBreak(candle, levelPrice, direction) {
    if (!this.options.requireBodyClose) {
      return direction === 'bullish' ? candle.high > levelPrice : candle.low < levelPrice;
    }
    return direction === 'bullish' ? candle.close > levelPrice : candle.close < levelPrice;
  }

  _detectStructuralBreaks(index) {
    const candle = this._candle(index);
    const atr = this._atr(index);
    if (!candle || atr <= 0) return [];
    const produced = [];
    const activeProtected = this._activeProtectedLevel();

    // A break of the active protected pivot is the primary CHoCH trigger.
    if (activeProtected && index - activeProtected.createdIndex >= this.options.protectedLevelMinAge) {
      const direction = activeProtected.role === 'protected_low' ? 'bearish' : 'bullish';
      const broken = this._isBodyBreak(candle, activeProtected.swing.price, direction);
      if (broken) {
        const displacement = this._breakDisplacement(candle, activeProtected.swing.price, direction, atr);
        if (displacement >= this.options.minDisplacementATR) {
          const event = this._event('CHoCH', index, {
            direction,
            levelId: activeProtected.id,
            brokenLevel: activeProtected.swing.price,
            swingId: activeProtected.swing.id,
            scale: activeProtected.swing.scale,
            displacement,
            volumeRatio: this._volumeRatio(index),
            closePrice: candle.close
          }, { structuralBreak: true });
          if (event) {
            activeProtected.break(index, this._timestamp(index), event);
            activeProtected.swing.brokenBy = event.id;
            this._brokenSwingIds.add(activeProtected.swing.id);
            this.transitionState = direction;
            produced.push(event);
          }
        }
      }
    }

    // A protected-level break is already the structural reversal signal for
    // this candle. Do not stack a second BOS/MSS event on the same break.
    if (produced.some(event => event.type === 'CHoCH')) return produced;

    // If no protected pivot was broken, evaluate continuation BOS levels.
    const bullishHigh = this._latestUnbrokenSwing('high', index);
    const bearishLow = this._latestUnbrokenSwing('low', index);
    const candidates = [];
    if (bullishHigh && this._isBodyBreak(candle, bullishHigh.price, 'bullish')) {
      const displacement = this._breakDisplacement(candle, bullishHigh.price, 'bullish', atr);
      if (displacement >= this.options.minDisplacementATR) candidates.push({ swing: bullishHigh, direction: 'bullish', displacement });
    }
    if (bearishLow && this._isBodyBreak(candle, bearishLow.price, 'bearish')) {
      const displacement = this._breakDisplacement(candle, bearishLow.price, 'bearish', atr);
      if (displacement >= this.options.minDisplacementATR) candidates.push({ swing: bearishLow, direction: 'bearish', displacement });
    }

    for (const candidate of candidates) {
      if (produced.some(event => event.data.direction !== candidate.direction)) continue;
      const trendOpposes = this.currentTrend !== 'neutral' && this.currentTrend !== candidate.direction;
      const type = trendOpposes ? 'MSS' : 'BOS';
      const volumeRatio = this._volumeRatio(index);
      const volumeConfirmed = volumeRatio >= this.options.minVolumeRatio;
      if (this.options.requireVolumeConfirmation && !volumeConfirmed) continue;

      const event = this._event(type, index, {
        direction: candidate.direction,
        levelId: candidate.swing.id,
        swingId: candidate.swing.id,
        scale: candidate.swing.scale,
        brokenLevel: candidate.swing.price,
        displacement: candidate.displacement,
        volumeRatio,
        volumeConfirmed,
        closePrice: candle.close
      }, { structuralBreak: true, volumeConfirmed });
      if (event) {
        candidate.swing.brokenBy = event.id;
        this._brokenSwingIds.add(candidate.swing.id);
        if (type === 'MSS') this.transitionState = candidate.direction;
        produced.push(event);
      }
    }
    return produced;
  }

  _buildLiquidityPools(index) {
    const known = this._confirmedSwings(index, { excludeCurrentConfirmation: true });
    const toleranceATR = Number(this.options.equalLevelToleranceATR) || 0.18;
    const pools = [];
    for (const type of ['high', 'low']) {
      const swings = known.filter(s => s.type === type && index - s.confirmationIndex <= this.options.maxStructureAge);
      const used = new Set();
      for (let i = 0; i < swings.length; i += 1) {
        if (used.has(swings[i].id)) continue;
        const group = [swings[i]];
        for (let j = i + 1; j < swings.length; j += 1) {
          if (used.has(swings[j].id)) continue;
          const referenceATR = Math.max(swings[i].atr || 0, swings[j].atr || 0, this._atr(index));
          const tolerance = referenceATR * toleranceATR;
          if (Math.abs(swings[j].price - swings[i].price) <= tolerance) {
            group.push(swings[j]);
            used.add(swings[j].id);
          }
        }
        if (group.length < this.options.minEqualLevelTouches) continue;
        group.forEach(swing => used.add(swing.id));
        const price = median(group.map(swing => swing.price));
        const last = group[group.length - 1];
        pools.push({
          id: `pool:${type}:${group.map(s => s.id).sort().join('|')}`,
          type,
          price,
          index: Math.max(...group.map(s => s.index)),
          confirmationIndex: Math.max(...group.map(s => s.confirmationIndex)),
          touches: group.length,
          swingIds: group.map(s => s.id),
          lastScale: last.scale
        });
      }
    }
    this.liquidityPools = pools;
    return pools;
  }

  _detectSweeps(index) {
    const candle = this._candle(index);
    if (!candle) return [];
    const events = [];
    const pools = this._buildLiquidityPools(index);
    const range = candle.high - candle.low;
    if (range <= 0) return events;

    for (const pool of pools) {
      if (index <= pool.confirmationIndex || this._sweptPoolIds.has(pool.id)) continue;
      let direction = null;
      let wickSize = 0;
      if (pool.type === 'high' && candle.high > pool.price && candle.close < pool.price) {
        direction = 'bearish';
        wickSize = candle.high - Math.max(candle.open, candle.close);
      } else if (pool.type === 'low' && candle.low < pool.price && candle.close > pool.price) {
        direction = 'bullish';
        wickSize = Math.min(candle.open, candle.close) - candle.low;
      }
      if (!direction) continue;
      const wickRatio = wickSize / range;
      if (wickRatio < this.options.sweepWickRatio) continue;

      const event = this._event('SWEEP', index, {
        direction,
        poolId: pool.id,
        liquidityType: pool.type === 'high' ? 'buy_side' : 'sell_side',
        liquidityPrice: pool.price,
        touches: pool.touches,
        wickRatio,
        closePrice: candle.close
      }, { liquiditySweep: true });
      if (event) {
        this._sweptPoolIds.add(pool.id);
        events.push(event);
      }
    }
    return events;
  }

  _updateFvgZones(index) {
    const candle = this._candle(index);
    if (!candle) return;
    for (const gap of this.fvgGaps) {
      if (gap.status !== 'active' || index <= gap.formationIndex) continue;
      if (gap.direction === 'bullish') {
        if (candle.low <= gap.lower) {
          gap.fillFraction = 1;
          gap.status = 'filled';
          gap.filledIndex = index;
          gap.mitigationState = 'full';
        } else if (candle.low < gap.upper) {
          const fraction = (gap.upper - candle.low) / (gap.upper - gap.lower);
          gap.fillFraction = Math.max(gap.fillFraction, clamp(fraction));
          gap.status = 'partially_mitigated';
          gap.mitigationState = 'partial';
          gap.lastMitigationIndex = index;
        }
        if (candle.close < gap.lower) {
          gap.status = 'invalidated';
          gap.invalidatedIndex = index;
        }
      } else {
        if (candle.high >= gap.upper) {
          gap.fillFraction = 1;
          gap.status = 'filled';
          gap.filledIndex = index;
          gap.mitigationState = 'full';
        } else if (candle.high > gap.lower) {
          const fraction = (candle.high - gap.lower) / (gap.upper - gap.lower);
          gap.fillFraction = Math.max(gap.fillFraction, clamp(fraction));
          gap.status = 'partially_mitigated';
          gap.mitigationState = 'partial';
          gap.lastMitigationIndex = index;
        }
        if (candle.close > gap.upper) {
          gap.status = 'invalidated';
          gap.invalidatedIndex = index;
        }
      }
    }
  }

  _detectFvgAt(index) {
    if (index < 2) return null;
    const first = this._candle(index - 2);
    const third = this._candle(index);
    const atr = this._atr(index);
    if (!first || !third || atr <= 0) return null;

    let direction;
    let lower;
    let upper;
    if (third.low > first.high) {
      direction = 'bullish';
      lower = first.high;
      upper = third.low;
    } else if (third.high < first.low) {
      direction = 'bearish';
      lower = third.high;
      upper = first.low;
    } else {
      return null;
    }

    const gapATR = (upper - lower) / atr;
    if (gapATR < this.options.fvgMinGapATR) return null;
    const id = `fvg:${direction}:${index}:${lower}:${upper}`;
    if (this._zoneIds.has(id)) return null;
    const zone = {
      id,
      type: 'FVG',
      direction,
      lower,
      upper,
      high: upper,
      low: lower,
      formationIndex: index,
      formationTimestamp: this._timestamp(index),
      originIndex: index,
      gapATR,
      status: 'active',
      mitigationState: 'untouched',
      fillFraction: 0,
      lastMitigationIndex: null,
      filledIndex: null,
      invalidatedIndex: null
    };
    this.fvgGaps.push(zone);
    this._zoneIds.add(id);
    const event = this._event('FVG', index, {
      direction,
      zoneId: id,
      lower,
      upper,
      gapATR
    }, { priceDelivery: true });
    return event;
  }

  _updatePriceZones(index) {
    const candle = this._candle(index);
    if (!candle) return;
    const update = (zone, direction, lower, upper) => {
      if (zone.status !== 'active' && zone.status !== 'partially_mitigated') return;
      const intersects = candle.low <= upper && candle.high >= lower;
      if (!intersects || index <= zone.displacementIndex) return;
      zone.retests = (zone.retests || 0) + 1;
      if (direction === 'bullish') {
        if (candle.low <= lower) zone.mitigationState = 'full';
        else zone.mitigationState = 'partial';
        if (candle.close < lower) zone.status = 'invalidated';
        else if (zone.mitigationState === 'full') zone.status = 'mitigated';
        else zone.status = 'partially_mitigated';
      } else {
        if (candle.high >= upper) zone.mitigationState = 'full';
        else zone.mitigationState = 'partial';
        if (candle.close > upper) zone.status = 'invalidated';
        else if (zone.mitigationState === 'full') zone.status = 'mitigated';
        else zone.status = 'partially_mitigated';
      }
      zone.lastRetestIndex = index;
    };

    for (const zone of this.supplyDemandZones) {
      update(zone, zone.type === 'demand' ? 'bullish' : 'bearish', zone.low, zone.high);
    }
    for (const zone of this.orderBlocks) {
      update(zone, zone.direction, zone.low, zone.high);
    }
  }

  _detectSupplyDemandAt(index) {
    const candle = this._candle(index);
    const atr = this._atr(index);
    if (!candle || atr <= 0) return null;
    const bodyATR = Math.abs(candle.close - candle.open) / atr;
    const volumeRatio = this._volumeRatio(index);
    if (bodyATR < this.options.minZoneDisplacementATR) return null;
    if (this.options.requireVolumeConfirmation && volumeRatio < this.options.minZoneVolumeRatio) return null;

    const direction = candle.close > candle.open ? 'demand' : candle.close < candle.open ? 'supply' : null;
    if (!direction) return null;
    const lookback = Math.max(2, Math.floor(this.options.zoneBaseLookback));
    const base = this.candles.slice(Math.max(0, index - lookback), index);
    if (base.length < 2) return null;
    const high = Math.max(...base.map(item => item.high));
    const low = Math.min(...base.map(item => item.low));
    if (high - low > atr * this.options.zoneMaxBaseATR) return null;

    const id = `zone:${direction}:${index}:${low}:${high}`;
    if (this._zoneIds.has(id)) return null;
    const zone = {
      id,
      type: direction,
      direction: direction === 'demand' ? 'bullish' : 'bearish',
      high,
      low,
      baseStartIndex: Math.max(0, index - lookback),
      baseEndIndex: index - 1,
      originIndex: index,
      displacementIndex: index,
      createdTimestamp: this._timestamp(index),
      strength: clamp(bodyATR / 3) * 0.65 + clamp(volumeRatio / 3) * 0.35,
      retests: 0,
      mitigationState: 'untouched',
      status: 'active'
    };
    this.supplyDemandZones.push(zone);
    this._zoneIds.add(id);
    this._event('SUPPLY_DEMAND', index, {
      direction: zone.direction,
      zoneId: id,
      zoneType: direction,
      high,
      low,
      displacement: bodyATR,
      volumeRatio
    }, { priceDelivery: true });
    return zone;
  }

  _detectOrderBlockAt(index) {
    const candle = this._candle(index);
    const atr = this._atr(index);
    if (!candle || atr <= 0) return null;
    const displacement = Math.abs(candle.close - candle.open) / atr;
    if (displacement < this.options.minZoneDisplacementATR) return null;
    const direction = candle.close > candle.open ? 'bullish' : candle.close < candle.open ? 'bearish' : null;
    if (!direction) return null;

    const lookback = Math.max(2, Math.floor(this.options.zoneBaseLookback));
    let origin = null;
    for (let i = index - 1; i >= Math.max(0, index - lookback); i -= 1) {
      const candidate = this._candle(i);
      if (!candidate) continue;
      const opposite = direction === 'bullish'
        ? candidate.close < candidate.open
        : candidate.close > candidate.open;
      if (opposite) {
        origin = { candle: candidate, index: i };
        break;
      }
    }
    if (!origin) return null;

    const id = `ob:${direction}:${origin.index}:${index}`;
    if (this._zoneIds.has(id)) return null;
    const zone = {
      id,
      type: 'ORDER_BLOCK',
      direction,
      high: origin.candle.high,
      low: origin.candle.low,
      originIndex: origin.index,
      displacementIndex: index,
      createdTimestamp: this._timestamp(index),
      strength: clamp(displacement / 2.5),
      retests: 0,
      mitigationState: 'untouched',
      status: 'active'
    };
    this.orderBlocks.push(zone);
    this._zoneIds.add(id);
    this._event('ORDER_BLOCK', index, {
      direction,
      zoneId: id,
      originIndex: origin.index,
      high: zone.high,
      low: zone.low,
      displacement
    }, { priceDelivery: true });
    return zone;
  }

  _detectRejectionAt(index) {
    const candle = this._candle(index);
    const previous = this._candle(index - 1);
    if (!candle) return [];
    const range = candle.high - candle.low;
    if (range <= 0) return [];
    const upperWick = candle.high - Math.max(candle.open, candle.close);
    const lowerWick = Math.min(candle.open, candle.close) - candle.low;
    const body = Math.abs(candle.close - candle.open);
    const results = [];

    if (lowerWick / range >= 0.55 && body / range <= 0.35) {
      results.push({ type: 'bullish_pin', index, timestamp: this._timestamp(index), price: candle.close, wickRatio: lowerWick / range });
    }
    if (upperWick / range >= 0.55 && body / range <= 0.35) {
      results.push({ type: 'bearish_pin', index, timestamp: this._timestamp(index), price: candle.close, wickRatio: upperWick / range });
    }
    if (previous && previous.close < previous.open && candle.close > candle.open && candle.open <= previous.close && candle.close >= previous.open) {
      results.push({ type: 'bullish_engulfing', index, timestamp: this._timestamp(index), price: candle.close });
    }
    if (previous && previous.close > previous.open && candle.close < candle.open && candle.open >= previous.close && candle.close <= previous.open) {
      results.push({ type: 'bearish_engulfing', index, timestamp: this._timestamp(index), price: candle.close });
    }
    this.rejections.push(...results);
    return results;
  }

  calculateDealingRange(upToIndex = this.currentIndex) {
    const known = this._confirmedSwings(upToIndex);
    const scale = this._chooseStructuralScale(known);
    const highs = known.filter(s => s.type === 'high' && s.scale === scale);
    const lows = known.filter(s => s.type === 'low' && s.scale === scale);
    const lookbackStart = Math.max(0, upToIndex - this.options.dealingRangeLookback);
    const highSwing = highs.filter(s => s.index >= lookbackStart).slice(-1)[0];
    const lowSwing = lows.filter(s => s.index >= lookbackStart).slice(-1)[0];

    let high = highSwing?.price;
    let low = lowSwing?.price;
    let source = 'confirmed_swings';
    if (!isFiniteNumber(high) || !isFiniteNumber(low) || high <= low) {
      source = 'rolling_window_fallback';
      const window = this.candles.slice(lookbackStart, upToIndex + 1);
      if (!window.length) return null;
      high = Math.max(...window.map(c => c.high));
      low = Math.min(...window.map(c => c.low));
    }

    const range = high - low;
    this.dealingRange = {
      high,
      low,
      range,
      equilibrium: (high + low) / 2,
      premiumThreshold: low + range * this.options.premiumThreshold,
      discountThreshold: low + range * this.options.discountThreshold,
      highIndex: highSwing?.index ?? null,
      lowIndex: lowSwing?.index ?? null,
      scale,
      source,
      calculatedAtIndex: upToIndex
    };
    return this.dealingRange;
  }

  getPremiumDiscountZone(price) {
    if (!this.dealingRange || !isFiniteNumber(price)) return null;
    if (price >= this.dealingRange.premiumThreshold) return 'premium';
    if (price <= this.dealingRange.discountThreshold) return 'discount';
    return 'equilibrium';
  }

  getRefinedPremiumDiscountZone(price) {
    return this.getPremiumDiscountZone(price);
  }

  clusterSupportResistance(upToIndex = this.currentIndex) {
    const swings = this._confirmedSwings(upToIndex).filter(s => upToIndex - s.index <= this.options.maxStructureAge);
    const clusters = [];
    for (const swing of swings) {
      const tolerance = Math.max(swing.atr || 0, this._atr(upToIndex)) * this.options.srATRMultiplier;
      let cluster = clusters.find(item => item.type === swing.type && Math.abs(item.level - swing.price) <= tolerance);
      if (!cluster) {
        cluster = { type: swing.type, level: swing.price, swings: [], strength: 0 };
        clusters.push(cluster);
      }
      cluster.swings.push(swing);
      const weights = cluster.swings.map(item => Math.max(0.1, SCALE_ORDER[item.scale] || 1));
      cluster.level = cluster.swings.reduce((sum, item, i) => sum + item.price * weights[i], 0) / weights.reduce((sum, weight) => sum + weight, 0);
    }

    this.supportResistance = clusters.map(cluster => {
      const lastTouchIndex = Math.max(...cluster.swings.map(s => s.index));
      const recency = clamp(1 - (upToIndex - lastTouchIndex) / this.options.maxStructureAge);
      const scaleScore = mean(cluster.swings.map(s => (SCALE_ORDER[s.scale] || 1) / 4));
      const touchScore = clamp(cluster.swings.length / 5);
      return {
        type: cluster.type,
        level: cluster.level,
        touches: cluster.swings.length,
        lastTouchIndex,
        swingIds: cluster.swings.map(s => s.id),
        strength: clamp(touchScore * 0.45 + recency * 0.30 + scaleScore * 0.25)
      };
    }).filter(cluster => cluster.touches >= this.options.minSRTouches)
      .sort((a, b) => b.strength - a.strength);
    return this.supportResistance;
  }

  clusterSupportResistanceV2(upToIndex = this.currentIndex) {
    return this.clusterSupportResistance(upToIndex);
  }

  detectStructuralTrendlines(upToIndex = this.currentIndex) {
    const known = this._confirmedSwings(upToIndex);
    const lines = [];
    for (const [type, direction] of [['low', 'bullish'], ['high', 'bearish']]) {
      const points = known.filter(s => s.type === type).slice(-2);
      if (points.length < 2) continue;
      const [a, b] = points;
      if (b.index <= a.index) continue;
      const slope = (b.price - a.price) / (b.index - a.index);
      if ((direction === 'bullish' && slope <= 0) || (direction === 'bearish' && slope >= 0)) continue;
      const line = {
        id: `trendline:${direction}:${a.id}:${b.id}`,
        type: direction,
        startIndex: a.index,
        startPrice: a.price,
        endIndex: b.index,
        endPrice: b.price,
        slope,
        anchorConfirmationIndex: Math.max(a.confirmationIndex, b.confirmationIndex),
        breakIndex: null,
        status: 'active'
      };
      for (let i = line.anchorConfirmationIndex + 1; i <= upToIndex; i += 1) {
        const candle = this._candle(i);
        const expected = line.startPrice + slope * (i - line.startIndex);
        if (direction === 'bullish' && candle.close < expected) {
          line.breakIndex = i;
          line.status = 'broken';
          break;
        }
        if (direction === 'bearish' && candle.close > expected) {
          line.breakIndex = i;
          line.status = 'broken';
          break;
        }
      }
      lines.push(line);
    }
    this.trendlines = lines;
    return lines;
  }

  calculateVolatilityRegime(upToIndex = this.currentIndex) {
    const lookback = 20;
    const values = this.indicators.atr.slice(Math.max(0, upToIndex - lookback + 1), upToIndex + 1).filter(v => v > 0);
    const avgATR = mean(values);
    const currentATR = this._atr(upToIndex);
    const ratio = avgATR > 0 ? currentATR / avgATR : 1;
    const regime = ratio > 1.5 ? 'high' : ratio < 0.7 ? 'low' : 'normal';
    this.volatilityRegime = { regime, currentATR, avgATR, ratio, lookback, calculatedAtIndex: upToIndex };
    return this.volatilityRegime;
  }

  identifyStructureBreaks(upToIndex = this.currentIndex) {
    const known = this._confirmedSwings(upToIndex);
    const breaks = [];
    for (const type of ['high', 'low']) {
      const points = known.filter(s => s.type === type);
      for (let i = 1; i < points.length; i += 1) {
        const previous = points[i - 1];
        const current = points[i];
        if (type === 'high' && current.price < previous.price) {
          breaks.push({ type: 'lower_high', index: current.index, confirmationIndex: current.confirmationIndex, price: current.price, previousPrice: previous.price, direction: 'bearish' });
        }
        if (type === 'high' && current.price > previous.price) {
          breaks.push({ type: 'higher_high', index: current.index, confirmationIndex: current.confirmationIndex, price: current.price, previousPrice: previous.price, direction: 'bullish' });
        }
        if (type === 'low' && current.price < previous.price) {
          breaks.push({ type: 'lower_low', index: current.index, confirmationIndex: current.confirmationIndex, price: current.price, previousPrice: previous.price, direction: 'bearish' });
        }
        if (type === 'low' && current.price > previous.price) {
          breaks.push({ type: 'higher_low', index: current.index, confirmationIndex: current.confirmationIndex, price: current.price, previousPrice: previous.price, direction: 'bullish' });
        }
      }
    }
    this.structureBreaks = breaks;
    return breaks;
  }

  analyzeMultiTimeframe(upToIndex = this.currentIndex, higherTimeframeData = null) {
    if (!higherTimeframeData) {
      return {
        alignment: 'unknown',
        higherTrend: null,
        lowerTrend: this.currentTrend,
        lowerState: this.marketState,
        confluence: this.calculateConfluence()
      };
    }
    const higherTrend = higherTimeframeData.trend || 'neutral';
    const aligned = this.currentTrend !== 'neutral' && this.currentTrend === higherTrend;
    const divergent = this.currentTrend !== 'neutral' && higherTrend !== 'neutral' && this.currentTrend !== higherTrend;
    return {
      alignment: aligned ? 'aligned' : divergent ? 'divergent' : 'neutral',
      strength: aligned ? 1 : divergent ? 0.25 : 0.5,
      higherTrend,
      higherState: higherTimeframeData.state || 'neutral',
      lowerTrend: this.currentTrend,
      lowerState: this.marketState,
      confluence: this.calculateConfluence(),
      higherConfluence: Number(higherTimeframeData.confluence) || 0
    };
  }

  calculateConfluence() {
    const candle = this._candle(this.currentIndex);
    if (!candle) return 0;
    const recent = this.events.filter(event => this.currentIndex - event.originIndex <= 20 && event.status === 'confirmed');
    const structuralScore = this.currentTrend === 'neutral' ? 0.25 : 0.75;
    const transitionScore = this.transitionState === 'none' ? 0.15 : 0.35;
    const eventScore = recent.length ? mean(recent.map(event => event.confidence)) : 0;
    const zone = this.getPremiumDiscountZone(candle.close);
    const locationScore = (this.currentTrend === 'bullish' && zone === 'discount') ||
      (this.currentTrend === 'bearish' && zone === 'premium') ? 1 : 0.4;
    const volumeScore = clamp((this._volumeRatio(this.currentIndex) - 0.8) / 1.5);
    return clamp(structuralScore * 0.30 + transitionScore * 0.15 + eventScore * 0.25 + locationScore * 0.20 + volumeScore * 0.10);
  }

  calculateEnhancedConfluence() {
    return this.calculateConfluence();
  }

  classifyMarketRegime() {
    const candle = this._candle(this.currentIndex);
    if (!candle) return 'neutral';
    if (this.transitionState !== 'none') return 'transitioning';
    if (this.volatilityRegime?.regime === 'low' && this.currentTrend === 'neutral') return 'compression';
    const recent = this.events.filter(event => this.currentIndex - event.originIndex <= 25);
    const recentSweeps = recent.some(event => event.type === 'SWEEP');
    const recentBOS = recent.some(event => event.type === 'BOS');
    if (this.currentTrend === 'bullish') return recentBOS ? 'bullish_expansion' : 'bullish_continuation';
    if (this.currentTrend === 'bearish') return recentBOS ? 'bearish_expansion' : 'bearish_continuation';
    if (recentSweeps) return 'liquidity_event';
    return 'ranging';
  }

  classifyEnhancedMarketRegime() {
    return this.classifyMarketRegime();
  }

  buildEventSequence() {
    this.eventSequence = [...this.events]
      .sort((a, b) => a.confirmationIndex - b.confirmationIndex || a.id.localeCompare(b.id))
      .map((event, index, events) => ({
        ...event.toJSON(),
        sequenceIndex: index,
        previousEvent: index > 0 ? events[index - 1].type : null
      }));
    return this.eventSequence;
  }

  _processOne(index) {
    this.currentIndex = index;
    const candle = this._candle(index);
    if (!candle) return;

    // Update existing zones using this candle only; then confirm any pivots
    // whose full right-hand window has just closed.
    this._updateFvgZones(index);
    this._updatePriceZones(index);
    this._confirmPivotsAt(index);
    this._updateStructuralTrend(index);

    this._detectSweeps(index);
    this._detectStructuralBreaks(index);
    this._detectFvgAt(index);
    this._detectSupplyDemandAt(index);
    this._detectOrderBlockAt(index);
    this._detectRejectionAt(index);

    this.calculateDealingRange(index);
    this.clusterSupportResistance(index);
    this.detectStructuralTrendlines(index);
    this.calculateVolatilityRegime(index);
    this.identifyStructureBreaks(index);

    this.marketState = this.classifyEnhancedMarketRegime();
    this.marketRegime = this.marketState;
    this.buildEventSequence();
    this.lastProcessedIndex = index;
  }

  // Compatibility helpers retained from V2. They all respect confirmation
  // indices; none of them assigns a pivot before its right-hand window closes.
  detectMultiScaleSwings() {
    for (let index = 0; index < this.candles.length; index += 1) {
      this._confirmPivotsAt(index);
    }
    return this.swings;
  }

  confirmSwings(upToIndex) {
    if (!Number.isInteger(upToIndex)) throw new TypeError('upToIndex must be an integer');
    if (upToIndex >= 0 && upToIndex < this.candles.length) {
      // Run the proper stateful processor so confirmations and events remain
      // synchronized rather than independently mutating pivot state.
      this.processUpTo(upToIndex);
    }
    return this.swings;
  }

  getLastSwing(swings, type, beforeIndex = Infinity) {
    const eligible = (swings || this.swings).filter(swing =>
      swing.type === type && swing.isConfirmed &&
      swing.confirmationIndex < beforeIndex
    );
    return eligible.length ? eligible[eligible.length - 1] : null;
  }

  calculateDisplacement(index, type, confirmationIndex = Math.min(this.candles.length - 1, index + 20)) {
    return this._pivotDisplacement(index, type, confirmationIndex);
  }

  calculateEventConfidence(event) {
    return clamp(Number(event?.confidence) || 0);
  }

  calculateTrendStrength() {
    const known = this._confirmedSwings(this.currentIndex);
    const scale = this._chooseStructuralScale(known);
    const highs = this._latestTwoOfType(known, 'high', scale);
    const lows = this._latestTwoOfType(known, 'low', scale);
    if (highs.length < 2 || lows.length < 2 || this.currentTrend === 'neutral') return 0;
    const highAligned = this.currentTrend === 'bullish'
      ? highs[1].price > highs[0].price
      : highs[1].price < highs[0].price;
    const lowAligned = this.currentTrend === 'bullish'
      ? lows[1].price > lows[0].price
      : lows[1].price < lows[0].price;
    return (Number(highAligned) + Number(lowAligned)) / 2;
  }

  refineDealingRange(upToIndex = this.currentIndex) {
    return this.calculateDealingRange(upToIndex);
  }

  findLiquidityPools(swings = this._confirmedSwings(this.currentIndex), upToIndex = this.currentIndex) {
    const knownIds = new Set(swings.map(swing => swing.id));
    const original = this.swings;
    this.swings = original.filter(swing => knownIds.has(swing.id));
    const pools = this._buildLiquidityPools(upToIndex);
    this.swings = original;
    return pools;
  }

  detectBOS(upToIndex = this.currentIndex) {
    this.processUpTo(upToIndex);
    return this.events.filter(event => event.type === 'BOS' && event.originIndex === upToIndex).map(event => event.toJSON());
  }

  detectCHoCH(upToIndex = this.currentIndex) {
    this.processUpTo(upToIndex);
    return this.events.filter(event => event.type === 'CHoCH' && event.originIndex === upToIndex).map(event => event.toJSON());
  }

  detectLiquiditySweeps(upToIndex = this.currentIndex) {
    this.processUpTo(upToIndex);
    return this.events.filter(event => event.type === 'SWEEP' && event.originIndex === upToIndex).map(event => event.toJSON());
  }

  processUpTo(upToIndex) {
    if (!Number.isInteger(upToIndex)) throw new TypeError('upToIndex must be an integer');
    if (upToIndex < 0) return this._snapshot();
    if (upToIndex >= this.candles.length) throw new RangeError(`upToIndex ${upToIndex} exceeds candle data length ${this.candles.length}`);
    if (upToIndex < this.lastProcessedIndex) {
      throw new RangeError('Cannot process backwards. Use processAll() or resetState() for a fresh replay.');
    }

    for (let index = this.lastProcessedIndex + 1; index <= upToIndex; index += 1) {
      this._processOne(index);
    }
    return this._snapshot();
  }

  processAll() {
    this.resetState();
    this.calculateIndicators();
    if (!this.candles.length) return this._snapshot();
    return this.processUpTo(this.candles.length - 1);
  }

  processAllSnapshots() {
    this.resetState();
    this.calculateIndicators();
    const snapshots = [];
    for (let i = 0; i < this.candles.length; i += 1) {
      this._processOne(i);
      snapshots.push(this._snapshot());
    }
    return snapshots;
  }

  _snapshot() {
    return {
      index: this.currentIndex,
      timestamp: this._timestamp(this.currentIndex),
      swings: this.swings.map(s => s.toJSON()),
      protectedLevels: this.protectedLevels.map(level => level.toJSON()),
      events: this.events.map(event => event.toJSON()),
      marketState: this.marketState,
      marketRegime: this.marketRegime,
      currentTrend: this.currentTrend,
      externalTrend: this.externalTrend,
      internalTrend: this.internalTrend,
      transitionState: this.transitionState,
      dealingRange: clonePlain(this.dealingRange),
      premiumDiscount: this.getPremiumDiscountZone(this._candle(this.currentIndex)?.close),
      confluence: this.calculateConfluence(),
      fvg: clonePlain(this.fvgGaps),
      supplyDemand: clonePlain(this.supplyDemandZones),
      orderBlocks: clonePlain(this.orderBlocks),
      rejections: clonePlain(this.rejections),
      trendlines: clonePlain(this.trendlines),
      volatilityRegime: clonePlain(this.volatilityRegime),
      structureBreaks: clonePlain(this.structureBreaks),
      liquidityPools: clonePlain(this.liquidityPools),
      supportResistance: clonePlain(this.supportResistance),
      eventSequence: clonePlain(this.eventSequence)
    };
  }

  getMarketState() {
    return {
      state: this.marketState,
      trend: this.currentTrend,
      externalTrend: this.externalTrend,
      internalTrend: this.internalTrend,
      transitionState: this.transitionState,
      confluence: this.calculateConfluence(),
      dealingRange: clonePlain(this.dealingRange),
      swingCount: this.swings.length,
      eventCount: this.events.length,
      activeProtectedLevelCount: this.protectedLevels.filter(level => level.status === 'active').length,
      index: this.currentIndex,
      timestamp: this._timestamp(this.currentIndex)
    };
  }

  getEvents() {
    return this.events.map(event => event.toJSON());
  }

  getStructures() {
    return {
      swings: this.swings.map(swing => swing.toJSON()),
      protectedLevels: this.protectedLevels.map(level => level.toJSON()),
      dealingRange: clonePlain(this.dealingRange),
      supportResistance: clonePlain(this.supportResistance),
      fvg: clonePlain(this.fvgGaps),
      supplyDemand: clonePlain(this.supplyDemandZones),
      orderBlocks: clonePlain(this.orderBlocks),
      rejections: clonePlain(this.rejections),
      trendlines: clonePlain(this.trendlines),
      volatilityRegime: clonePlain(this.volatilityRegime),
      structureBreaks: clonePlain(this.structureBreaks),
      liquidityPools: clonePlain(this.liquidityPools),
      eventSequence: clonePlain(this.eventSequence),
      marketRegime: this.marketRegime,
      confidenceCalibration: clonePlain(this.confidenceCalibration),
      validationMetrics: clonePlain(this.validationMetrics)
    };
  }

  validateHistoricalReplay() {
    const first = new MarketStructureEngine(this.candles, { ...this.options, mode: 'historical' }).processAll();
    const second = new MarketStructureEngine(this.candles, { ...this.options, mode: 'historical' }).processAll();
    const firstIds = first.events.map(event => event.id);
    const secondIds = second.events.map(event => event.id);
    const result = {
      consistent: JSON.stringify(firstIds) === JSON.stringify(secondIds) &&
        first.currentTrend === second.currentTrend && first.marketState === second.marketState,
      eventCount: first.events.length,
      swingCount: first.swings.length,
      firstTrend: first.currentTrend,
      secondTrend: second.currentTrend,
      firstState: first.marketState,
      secondState: second.marketState
    };
    this.validationMetrics.historicalReplay = result;
    return result;
  }

  validateLiveReplayParity() {
    const historical = new MarketStructureEngine(this.candles, { ...this.options, mode: 'historical' }).processAll();
    const liveEngine = new MarketStructureEngine([], { ...this.options, mode: 'live' });
    for (const candle of this.candles) liveEngine.appendCandle(candle);
    const live = liveEngine._snapshot();
    const signature = result => result.events.map(event => `${event.id}:${event.confirmationIndex}`).join('|');
    const parity = {
      historicalEventCount: historical.events.length,
      liveEventCount: live.events.length,
      eventStreamMatch: signature(historical) === signature(live),
      trendMatch: historical.currentTrend === live.currentTrend,
      stateMatch: historical.marketState === live.marketState,
      perfectParity: signature(historical) === signature(live) &&
        historical.currentTrend === live.currentTrend && historical.marketState === live.marketState
    };
    this.validationMetrics.liveReplayParity = parity;
    return parity;
  }

  validateCausality() {
    const fullEngine = new MarketStructureEngine(this.candles, this.options);
    const full = fullEngine.processAll();
    const violations = [];
    for (const event of full.events) {
      if (event.confirmationIndex < event.originIndex) {
        violations.push({ eventId: event.id, issue: 'confirmation_before_origin' });
      }
      if (event.confirmationIndex > full.index) {
        violations.push({ eventId: event.id, issue: 'confirmation_after_processed_end' });
      }
    }

    // Prefix parity: events visible at a historical cut must be identical
    // whether processing stops at that cut or the full dataset is replayed.
    const cuts = [...new Set([Math.floor(this.candles.length * 0.25), Math.floor(this.candles.length * 0.5), Math.floor(this.candles.length * 0.75)])]
      .filter(index => index >= 0 && index < this.candles.length);
    const prefixChecks = [];
    for (const cut of cuts) {
      const prefixEngine = new MarketStructureEngine(this.candles.slice(0, cut + 1), this.options);
      const prefix = prefixEngine.processAll();
      const expected = full.events.filter(event => event.confirmationIndex <= cut).map(event => event.id);
      const actual = prefix.events.map(event => event.id);
      prefixChecks.push({ cut, matches: JSON.stringify(expected) === JSON.stringify(actual), expected: expected.length, actual: actual.length });
    }
    const result = {
      passed: violations.length === 0 && prefixChecks.every(check => check.matches),
      violations,
      prefixChecks
    };
    this.validationMetrics.causality = result;
    return result;
  }

  analyzeFalsePositives() {
    const counts = {};
    const lowEvidence = [];
    for (const event of this.events) {
      counts[event.type] = (counts[event.type] || 0) + 1;
      if (event.confidence < 0.4) lowEvidence.push({ id: event.id, type: event.type, index: event.originIndex, score: event.confidence });
    }
    const ids = this.events.map(event => event.id);
    const duplicateIds = ids.filter((id, index) => ids.indexOf(id) !== index);
    const result = {
      totalEvents: this.events.length,
      byType: counts,
      lowEvidenceEvents: lowEvidence,
      duplicateIds,
      invalidatedZones: [...this.fvgGaps, ...this.supplyDemandZones, ...this.orderBlocks].filter(zone => zone.status === 'invalidated').length,
      note: 'False positives require labelled outcomes. This diagnostic reports duplicate IDs and low-evidence events; it does not claim predictive accuracy.'
    };
    this.validationMetrics.falsePositiveAnalysis = result;
    return result;
  }

  runAllValidations() {
    const replay = this.validateHistoricalReplay();
    const parity = this.validateLiveReplayParity();
    const causality = this.validateCausality();
    const falsePositives = this.analyzeFalsePositives();
    return {
      historicalReplay: replay,
      liveReplayParity: parity,
      causality,
      falsePositiveAnalysis: falsePositives,
      passed: replay.consistent && parity.perfectParity && causality.passed
    };
  }
}

module.exports = {
  MarketStructureEngine,
  MarketEvent,
  SwingPoint,
  ProtectedLevel,
  defaultV3Params,
  // Backward-compatible export name for existing V2 imports.
  defaultV2Params: defaultV3Params
};
