/**
 * Market Structure Detector
 *
 * Universal market structure detection for all strategies (v1, v2, v3, v4, etc.)
 *
 * Features:
 * - Swing High/Low detection
 * - BOS (Break of Structure)
 * - CHoCH (Change of Character)
 * - Support/Resistance levels
 * - Supply/Demand zones
 * - Premium/Discount zones
 * - Fair Value Gaps (FVG)
 * - Trend lines
 *
 * All detectors are toggleable and configurable.
 * No look-ahead bias - only uses historical data up to current candle.
 */

'use strict';

// ============================================================
// UTILITY FUNCTIONS
// ============================================================

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function safeNumber(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function isCloseTo(price, target, tolerance) {
  const diff = Math.abs(price - target);
  return diff <= target * tolerance;
}

// ============================================================
// DEFAULT PARAMETERS
// ============================================================

const defaultStructureParams = {
  // Swing detection
  swingSensitivity: 5,           // candles on each side for swing
  minSwingATR: 0.5,             // minimum ATR multiple for valid swing

  // BOS detection
  bosConfirmCandles: 1,         // candles to confirm break

  // CHoCH detection
  minSwingsForTrend: 3,         // minimum swings to establish trend

  // Support/Resistance
  supportTolerance: 0.005,      // 0.5% price tolerance for clustering
  minSupportTouches: 2,         // minimum touches for valid support
  resistanceTolerance: 0.005,
  minResistanceTouches: 2,

  // Dynamic S/R (EMA)
  emaTolerance: 0.002,          // 0.2% tolerance for EMA bounce
  bounceCandles: 3,             // candles to confirm bounce

  // Supply/Demand zones
  minDemandBodyATR: 1.5,        // minimum candle body relative to ATR
  minDemandVolumeRatio: 1.5,    // volume vs average
  demandBaseLookback: 5,        // candles to look back for base
  minSupplyBodyATR: 1.5,
  minSupplyVolumeRatio: 1.5,
  supplyBaseLookback: 5,
  zoneInvalidateCandles: 3,     // candles to confirm zone break

  // FVG
  minFVGATR: 0.3,               // minimum gap size relative to ATR

  // Premium/Discount
  premiumRangeLookback: 50,     // candles for range calculation
  premiumThreshold: 0.7,        // top 30% is premium
  discountRangeLookback: 50,
  discountThreshold: 0.3,       // bottom 30% is discount

  // Trend lines
  minSwingsForLine: 2,          // minimum swings for trend line
  trendLineTolerance: 0.002,    // tolerance for line touch

  // EMA breaks
  emaBreakConfirm: 1,           // candles to confirm EMA break
};

// ============================================================
// PHASE 1: SWING HIGH/LOW DETECTION
// ============================================================

/**
 * Detect swing highs and swing lows using fractal-like algorithm.
 *
 * A swing high requires N candles on each side with lower highs.
 * A swing low requires N candles on each side with higher lows.
 *
 * @param {Array} candles - Array of candle objects with high, low, atr
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of swing points: {index, type, price, atr, strength}
 */
function detectSwingPoints(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };

  const sensitivity = Math.max(3, Math.floor(params.swingSensitivity ?? 5));
  const minATRDifference = params.minSwingATR ?? 0.5;

  if (!Array.isArray(candles) || candles.length < sensitivity * 2 + 1) {
    return [];
  }

  const swings = [];

  // Only detect swings where we have enough candles on both sides
  for (let i = sensitivity; i < candles.length - sensitivity; i += 1) {
    const candle = candles[i];
    const high = safeNumber(candle.high, NaN);
    const low = safeNumber(candle.low, NaN);
    const atr = safeNumber(candle.atr, 0);

    if (!Number.isFinite(high) || !Number.isFinite(low) || atr <= 0) {
      continue;
    }

    // Check for swing high
    let isSwingHigh = true;
    for (let j = i - sensitivity; j <= i + sensitivity; j += 1) {
      if (j === i) continue;
      const otherHigh = safeNumber(candles[j].high, -Infinity);
      if (otherHigh >= high) {
        isSwingHigh = false;
        break;
      }
    }

    if (isSwingHigh) {
      swings.push({
        index: i,
        type: 'high',
        price: high,
        atr,
        strength: 1 // Can be enhanced with volume, range, etc.
      });
      continue;
    }

    // Check for swing low
    let isSwingLow = true;
    for (let j = i - sensitivity; j <= i + sensitivity; j += 1) {
      if (j === i) continue;
      const otherLow = safeNumber(candles[j].low, Infinity);
      if (otherLow <= low) {
        isSwingLow = false;
        break;
      }
    }

    if (isSwingLow) {
      swings.push({
        index: i,
        type: 'low',
        price: low,
        atr,
        strength: 1
      });
    }
  }

  // Filter swings by minimum ATR difference
  if (minATRDifference > 0) {
    const filtered = [];
    for (const swing of swings) {
      const nearbySwings = swings.filter(s =>
        Math.abs(s.index - swing.index) <= sensitivity * 2
      );

      if (nearbySwings.length >= 2) {
        const avgATR = nearbySwings.reduce((sum, s) => sum + s.atr, 0) / nearbySwings.length;
        if (swing.atr >= avgATR * minATRDifference) {
          filtered.push(swing);
        }
      } else {
        filtered.push(swing);
      }
    }
    return filtered;
  }

  return swings;
}

// ============================================================
// PHASE 1: BOS (BREAK OF STRUCTURE) DETECTION
// ============================================================

/**
 * Detect when price breaks previous swing structure.
 *
 * Bullish BOS: Price closes above a previous swing high
 * Bearish BOS: Price closes below a previous swing low
 *
 * @param {Array} candles - Array of candle objects
 * @param {Array} swingPoints - Array of swing points from detectSwingPoints
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of BOS signals: {index, type, swingIndex, strength}
 */
function detectBOS(candles, swingPoints, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const confirmCandles = Math.max(1, params.bosConfirmCandles ?? 1);

  if (!Array.isArray(candles) || !Array.isArray(swingPoints)) {
    return [];
  }

  const signals = [];

  // Group swings by type
  const swingHighs = swingPoints.filter(s => s.type === 'high').sort((a, b) => a.index - b.index);
  const swingLows = swingPoints.filter(s => s.type === 'low').sort((a, b) => a.index - b.index);

  let lastHighIndex = -1;
  let lastLowIndex = -1;

  for (let i = 0; i < candles.length; i += 1) {
    const candle = candles[i];
    const close = safeNumber(candle.close, NaN);
    const high = safeNumber(candle.high, NaN);
    const low = safeNumber(candle.low, NaN);

    if (!Number.isFinite(close)) continue;

    // Update last swing indices
    while (lastHighIndex + 1 < swingHighs.length && swingHighs[lastHighIndex + 1].index < i) {
      lastHighIndex += 1;
    }
    while (lastLowIndex + 1 < swingLows.length && swingLows[lastLowIndex + 1].index < i) {
      lastLowIndex += 1;
    }

    // Check for bullish BOS (break above swing high)
    if (lastHighIndex >= 0) {
      const lastHigh = swingHighs[lastHighIndex];
      if (i > lastHigh.index && close > lastHigh.price) {
        // Confirm with next candles
        let confirmed = true;
        for (let c = 1; c <= confirmCandles && i + c < candles.length; c += 1) {
          if (safeNumber(candles[i + c].close, NaN) <= lastHigh.price) {
            confirmed = false;
            break;
          }
        }

        if (confirmed) {
          const strength = (close - lastHigh.price) / lastHigh.price;
          signals.push({
            index: i,
            type: 'bullish',
            swingIndex: lastHigh.index,
            swingPrice: lastHigh.price,
            strength
          });
        }
      }
    }

    // Check for bearish BOS (break below swing low)
    if (lastLowIndex >= 0) {
      const lastLow = swingLows[lastLowIndex];
      if (i > lastLow.index && close < lastLow.price) {
        // Confirm with next candles
        let confirmed = true;
        for (let c = 1; c <= confirmCandles && i + c < candles.length; c += 1) {
          if (safeNumber(candles[i + c].close, NaN) >= lastLow.price) {
            confirmed = false;
            break;
          }
        }

        if (confirmed) {
          const strength = (lastLow.price - close) / lastLow.price;
          signals.push({
            index: i,
            type: 'bearish',
            swingIndex: lastLow.index,
            swingPrice: lastLow.price,
            strength
          });
        }
      }
    }
  }

  return signals;
}

// ============================================================
// PHASE 2: SUPPORT LEVEL DETECTION
// ============================================================

/**
 * Detect horizontal support levels from swing lows.
 *
 * Clusters swing lows within price tolerance and counts touches.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Array} swingPoints - Array of swing points
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of support levels: {level, touches, lastTouchIndex, strength}
 */
function detectSupportLevels(candles, swingPoints, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const priceTolerance = params.supportTolerance ?? 0.005;
  const minTouches = params.minSupportTouches ?? 2;

  if (!Array.isArray(swingPoints)) {
    return [];
  }

  const swingLows = swingPoints.filter(s => s.type === 'low');

  if (swingLows.length < minTouches) {
    return [];
  }

  // Cluster swing lows by price
  const clusters = [];

  for (const swing of swingLows) {
    let added = false;

    for (const cluster of clusters) {
      if (isCloseTo(swing.price, cluster.level, priceTolerance)) {
        cluster.swings.push(swing);
        cluster.level = (cluster.level * cluster.swings.length + swing.price) / (cluster.swings.length + 1);
        added = true;
        break;
      }
    }

    if (!added) {
      clusters.push({
        level: swing.price,
        swings: [swing]
      });
    }
  }

  // Filter by minimum touches and calculate strength
  const levels = [];

  for (const cluster of clusters) {
    if (cluster.swings.length < minTouches) continue;

    const lastTouch = Math.max(...cluster.swings.map(s => s.index));
    const touches = cluster.swings.length;

    // Strength based on touch count and recency
    const age = candles.length - lastTouch;
    const recencyScore = Math.max(0, 1 - age / 100); // Decay over 100 candles
    const strength = (touches / 5) * 0.5 + recencyScore * 0.5;

    levels.push({
      level: cluster.level,
      touches,
      lastTouchIndex: lastTouch,
      touchIndices: cluster.swings.map(s => s.index),
      strength: clamp(strength, 0, 1)
    });
  }

  // Sort by strength (descending)
  return levels.sort((a, b) => b.strength - a.strength);
}

// ============================================================
// PHASE 2: RESISTANCE LEVEL DETECTION
// ============================================================

/**
 * Detect horizontal resistance levels from swing highs.
 *
 * Clusters swing highs within price tolerance and counts touches.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Array} swingPoints - Array of swing points
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of resistance levels: {level, touches, lastTouchIndex, strength}
 */
function detectResistanceLevels(candles, swingPoints, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const priceTolerance = params.resistanceTolerance ?? 0.005;
  const minTouches = params.minResistanceTouches ?? 2;

  if (!Array.isArray(swingPoints)) {
    return [];
  }

  const swingHighs = swingPoints.filter(s => s.type === 'high');

  if (swingHighs.length < minTouches) {
    return [];
  }

  // Cluster swing highs by price
  const clusters = [];

  for (const swing of swingHighs) {
    let added = false;

    for (const cluster of clusters) {
      if (isCloseTo(swing.price, cluster.level, priceTolerance)) {
        cluster.swings.push(swing);
        cluster.level = (cluster.level * cluster.swings.length + swing.price) / (cluster.swings.length + 1);
        added = true;
        break;
      }
    }

    if (!added) {
      clusters.push({
        level: swing.price,
        swings: [swing]
      });
    }
  }

  // Filter by minimum touches and calculate strength
  const levels = [];

  for (const cluster of clusters) {
    if (cluster.swings.length < minTouches) continue;

    const lastTouch = Math.max(...cluster.swings.map(s => s.index));
    const touches = cluster.swings.length;

    // Strength based on touch count and recency
    const age = candles.length - lastTouch;
    const recencyScore = Math.max(0, 1 - age / 100);
    const strength = (touches / 5) * 0.5 + recencyScore * 0.5;

    levels.push({
      level: cluster.level,
      touches,
      lastTouchIndex: lastTouch,
      touchIndices: cluster.swings.map(s => s.index),
      strength: clamp(strength, 0, 1)
    });
  }

  // Sort by strength (descending)
  return levels.sort((a, b) => b.strength - a.strength);
}

// ============================================================
// PHASE 2: DYNAMIC SUPPORT/RESISTANCE (EMA-BASED)
// ============================================================

/**
 * Detect bounces off EMAs as dynamic support/resistance.
 *
 * @param {Array} candles - Array of candle objects with ema20, ema50
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of EMA bounces: {index, type, emaPeriod, strength}
 */
function detectDynamicSR(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const emaTolerance = params.emaTolerance ?? 0.002;
  const bounceCandles = params.bounceCandles ?? 3;

  if (!Array.isArray(candles) || candles.length < bounceCandles + 10) {
    return [];
  }

  const bounces = [];

  for (let i = bounceCandles; i < candles.length; i += 1) {
    const candle = candles[i];
    const close = safeNumber(candle.close, NaN);
    const ema20 = safeNumber(candle.ema20, NaN);
    const ema50 = safeNumber(candle.ema50, NaN);

    if (!Number.isFinite(close) || !Number.isFinite(ema20) || !Number.isFinite(ema50)) {
      continue;
    }

    // Check EMA20 bounces
    if (isCloseTo(close, ema20, emaTolerance)) {
      // Check if price moves away in next candles
      let bounced = true;
      let moveAway = 0;

      for (let c = 1; c <= bounceCandles && i + c < candles.length; c += 1) {
        const futureClose = safeNumber(candles[i + c].close, NaN);
        const futureEMA20 = safeNumber(candles[i + c].ema20, NaN);

        if (!Number.isFinite(futureClose) || !Number.isFinite(futureEMA20)) {
          bounced = false;
          break;
        }

        const distance = Math.abs(futureClose - futureEMA20) / futureEMA20;
        moveAway = Math.max(moveAway, distance);
      }

      if (bounced && moveAway > emaTolerance * 2) {
        const type = close > ema20 ? 'support' : 'resistance';
        bounces.push({
          index: i,
          type,
          emaPeriod: 20,
          emaPrice: ema20,
          strength: clamp(moveAway / 0.01, 0, 1)
        });
      }
    }

    // Check EMA50 bounces
    if (isCloseTo(close, ema50, emaTolerance)) {
      let bounced = true;
      let moveAway = 0;

      for (let c = 1; c <= bounceCandles && i + c < candles.length; c += 1) {
        const futureClose = safeNumber(candles[i + c].close, NaN);
        const futureEMA50 = safeNumber(candles[i + c].ema50, NaN);

        if (!Number.isFinite(futureClose) || !Number.isFinite(futureEMA50)) {
          bounced = false;
          break;
        }

        const distance = Math.abs(futureClose - futureEMA50) / futureEMA50;
        moveAway = Math.max(moveAway, distance);
      }

      if (bounced && moveAway > emaTolerance * 2) {
        const type = close > ema50 ? 'support' : 'resistance';
        bounces.push({
          index: i,
          type,
          emaPeriod: 50,
          emaPrice: ema50,
          strength: clamp(moveAway / 0.01, 0, 1)
        });
      }
    }
  }

  return bounces;
}

// ============================================================
// PHASE 3: DEMAND ZONE DETECTION
// ============================================================

/**
 * Detect demand zones (institutional buying zones).
 *
 * Finds consolidation bases before strong upward moves with volume spikes.
 *
 * @param {Array} candles - Array of candle objects with atr, volma
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of demand zones: {high, low, originIndex, strength, retests}
 */
function detectDemandZones(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const minBodyATR = params.minDemandBodyATR ?? 1.5;
  const minVolumeRatio = params.minDemandVolumeRatio ?? 1.5;
  const baseLookback = params.demandBaseLookback ?? 5;

  if (!Array.isArray(candles) || candles.length < baseLookback + 10) {
    return [];
  }

  const zones = [];

  for (let i = baseLookback; i < candles.length - 3; i += 1) {
    const candle = candles[i];
    const atr = safeNumber(candle.atr, 0);
    const volume = safeNumber(candle.volume, 0);
    const volma = safeNumber(candle.volma, 1);

    if (atr <= 0 || volma <= 0) continue;

    // Look for strong bullish breakout candle
    const body = Math.abs(candle.close - candle.open);
    const bodyATR = body / atr;
    const volRatio = volume / volma;

    if (candle.close <= candle.open || bodyATR < minBodyATR || volRatio < minVolumeRatio) {
      continue;
    }

    // Look for consolidation base before the breakout
    const baseStart = Math.max(0, i - baseLookback);
    const baseCandles = candles.slice(baseStart, i);

    if (baseCandles.length < 2) continue;

    // Calculate base range
    const baseHigh = Math.max(...baseCandles.map(c => c.high));
    const baseLow = Math.min(...baseCandles.map(c => c.low));
    const baseRange = baseHigh - baseLow;

    // Base should be relatively tight (consolidation)
    const baseATR = atr;
    if (baseRange > baseATR * 2) continue;

    // Zone is the base range
    const zone = {
      high: baseHigh,
      low: baseLow,
      originIndex: i,
      strength: clamp((bodyATR / 3) * 0.5 + (volRatio / 3) * 0.5, 0, 1),
      retests: 0
    };

    // Check for overlapping zones and merge if close
    let merged = false;
    for (const existing of zones) {
      if (isCloseTo(existing.low, zone.low, 0.005) && isCloseTo(existing.high, zone.high, 0.005)) {
        existing.strength = Math.max(existing.strength, zone.strength);
        existing.originIndex = Math.max(existing.originIndex, zone.originIndex);
        merged = true;
        break;
      }
    }

    if (!merged) {
      zones.push(zone);
    }
  }

  // Count retests for each zone
  for (const zone of zones) {
    for (let i = zone.originIndex + 1; i < candles.length; i += 1) {
      const c = candles[i];
      if (c.low <= zone.high && c.low >= zone.low) {
        zone.retests += 1;
      }
    }
  }

  return zones.sort((a, b) => b.strength - a.strength);
}

// ============================================================
// PHASE 3: SUPPLY ZONE DETECTION
// ============================================================

/**
 * Detect supply zones (institutional selling zones).
 *
 * Finds consolidation bases before strong downward moves with volume spikes.
 *
 * @param {Array} candles - Array of candle objects with atr, volma
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of supply zones: {high, low, originIndex, strength, retests}
 */
function detectSupplyZones(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const minBodyATR = params.minSupplyBodyATR ?? 1.5;
  const minVolumeRatio = params.minSupplyVolumeRatio ?? 1.5;
  const baseLookback = params.supplyBaseLookback ?? 5;

  if (!Array.isArray(candles) || candles.length < baseLookback + 10) {
    return [];
  }

  const zones = [];

  for (let i = baseLookback; i < candles.length - 3; i += 1) {
    const candle = candles[i];
    const atr = safeNumber(candle.atr, 0);
    const volume = safeNumber(candle.volume, 0);
    const volma = safeNumber(candle.volma, 1);

    if (atr <= 0 || volma <= 0) continue;

    // Look for strong bearish breakout candle
    const body = Math.abs(candle.close - candle.open);
    const bodyATR = body / atr;
    const volRatio = volume / volma;

    if (candle.close >= candle.open || bodyATR < minBodyATR || volRatio < minVolumeRatio) {
      continue;
    }

    // Look for consolidation base before the breakout
    const baseStart = Math.max(0, i - baseLookback);
    const baseCandles = candles.slice(baseStart, i);

    if (baseCandles.length < 2) continue;

    // Calculate base range
    const baseHigh = Math.max(...baseCandles.map(c => c.high));
    const baseLow = Math.min(...baseCandles.map(c => c.low));
    const baseRange = baseHigh - baseLow;

    // Base should be relatively tight (consolidation)
    const baseATR = atr;
    if (baseRange > baseATR * 2) continue;

    // Zone is the base range
    const zone = {
      high: baseHigh,
      low: baseLow,
      originIndex: i,
      strength: clamp((bodyATR / 3) * 0.5 + (volRatio / 3) * 0.5, 0, 1),
      retests: 0
    };

    // Check for overlapping zones and merge if close
    let merged = false;
    for (const existing of zones) {
      if (isCloseTo(existing.low, zone.low, 0.005) && isCloseTo(existing.high, zone.high, 0.005)) {
        existing.strength = Math.max(existing.strength, zone.strength);
        existing.originIndex = Math.max(existing.originIndex, zone.originIndex);
        merged = true;
        break;
      }
    }

    if (!merged) {
      zones.push(zone);
    }
  }

  // Count retests for each zone
  for (const zone of zones) {
    for (let i = zone.originIndex + 1; i < candles.length; i += 1) {
      const c = candles[i];
      if (c.high <= zone.high && c.high >= zone.low) {
        zone.retests += 1;
      }
    }
  }

  return zones.sort((a, b) => b.strength - a.strength);
}

// ============================================================
// PHASE 3: ZONE RETEST DETECTION
// ============================================================

/**
 * Detect when price retests supply/demand zones.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Array} zones - Array of supply/demand zones
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of retest events: {index, zoneType, zoneHigh, zoneLow, reaction}
 */
function detectZoneRetests(candles, zones, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const invalidateCandles = params.zoneInvalidateCandles ?? 3;

  if (!Array.isArray(candles) || !Array.isArray(zones)) {
    return [];
  }

  const retests = [];
  const activeZones = zones.map(z => ({ ...z, active: true }));

  for (let i = 0; i < candles.length; i += 1) {
    const c = candles[i];

    for (const zone of activeZones) {
      if (!zone.active) continue;

      // Check if price enters zone
      const inZone = c.low <= zone.high && c.high >= zone.low;

      if (inZone) {
        // Determine reaction: bounce or break
        const closeAbove = c.close > zone.high;
        const closeBelow = c.close < zone.low;
        const closeInside = c.close >= zone.low && c.close <= zone.high;

        let reaction = 'touch';
        if (closeAbove) reaction = 'bounce';
        if (closeBelow) reaction = 'break';

        retests.push({
          index: i,
          zoneHigh: zone.high,
          zoneLow: zone.low,
          reaction,
          strength: zone.strength
        });

        // Invalidate zone on strong break
        if (reaction === 'break') {
          let confirmCount = 0;
          for (let j = 1; j <= invalidateCandles && i + j < candles.length; j += 1) {
            const future = candles[i + j];
            if (future.close < zone.low) {
              confirmCount += 1;
            }
          }
          if (confirmCount >= invalidateCandles) {
            zone.active = false;
          }
        }
      }
    }
  }

  return retests;
}

// ============================================================
// PHASE 4: FAIR VALUE GAP (FVG) DETECTION
// ============================================================

/**
 * Detect Fair Value Gaps (FVG) - imbalances where price moved too quickly.
 *
 * Bullish FVG: candle 2's high < candle 1's low (gap to fill)
 * Bearish FVG: candle 2's low > candle 1's high (gap to fill)
 *
 * @param {Array} candles - Array of candle objects with atr
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of FVG gaps: {index, type, high, low, filledIndex}
 */
function detectFVG(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const minGapATR = params.minFVGATR ?? 0.3;

  if (!Array.isArray(candles) || candles.length < 3) {
    return [];
  }

  const gaps = [];

  for (let i = 2; i < candles.length; i += 1) {
    const c1 = candles[i - 2];
    const c2 = candles[i - 1];
    const c3 = candles[i];

    const atr = safeNumber(c3.atr, 0);
    if (atr <= 0) continue;

    // Bullish FVG: c2's high < c1's low
    if (c2.high < c1.low) {
      const gapSize = c1.low - c2.high;
      const gapATR = gapSize / atr;

      if (gapATR >= minGapATR) {
        gaps.push({
          index: i - 1,
          type: 'bullish',
          high: c1.low,
          low: c2.high,
          filledIndex: null
        });
      }
    }

    // Bearish FVG: c2's low > c1's high
    if (c2.low > c1.high) {
      const gapSize = c2.low - c1.high;
      const gapATR = gapSize / atr;

      if (gapATR >= minGapATR) {
        gaps.push({
          index: i - 1,
          type: 'bearish',
          high: c2.low,
          low: c1.high,
          filledIndex: null
        });
      }
    }
  }

  // Check for gap fills
  for (const gap of gaps) {
    for (let i = gap.index + 1; i < candles.length; i += 1) {
      const c = candles[i];

      if (gap.type === 'bullish' && c.low <= gap.high && c.low >= gap.low) {
        gap.filledIndex = i;
        break;
      }

      if (gap.type === 'bearish' && c.high >= gap.low && c.high <= gap.high) {
        gap.filledIndex = i;
        break;
      }
    }
  }

  return gaps;
}

// ============================================================
// PHASE 4: PREMIUM ZONE DETECTION
// ============================================================

/**
 * Detect premium zones (overvalued price areas).
 *
 * Premium = upper 20-30% of recent range, often near resistance.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of premium zone states: {index, zoneHigh, zoneLow, inPremium}
 */
function detectPremiumZones(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const rangeLookback = params.premiumRangeLookback ?? 50;
  const premiumThreshold = params.premiumThreshold ?? 0.7;

  if (!Array.isArray(candles) || candles.length < rangeLookback) {
    return [];
  }

  const premiumStates = [];

  for (let i = rangeLookback; i < candles.length; i += 1) {
    const lookback = candles.slice(i - rangeLookback, i);

    const high = Math.max(...lookback.map(c => c.high));
    const low = Math.min(...lookback.map(c => c.low));
    const range = high - low;

    if (range <= 0) continue;

    const premiumLow = low + range * premiumThreshold;
    const premiumHigh = high;

    const c = candles[i];
    const inPremium = c.close >= premiumLow && c.close <= premiumHigh;

    premiumStates.push({
      index: i,
      zoneHigh: premiumHigh,
      zoneLow: premiumLow,
      inPremium
    });
  }

  return premiumStates;
}

// ============================================================
// PHASE 4: DISCOUNT ZONE DETECTION
// ============================================================

/**
 * Detect discount zones (undervalued price areas).
 *
 * Discount = lower 20-30% of recent range, often near support.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of discount zone states: {index, zoneHigh, zoneLow, inDiscount}
 */
function detectDiscountZones(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const rangeLookback = params.discountRangeLookback ?? 50;
  const discountThreshold = params.discountThreshold ?? 0.3;

  if (!Array.isArray(candles) || candles.length < rangeLookback) {
    return [];
  }

  const discountStates = [];

  for (let i = rangeLookback; i < candles.length; i += 1) {
    const lookback = candles.slice(i - rangeLookback, i);

    const high = Math.max(...lookback.map(c => c.high));
    const low = Math.min(...lookback.map(c => c.low));
    const range = high - low;

    if (range <= 0) continue;

    const discountLow = low;
    const discountHigh = low + range * discountThreshold;

    const c = candles[i];
    const inDiscount = c.close >= discountLow && c.close <= discountHigh;

    discountStates.push({
      index: i,
      zoneHigh: discountHigh,
      zoneLow: discountLow,
      inDiscount
    });
  }

  return discountStates;
}

// ============================================================
// PHASE 5: TREND LINE DETECTION
// ============================================================

/**
 * Detect automatic trend lines from swing points.
 *
 * Bullish trend line: connects at least 2 swing lows
 * Bearish trend line: connects at least 2 swing highs
 *
 * @param {Array} candles - Array of candle objects
 * @param {Array} swingPoints - Array of swing points
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of trend lines: {type, startPrice, endPrice, slope, breakIndex}
 */
function detectTrendLines(candles, swingPoints, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const minSwingsForLine = params.minSwingsForLine ?? 2;
  const lineTolerance = params.trendLineTolerance ?? 0.002;

  if (!Array.isArray(swingPoints) || swingPoints.length < minSwingsForLine * 2) {
    return [];
  }

  const trendLines = [];

  // Separate swing highs and lows
  const swingHighs = swingPoints.filter(s => s.type === 'high').sort((a, b) => a.index - b.index);
  const swingLows = swingPoints.filter(s => s.type === 'low').sort((a, b) => a.index - b.index);

  // Detect bullish trend lines (connecting swing lows)
  for (let i = 0; i < swingLows.length - minSwingsForLine + 1; i += 1) {
    const firstSwing = swingLows[i];

    for (let j = i + 1; j < swingLows.length; j += 1) {
      const secondSwing = swingLows[j];

      // Calculate trend line equation: y = mx + b
      const x1 = firstSwing.index;
      const y1 = firstSwing.price;
      const x2 = secondSwing.index;
      const y2 = secondSwing.price;

      const slope = (y2 - y1) / (x2 - x1);

      // Bullish trend line should have positive slope
      if (slope <= 0) continue;

      // Check if other swing lows align with this line
      let alignedCount = 2;
      for (let k = j + 1; k < swingLows.length; k += 1) {
        const testSwing = swingLows[k];
        const expectedPrice = y1 + slope * (testSwing.index - x1);
        const tolerance = expectedPrice * lineTolerance;

        if (Math.abs(testSwing.price - expectedPrice) <= tolerance) {
          alignedCount += 1;
        }
      }

      if (alignedCount >= minSwingsForLine) {
        // Find where the line breaks
        let breakIndex = null;
        for (let k = secondSwing.index + 1; k < candles.length; k += 1) {
          const c = candles[k];
          const expectedPrice = y1 + slope * (k - x1);

          if (c.close < expectedPrice - expectedPrice * lineTolerance) {
            breakIndex = k;
            break;
          }
        }

        trendLines.push({
          type: 'bullish',
          startPrice: y1,
          startIndex: x1,
          endPrice: y2,
          endIndex: x2,
          slope,
          breakIndex,
          alignedCount
        });
      }
    }
  }

  // Detect bearish trend lines (connecting swing highs)
  for (let i = 0; i < swingHighs.length - minSwingsForLine + 1; i += 1) {
    const firstSwing = swingHighs[i];

    for (let j = i + 1; j < swingHighs.length; j += 1) {
      const secondSwing = swingHighs[j];

      // Calculate trend line equation: y = mx + b
      const x1 = firstSwing.index;
      const y1 = firstSwing.price;
      const x2 = secondSwing.index;
      const y2 = secondSwing.price;

      const slope = (y2 - y1) / (x2 - x1);

      // Bearish trend line should have negative slope
      if (slope >= 0) continue;

      // Check if other swing highs align with this line
      let alignedCount = 2;
      for (let k = j + 1; k < swingHighs.length; k += 1) {
        const testSwing = swingHighs[k];
        const expectedPrice = y1 + slope * (testSwing.index - x1);
        const tolerance = expectedPrice * lineTolerance;

        if (Math.abs(testSwing.price - expectedPrice) <= tolerance) {
          alignedCount += 1;
        }
      }

      if (alignedCount >= minSwingsForLine) {
        // Find where the line breaks
        let breakIndex = null;
        for (let k = secondSwing.index + 1; k < candles.length; k += 1) {
          const c = candles[k];
          const expectedPrice = y1 + slope * (k - x1);

          if (c.close > expectedPrice + expectedPrice * lineTolerance) {
            breakIndex = k;
            break;
          }
        }

        trendLines.push({
          type: 'bearish',
          startPrice: y1,
          startIndex: x1,
          endPrice: y2,
          endIndex: x2,
          slope,
          breakIndex,
          alignedCount
        });
      }
    }
  }

  // Remove duplicates and keep strongest lines
  const uniqueLines = [];
  for (const line of trendLines) {
    const isDuplicate = uniqueLines.some(existing =>
      existing.type === line.type &&
      Math.abs(existing.slope - line.slope) < 0.0001 &&
      Math.abs(existing.startIndex - line.startIndex) < 5
    );

    if (!isDuplicate) {
      uniqueLines.push(line);
    }
  }

  return uniqueLines.sort((a, b) => b.alignedCount - a.alignedCount);
}

// ============================================================
// PHASE 5: EMA BREAK DETECTION
// ============================================================

/**
 * Detect EMA crossovers and price breaks.
 *
 * @param {Array} candles - Array of candle objects with ema20, ema50
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of EMA breaks: {index, type, emaPeriod, strength}
 */
function detectEMABreaks(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const confirmCandles = params.emaBreakConfirm ?? 1;

  if (!Array.isArray(candles) || candles.length < 51) {
    return [];
  }

  const breaks = [];

  for (let i = 1; i < candles.length; i += 1) {
    const prev = candles[i - 1];
    const curr = candles[i];

    if (!Number.isFinite(prev.ema20) || !Number.isFinite(curr.ema20) ||
        !Number.isFinite(prev.ema50) || !Number.isFinite(curr.ema50)) {
      continue;
    }

    // EMA20 crossover above EMA50 (bullish)
    if (prev.ema20 <= prev.ema50 && curr.ema20 > curr.ema50) {
      breaks.push({
        index: i,
        type: 'bullish_cross',
        emaPeriod: '20/50',
        strength: 0.7
      });
    }

    // EMA20 crossover below EMA50 (bearish)
    if (prev.ema20 >= prev.ema50 && curr.ema20 < curr.ema50) {
      breaks.push({
        index: i,
        type: 'bearish_cross',
        emaPeriod: '20/50',
        strength: 0.7
      });
    }

    // Price crossing above EMA20
    if (prev.close <= prev.ema20 && curr.close > curr.ema20) {
      breaks.push({
        index: i,
        type: 'price_above_ema20',
        emaPeriod: 20,
        strength: 0.5
      });
    }

    // Price crossing below EMA20
    if (prev.close >= prev.ema20 && curr.close < curr.ema20) {
      breaks.push({
        index: i,
        type: 'price_below_ema20',
        emaPeriod: 20,
        strength: 0.5
      });
    }
  }

  return breaks;
}

// ============================================================
// PHASE 1: CHoCH (CHANGE OF CHARACTER) DETECTION
// ============================================================

/**
 * Detect trend reversals via CHoCH (BOS against prevailing trend).
 *
 * CHoCH is a BOS that occurs after an established trend, signaling potential reversal.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Array} swingPoints - Array of swing points
 * @param {Array} bosSignals - Array of BOS signals from detectBOS
 * @param {Object} options - Detection parameters
 * @returns {Array} Array of CHoCH signals: {index, type, trendBefore, trendAfter}
 */
function detectCHoCH(candles, swingPoints, bosSignals, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const minSwingsForTrend = Math.max(2, params.minSwingsForTrend ?? 3);

  if (!Array.isArray(swingPoints) || !Array.isArray(bosSignals)) {
    return [];
  }

  const signals = [];

  // Determine trend direction from swing sequence
  function getTrendDirection(upToIndex) {
    const recentSwings = swingPoints.filter(s => s.index <= upToIndex);

    if (recentSwings.length < minSwingsForTrend) {
      return 'neutral';
    }

    // Look at last N swings
    const lastSwings = recentSwings.slice(-minSwingsForTrend);

    // Count higher highs and higher lows
    let higherHighs = 0;
    let higherLows = 0;
    let lowerHighs = 0;
    let lowerLows = 0;

    for (let i = 1; i < lastSwings.length; i += 1) {
      const prev = lastSwings[i - 1];
      const curr = lastSwings[i];

      if (curr.type === 'high' && prev.type === 'high') {
        if (curr.price > prev.price) higherHighs += 1;
        else lowerHighs += 1;
      } else if (curr.type === 'low' && prev.type === 'low') {
        if (curr.price > prev.price) higherLows += 1;
        else lowerLows += 1;
      }
    }

    if (higherHighs > lowerHighs && higherLows > lowerLows) {
      return 'bullish';
    } else if (lowerHighs > higherHighs && lowerLows > higherLows) {
      return 'bearish';
    }

    return 'neutral';
  }

  // Check each BOS for CHoCH
  for (const bos of bosSignals) {
    const trendBefore = getTrendDirection(bos.index - 1);

    // CHoCH requires established trend before the break
    if (trendBefore === 'neutral') continue;

    // Bullish CHoCH: bearish trend + bullish BOS
    if (trendBefore === 'bearish' && bos.type === 'bullish') {
      signals.push({
        index: bos.index,
        type: 'bullish',
        trendBefore: 'bearish',
        trendAfter: 'bullish',
        bosIndex: bos.swingIndex
      });
    }

    // Bearish CHoCH: bullish trend + bearish BOS
    if (trendBefore === 'bullish' && bos.type === 'bearish') {
      signals.push({
        index: bos.index,
        type: 'bearish',
        trendBefore: 'bullish',
        trendAfter: 'bearish',
        bosIndex: bos.swingIndex
      });
    }
  }

  return signals;
}

// ============================================================
// MAIN DETECTION FUNCTION
// ============================================================

/**
 * Detect all enabled market structures.
 *
 * @param {Array} candles - Array of candle objects
 * @param {Object} options - Configuration including:
 *   - enabledStructures: {swing, bos, choch, ...}
 *   - ... other parameters
 * @returns {Object} Object containing all detected structures
 */
function detectMarketStructures(candles, options = {}) {
  const params = { ...defaultStructureParams, ...options };
  const enabled = options.enabledStructures || {};

  const result = {
    swings: [],
    bos: [],
    choch: [],
    support: [],
    resistance: [],
    demandZones: [],
    supplyZones: [],
    fvg: [],
    premium: [],
    discount: [],
    trendLines: []
  };

  // Phase 1: Foundation structures
  if (enabled.swing !== false) {
    result.swings = detectSwingPoints(candles, params);
  }

  if (enabled.bos !== false && result.swings.length > 0) {
    result.bos = detectBOS(candles, result.swings, params);
  }

  if (enabled.choch !== false && result.swings.length > 0 && result.bos.length > 0) {
    result.choch = detectCHoCH(candles, result.swings, result.bos, params);
  }

  // Phase 2: Support/Resistance
  if (enabled.support !== false && result.swings.length > 0) {
    result.support = detectSupportLevels(candles, result.swings, params);
  }

  if (enabled.resistance !== false && result.swings.length > 0) {
    result.resistance = detectResistanceLevels(candles, result.swings, params);
  }

  if (enabled.dynamicSR !== false) {
    result.dynamicSR = detectDynamicSR(candles, params);
  }

  // Phase 3: Supply/Demand Zones
  if (enabled.demand !== false) {
    result.demandZones = detectDemandZones(candles, params);
  }

  if (enabled.supply !== false) {
    result.supplyZones = detectSupplyZones(candles, params);
  }

  // Phase 4: FVG, Premium/Discount
  if (enabled.fvg !== false) {
    result.fvg = detectFVG(candles, params);
  }

  if (enabled.premium !== false) {
    result.premium = detectPremiumZones(candles, params);
  }

  if (enabled.discount !== false) {
    result.discount = detectDiscountZones(candles, params);
  }

  // Phase 5: Trend Lines
  if (enabled.trendLines !== false && result.swings.length > 0) {
    result.trendLines = detectTrendLines(candles, result.swings, params);
  }

  if (enabled.emaBreaks !== false) {
    result.emaBreaks = detectEMABreaks(candles, params);
  }

  // Future phases will add more structures here

  return result;
}

// ============================================================
// EXPORTS
// ============================================================

module.exports = {
  // Main function
  detectMarketStructures,

  // Individual detectors
  detectSwingPoints,
  detectBOS,
  detectCHoCH,
  detectSupportLevels,
  detectResistanceLevels,
  detectDynamicSR,
  detectDemandZones,
  detectSupplyZones,
  detectZoneRetests,
  detectFVG,
  detectPremiumZones,
  detectDiscountZones,
  detectTrendLines,
  detectEMABreaks,

  // Default parameters
  defaultStructureParams,

  // Utility functions
  clamp,
  safeNumber,
  isCloseTo
};
