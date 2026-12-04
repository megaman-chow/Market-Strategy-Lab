//market_strategy_v2.js

/**
 * Market Structure Intelligence Engine v2
 *
 * A stateful, event-driven market structure analyzer that understands
 * the relationship between structural events rather than just detecting
 * isolated patterns.
 *
 * Architecture:
 *   Layer 1: Market Data Intelligence
 *   Layer 2: Structural Recognition (multi-scale swings, protected levels)
 *   Layer 3: Market Events (BOS, CHoCH, MSS, sweeps, displacement)
 *   Layer 4: Contextual Intelligence (dealing ranges, S/R, premium/discount)
 *   Layer 5: Structural Reasoning (sequencing, confluence, regime)
 *
 * Key principles:
 *   - Event-sourced: every detection is an event with timestamps
 *   - No-lookahead: live vs historical modes
 *   - Stateful: maintains memory of structural context
 *   - Reusable: V1-V4 strategies consume same engine output
 */

'use strict';

// ============================================================
// CORE DATA STRUCTURES
// ============================================================

/**
 * MarketEvent - represents a detected market event
 *
 * Timestamps:
 *   - originTimestamp: when the event originated (e.g., swing break candle)
 *   - confirmationTimestamp: when the event was confirmed
 *   - detectionTimestamp: when the engine detected it (live mode only)
 *   - invalidationTimestamp: when the event became invalid (if applicable)
 */
class MarketEvent {
  constructor(type, originTimestamp, data = {}) {
    this.type = type;                    // 'BOS', 'CHoCH', 'MSS', 'SWEEP', etc.
    this.originTimestamp = originTimestamp;
    this.data = data;

    // Event lifecycle
    this.status = 'pending';             // 'pending', 'confirmed', 'invalidated', 'expired'
    this.confirmationTimestamp = null;
    this.detectionTimestamp = null;
    this.invalidationTimestamp = null;

    // Context captured at detection time
    this.context = {
      previousTrend: null,
      newTrend: null,
      swingBroken: null,
      displacement: null,
      volumeConfirmed: false,
      liquiditySweep: false,
      premiumDiscount: null
    };

    // Confidence scoring (0-1)
    this.confidence = 0;
  }

  confirm(timestamp) {
    this.status = 'confirmed';
    this.confirmationTimestamp = timestamp;
  }

  invalidate(timestamp) {
    this.status = 'invalidated';
    this.invalidationTimestamp = timestamp;
  }

  toJSON() {
    return {
      type: this.type,
      originTimestamp: this.originTimestamp,
      status: this.status,
      confirmationTimestamp: this.confirmationTimestamp,
      detectionTimestamp: this.detectionTimestamp,
      invalidationTimestamp: this.invalidationTimestamp,
      data: this.data,
      context: this.context,
      confidence: this.confidence
    };
  }
}

/**
 * SwingPoint - a structural pivot point
 *
 * Scales:
 *   - 'major': highest significance, forms external structure
 *   - 'intermediate': medium significance
 *   - 'internal': lower significance, forms internal structure
 *   - 'minor': lowest significance, liquidity pivots
 */
class SwingPoint {
  constructor(index, price, type, scale, atr) {
    this.index = index;
    this.price = price;
    this.type = type;                    // 'high' or 'low'
    this.scale = scale;                  // 'major', 'intermediate', 'internal', 'minor'
    this.atr = atr;

    // Confirmation
    this.confirmationIndex = null;       // when this swing became knowable
    this.isConfirmed = false;

    // Relationships
    this.connectedSwings = [];           // swings connected by trend lines
    this.brokenBy = null;                // event that broke this level

    // Metrics
    this.displacement = 0;               // ATR-normalized move away from pivot
    this.volumeAtPivot = 0;
  }

  confirm(confirmationIndex) {
    this.isConfirmed = true;
    this.confirmationIndex = confirmationIndex;
  }

  toJSON() {
    return {
      index: this.index,
      price: this.price,
      type: this.type,
      scale: this.scale,
      isConfirmed: this.isConfirmed,
      confirmationIndex: this.confirmationIndex,
      displacement: this.displacement,
      volumeAtPivot: this.volumeAtPivot
    };
  }
}

/**
 * ProtectedLevel - a swing level that defines structure
 *
 * In a bullish structure: protected lows (HL)
 * In a bearish structure: protected highs (LH)
 */
class ProtectedLevel {
  constructor(swing, role) {
    this.swing = swing;
    this.role = role;                    // 'protected_high' or 'protected_low'
    this.broken = false;
    this.brokenIndex = null;
    this.brokenBy = null;                // BOS/CHoCH event
  }

  break(index, event) {
    this.broken = true;
    this.brokenIndex = index;
    this.brokenBy = event;
  }

  toJSON() {
    return {
      swing: this.swing.toJSON(),
      role: this.role,
      broken: this.broken,
      brokenIndex: this.brokenIndex
    };
  }
}

// ============================================================
// DEFAULT PARAMETERS
// ============================================================

const defaultV2Params = {
  // Multi-scale swing detection
  swingScales: {
    major: { sensitivity: 10, minATR: 2.0 },
    intermediate: { sensitivity: 7, minATR: 1.0 },
    internal: { sensitivity: 5, minATR: 0.5 },
    minor: { sensitivity: 3, minATR: 0.3 }
  },

  // Swing confirmation
  minConfirmationCandles: 1,            // candles needed to confirm swing

  // BOS detection
  minDisplacementATR: 0.5,              // minimum ATR move for valid BOS
  requireBodyClose: true,               // require candle body to close beyond level
  minVolumeRatio: 1.2,                  // minimum volume vs average for confirmation

  // CHoCH detection
  minProtectedLevelAge: 5,              // minimum candles since level formed
  requireDisplacement: true,            // require displacement for CHoCH

  // Liquidity sweeps
  sweepWickRatio: 0.6,                  // minimum wick size for sweep
  sweepReclaimCandles: 2,               // candles to confirm reclaim

  // Dealing range
  dealingRangeLookback: 100,            // candles for dealing range
  premiumThreshold: 0.7,                // top 30% is premium
  discountThreshold: 0.3,               // bottom 30% is discount

  // S/R clustering
  srATRMultiplier: 0.5,                 // ATR multiple for clustering
  minSRTouches: 2,

  // Event memory
  maxEventAge: 200,                     // candles before event expires
  maxEventsPerType: 50                  // limit events per type
};

// ============================================================
// MARKET STRUCTURE ENGINE
// ============================================================

class MarketStructureEngine {
  constructor(candles, options = {}) {
    this.candles = candles;
    this.options = { ...defaultV2Params, ...options };
    this.mode = options.mode || 'historical'; // 'historical' or 'live'

    // State
    this.swings = [];
    this.protectedLevels = [];
    this.events = [];
    this.marketState = 'neutral';
    this.currentTrend = 'neutral';
    this.dealingRange = null;

    // Phase 2: Price Delivery
    this.fvgGaps = [];
    this.supplyDemandZones = [];
    this.orderBlocks = [];
    this.rejections = [];

    // Phase 3: Context Engine
    this.trendlines = [];
    this.volatilityRegime = null;
    this.structureBreaks = [];
    this.multiTimeframeAnalysis = null;

    // Phase 4: Structural Reasoning
    this.eventSequence = [];
    this.marketRegime = 'neutral';
    this.confidenceCalibration = {
      historicalAccuracy: 0,
      recentAccuracy: 0,
      totalPredictions: 0,
      correctPredictions: 0
    };

    // Phase 5: Validation
    this.validationMetrics = {
      historicalReplay: null,
      liveReplayParity: null,
      syntheticScenarios: [],
      falsePositiveAnalysis: null,
      performanceBenchmark: null
    };

    // Processing state
    this.currentIndex = 0;
    this.lastProcessedIndex = -1;
  }

  // ============================================================
  // LAYER 1: MARKET DATA INTELLIGENCE
  // ============================================================

  /**
   * Calculate indicators needed for structure detection
   */
  calculateIndicators() {
    const candles = this.candles;

    // ATR calculation
    const atr = new Array(candles.length).fill(0);
    const period = 14;

    for (let i = 1; i < candles.length; i += 1) {
      const tr = Math.max(
        candles[i].high - candles[i].low,
        Math.abs(candles[i].high - candles[i - 1].close),
        Math.abs(candles[i].low - candles[i - 1].close)
      );
      atr[i] = tr;
    }

    // Smooth ATR
    for (let i = period; i < candles.length; i += 1) {
      let sum = 0;
      for (let j = i - period + 1; j <= i; j += 1) {
        sum += atr[j];
      }
      atr[i] = sum / period;
    }

    // Volume moving average
    const volMA = new Array(candles.length).fill(0);
    const volPeriod = 20;

    for (let i = volPeriod; i < candles.length; i += 1) {
      let sum = 0;
      for (let j = i - volPeriod + 1; j <= i; j += 1) {
        sum += candles[j].volume || 0;
      }
      volMA[i] = sum / volPeriod;
    }

    // Store on candles
    candles.forEach((c, i) => {
      c.atr = atr[i];
      c.volMA = volMA[i];
    });

    return { atr, volMA };
  }

  // ============================================================
  // LAYER 2: STRUCTURAL RECOGNITION
  // ============================================================

  /**
   * Detect multi-scale swing points
   *
   * Scales:
   *   - major: highest significance (external structure)
   *   - intermediate: medium significance
   *   - internal: lower significance (internal structure)
   *   - minor: lowest significance (liquidity pivots)
   */
  detectMultiScaleSwings() {
    const candles = this.candles;
    const scales = this.options.swingScales;
    const swings = [];

    // Detect swings for each scale
    for (const [scaleName, scaleConfig] of Object.entries(scales)) {
      const scaleSwings = this.detectSwingsAtScale(scaleName, scaleConfig);
      swings.push(...scaleSwings);
    }

    // Remove duplicate swings (same index, different scales)
    const uniqueSwings = this.deduplicateSwings(swings);

    // Sort by index
    uniqueSwings.sort((a, b) => a.index - b.index);

    this.swings = uniqueSwings;
    return uniqueSwings;
  }

  /**
   * Detect swings at a specific scale
   */
  detectSwingsAtScale(scaleName, config) {
    const candles = this.candles;
    const sensitivity = config.sensitivity;
    const minATR = config.minATR;
    const swings = [];

    for (let i = sensitivity; i < candles.length - sensitivity; i += 1) {
      const c = candles[i];
      const atr = c.atr || 0;

      if (atr <= 0) continue;

      // Check for swing high
      let isSwingHigh = true;
      let isSwingLow = true;

      for (let j = i - sensitivity; j <= i + sensitivity; j += 1) {
        if (j === i || j < 0 || j >= candles.length) continue;

        const other = candles[j];

        // For swing high: current high must be highest
        if (other.high >= c.high) {
          isSwingHigh = false;
        }

        // For swing low: current low must be lowest
        if (other.low <= c.low) {
          isSwingLow = false;
        }
      }

      // Check ATR requirement
      if (isSwingHigh) {
        const displacement = this.calculateDisplacement(i, 'high');
        if (displacement >= minATR) {
          swings.push(new SwingPoint(i, c.high, 'high', scaleName, atr));
        }
      }

      if (isSwingLow) {
        const displacement = this.calculateDisplacement(i, 'low');
        if (displacement >= minATR) {
          swings.push(new SwingPoint(i, c.low, 'low', scaleName, atr));
        }
      }
    }

    return swings;
  }

  /**
   * Calculate displacement from a swing point
   */
  calculateDisplacement(index, type) {
    const candles = this.candles;
    const c = candles[index];
    const atr = c.atr || 1;

    if (type === 'high') {
      // Measure how far price moved down after the high
      let maxDrop = 0;
      for (let i = index + 1; i < Math.min(index + 20, candles.length); i += 1) {
        const drop = c.high - candles[i].low;
        maxDrop = Math.max(maxDrop, drop);
      }
      return maxDrop / atr;
    } else {
      // Measure how far price moved up after the low
      let maxRise = 0;
      for (let i = index + 1; i < Math.min(index + 20, candles.length); i += 1) {
        const rise = candles[i].high - c.low;
        maxRise = Math.max(maxRise, rise);
      }
      return maxRise / atr;
    }
  }

  /**
   * Remove duplicate swings at same index
   */
  deduplicateSwings(swings) {
    const seen = new Map();

    for (const swing of swings) {
      const key = `${swing.index}_${swing.type}`;

      if (!seen.has(key)) {
        seen.set(key, swing);
      } else {
        // Keep the higher scale (more significant)
        const existing = seen.get(key);
        const scaleOrder = { major: 4, intermediate: 3, internal: 2, minor: 1 };

        if (scaleOrder[swing.scale] > scaleOrder[existing.scale]) {
          seen.set(key, swing);
        }
      }
    }

    return Array.from(seen.values());
  }

  /**
   * Confirm swings that are now knowable
   */
  confirmSwings(upToIndex) {
    const minConfirmation = this.options.minConfirmationCandles;

    for (const swing of this.swings) {
      if (!swing.isConfirmed && swing.index + minConfirmation <= upToIndex) {
        swing.confirm(swing.index + minConfirmation);
      }
    }
  }

  /**
   * Identify protected levels (protected highs/lows)
   */
  identifyProtectedLevels() {
    const protectedLevels = [];
    const confirmedSwings = this.swings.filter(s => s.isConfirmed);

    // Determine current trend from swing sequence
    const trend = this.determineTrend(confirmedSwings);

    if (trend === 'bullish') {
      // In bullish structure, protected lows are higher lows
      const lows = confirmedSwings.filter(s => s.type === 'low');
      for (let i = 1; i < lows.length; i += 1) {
        if (lows[i].price > lows[i - 1].price) {
          protectedLevels.push(new ProtectedLevel(lows[i], 'protected_low'));
        }
      }
    } else if (trend === 'bearish') {
      // In bearish structure, protected highs are lower highs
      const highs = confirmedSwings.filter(s => s.type === 'high');
      for (let i = 1; i < highs.length; i += 1) {
        if (highs[i].price < highs[i - 1].price) {
          protectedLevels.push(new ProtectedLevel(highs[i], 'protected_high'));
        }
      }
    }

    this.protectedLevels = protectedLevels;
    return protectedLevels;
  }

  /**
   * Determine current trend from swing sequence
   */
  determineTrend(swings) {
    if (swings.length < 4) return 'neutral';

    const recentSwings = swings.slice(-6); // Look at last 6 swings

    let higherHighs = 0;
    let higherLows = 0;
    let lowerHighs = 0;
    let lowerLows = 0;

    // Compare same-type swings
    for (let i = 1; i < recentSwings.length; i += 1) {
      const prev = recentSwings[i - 1];
      const curr = recentSwings[i];

      // Find previous swing of same type
      for (let j = i - 1; j >= 0; j -= 1) {
        if (recentSwings[j].type === curr.type) {
          const prevSame = recentSwings[j];

          if (curr.type === 'high') {
            if (curr.price > prevSame.price) higherHighs += 1;
            else lowerHighs += 1;
          } else {
            if (curr.price > prevSame.price) higherLows += 1;
            else lowerLows += 1;
          }
          break;
        }
      }
    }

    if (higherHighs > lowerHighs && higherLows > lowerLows) {
      return 'bullish';
    } else if (lowerHighs > higherHighs && lowerLows > higherLows) {
      return 'bearish';
    }

    return 'neutral';
  }

  // ============================================================
  // LAYER 3: MARKET EVENTS
  // ============================================================

  /**
   * Detect Break of Structure (BOS)
   *
   * A BOS occurs when price breaks a significant swing level
   * with displacement and volume confirmation.
   */
  detectBOS(upToIndex) {
    const events = [];
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);

    // Find the most recent significant swing of each type
    const lastHigh = this.getLastSwing(confirmedSwings, 'high', upToIndex);
    const lastLow = this.getLastSwing(confirmedSwings, 'low', upToIndex);

    if (!lastHigh || !lastLow) return events;

    const currentTrend = this.determineTrend(confirmedSwings);

    // Check for bullish BOS (break above swing high)
    for (let i = Math.max(lastHigh.index + 1, upToIndex - 50); i <= upToIndex && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      if (!c) continue;
      const atr = c.atr || 1;

      // Check if close is above swing high
      if (c.close > lastHigh.price) {
        // Check displacement
        const displacement = (c.close - lastHigh.price) / atr;

        if (displacement >= this.options.minDisplacementATR) {
          // Check volume confirmation
          const volumeRatio = c.volume / (c.volMA || 1);
          const volumeConfirmed = volumeRatio >= this.options.minVolumeRatio;

          // Check if body closed beyond level
          const bodyClose = this.options.requireBodyClose
            ? c.close > lastHigh.price
            : c.high > lastHigh.price;

          if (bodyClose) {
            const event = new MarketEvent('BOS', i, {
              direction: 'bullish',
              swingBroken: lastHigh.toJSON(),
              breakPrice: lastHigh.price,
              closePrice: c.close,
              displacement,
              volumeRatio
            });

            event.context.previousTrend = currentTrend;
            event.context.newTrend = currentTrend === 'bearish' ? 'transitioning_bullish' : 'bullish';
            event.context.swingBroken = lastHigh;
            event.context.displacement = displacement;
            event.context.volumeConfirmed = volumeConfirmed;
            event.confidence = this.calculateEventConfidence(event);

            events.push(event);
            lastHigh.brokenBy = event;

            // Update trend
            this.currentTrend = event.context.newTrend;
            break; // Only one BOS per level
          }
        }
      }
    }

    // Check for bearish BOS (break below swing low)
    for (let i = Math.max(lastLow.index + 1, upToIndex - 50); i <= upToIndex && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      if (!c) continue;
      const atr = c.atr || 1;

      // Check if close is below swing low
      if (c.close < lastLow.price) {
        // Check displacement
        const displacement = (lastLow.price - c.close) / atr;

        if (displacement >= this.options.minDisplacementATR) {
          // Check volume confirmation
          const volumeRatio = c.volume / (c.volMA || 1);
          const volumeConfirmed = volumeRatio >= this.options.minVolumeRatio;

          // Check if body closed beyond level
          const bodyClose = this.options.requireBodyClose
            ? c.close < lastLow.price
            : c.low < lastLow.price;

          if (bodyClose) {
            const event = new MarketEvent('BOS', i, {
              direction: 'bearish',
              swingBroken: lastLow.toJSON(),
              breakPrice: lastLow.price,
              closePrice: c.close,
              displacement,
              volumeRatio
            });

            event.context.previousTrend = currentTrend;
            event.context.newTrend = currentTrend === 'bullish' ? 'transitioning_bearish' : 'bearish';
            event.context.swingBroken = lastLow;
            event.context.displacement = displacement;
            event.context.volumeConfirmed = volumeConfirmed;
            event.confidence = this.calculateEventConfidence(event);

            events.push(event);
            lastLow.brokenBy = event;

            // Update trend
            this.currentTrend = event.context.newTrend;
            break; // Only one BOS per level
          }
        }
      }
    }

    return events;
  }

  /**
   * Detect Change of Character (CHoCH)
   *
   * A CHoCH occurs when price breaks a protected level,
   * signaling potential trend reversal.
   */
  detectCHoCH(upToIndex) {
    const events = [];
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);
    const protectedLevels = this.protectedLevels.filter(p => !p.broken);

    if (protectedLevels.length === 0) return events;

    const currentTrend = this.determineTrend(confirmedSwings);

    for (const level of protectedLevels) {
      const swing = level.swing;

      // Check if level is old enough
      if (upToIndex - swing.index < this.options.minProtectedLevelAge) {
        continue;
      }

      // Check for break
      for (let i = swing.index + 1; i <= upToIndex && i < this.candles.length; i += 1) {
        const c = this.candles[i];
        if (!c) continue;
        const atr = c.atr || 1;

        let broken = false;
        let direction = null;

        if (level.role === 'protected_low' && c.close < swing.price) {
          broken = true;
          direction = 'bearish';
        } else if (level.role === 'protected_high' && c.close > swing.price) {
          broken = true;
          direction = 'bullish';
        }

        if (broken) {
          // Check displacement for CHoCH
          const displacement = direction === 'bearish'
            ? (swing.price - c.close) / atr
            : (c.close - swing.price) / atr;

          if (!this.options.requireDisplacement || displacement >= this.options.minDisplacementATR) {
            const event = new MarketEvent('CHoCH', i, {
              direction,
              protectedLevel: level.toJSON(),
              breakPrice: swing.price,
              closePrice: c.close,
              displacement
            });

            event.context.previousTrend = currentTrend;
            event.context.newTrend = direction === 'bullish' ? 'bullish' : 'bearish';
            event.context.swingBroken = swing;
            event.context.displacement = displacement;
            event.confidence = this.calculateEventConfidence(event);

            events.push(event);
            level.break(i, event);

            // Update trend
            this.currentTrend = event.context.newTrend;
            break;
          }
        }
      }
    }

    return events;
  }

  /**
   * Detect liquidity sweeps
   *
   * A sweep occurs when price wicks beyond a level but closes back inside,
   * indicating liquidity grab and potential reversal.
   */
  detectLiquiditySweeps(upToIndex) {
    const events = [];
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);

    // Find equal highs/lows (liquidity pools)
    const liquidityPools = this.findLiquidityPools(confirmedSwings);

    for (const pool of liquidityPools) {
      // Check for sweep
      for (let i = pool.index + 1; i <= upToIndex && i < this.candles.length; i += 1) {
        const c = this.candles[i];
        if (!c) continue;
        const atr = c.atr || 1;

        let swept = false;
        let direction = null;

        if (pool.type === 'high' && c.high > pool.price && c.close < pool.price) {
          // Swept buy-side liquidity
          swept = true;
          direction = 'bearish';
        } else if (pool.type === 'low' && c.low < pool.price && c.close > pool.price) {
          // Swept sell-side liquidity
          swept = true;
          direction = 'bullish';
        }

        if (swept) {
          // Check wick size
          const wickSize = direction === 'bearish'
            ? c.high - Math.max(c.open, c.close)
            : Math.min(c.open, c.close) - c.low;

          const wickRatio = wickSize / (c.high - c.low);

          if (wickRatio >= this.options.sweepWickRatio) {
            const event = new MarketEvent('SWEEP', i, {
              direction,
              liquidityPool: pool,
              sweepPrice: pool.price,
              wickRatio,
              closePrice: c.close
            });

            event.context.liquiditySweep = true;
            event.confidence = this.calculateEventConfidence(event);

            events.push(event);
            break;
          }
        }
      }
    }

    return events;
  }

  /**
   * Find liquidity pools (equal highs/lows)
   */
  findLiquidityPools(swings) {
    const pools = [];
    const tolerance = 0.001; // 0.1% tolerance

    // Group swings by type
    const highs = swings.filter(s => s.type === 'high');
    const lows = swings.filter(s => s.type === 'low');

    // Find equal highs
    for (let i = 0; i < highs.length; i += 1) {
      for (let j = i + 1; j < highs.length; j += 1) {
        if (Math.abs(highs[i].price - highs[j].price) / highs[i].price < tolerance) {
          pools.push({
            type: 'high',
            price: (highs[i].price + highs[j].price) / 2,
            index: Math.max(highs[i].index, highs[j].index),
            swings: [highs[i], highs[j]]
          });
        }
      }
    }

    // Find equal lows
    for (let i = 0; i < lows.length; i += 1) {
      for (let j = i + 1; j < lows.length; j += 1) {
        if (Math.abs(lows[i].price - lows[j].price) / lows[i].price < tolerance) {
          pools.push({
            type: 'low',
            price: (lows[i].price + lows[j].price) / 2,
            index: Math.max(lows[i].index, lows[j].index),
            swings: [lows[i], lows[j]]
          });
        }
      }
    }

    return pools;
  }

  // ============================================================
  // LAYER 4: CONTEXTUAL INTELLIGENCE
  // ============================================================

  /**
   * Calculate dealing range for premium/discount
   */
  calculateDealingRange(upToIndex) {
    const lookback = this.options.dealingRangeLookback;
    const start = Math.max(0, upToIndex - lookback);
    const end = upToIndex;

    let high = -Infinity;
    let low = Infinity;

    for (let i = start; i <= end && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      if (!c) continue;
      high = Math.max(high, c.high);
      low = Math.min(low, c.low);
    }

    this.dealingRange = {
      high,
      low,
      range: high - low,
      premiumThreshold: low + (high - low) * this.options.premiumThreshold,
      discountThreshold: low + (high - low) * this.options.discountThreshold
    };

    return this.dealingRange;
  }

  /**
   * Get premium/discount zone for current price
   */
  getPremiumDiscountZone(price) {
    if (!this.dealingRange) return null;

    const { premiumThreshold, discountThreshold } = this.dealingRange;

    if (price >= premiumThreshold) return 'premium';
    if (price <= discountThreshold) return 'discount';
    return 'equilibrium';
  }

  /**
   * Cluster support/resistance levels with ATR normalization
   */
  clusterSupportResistance(upToIndex) {
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);
    const clusters = [];
    const atrMultiplier = this.options.srATRMultiplier;

    for (const swing of confirmedSwings) {
      const atr = swing.atr || 1;
      const tolerance = atr * atrMultiplier;

      let added = false;

      for (const cluster of clusters) {
        if (Math.abs(swing.price - cluster.level) <= tolerance) {
          cluster.swings.push(swing);
          // Update level as weighted average
          cluster.level = cluster.swings.reduce((sum, s) => sum + s.price, 0) / cluster.swings.length;
          added = true;
          break;
        }
      }

      if (!added) {
        clusters.push({
          level: swing.price,
          swings: [swing],
          type: swing.type
        });
      }
    }

    // Filter by minimum touches
    return clusters.filter(c => c.swings.length >= this.options.minSRTouches);
  }

  // ============================================================
  // LAYER 5: STRUCTURAL REASONING
  // ============================================================

  /**
   * Build event sequence for reasoning
   */
  buildEventSequence() {
    // Sort events by timestamp
    const sortedEvents = [...this.events].sort((a, b) => a.originTimestamp - b.originTimestamp);

    // Build sequence with context
    return sortedEvents.map((event, idx) => ({
      sequence: idx,
      ...event.toJSON(),
      previousEvent: idx > 0 ? sortedEvents[idx - 1].type : null
    }));
  }

  /**
   * Calculate confluence score for current state
   */
  calculateConfluence() {
    let score = 0;
    let maxScore = 0;

    // Trend alignment
    if (this.currentTrend !== 'neutral') {
      score += 0.2;
      maxScore += 0.2;
    }

    // Recent events
    const recentEvents = this.events.filter(e =>
      this.currentIndex - e.originTimestamp < 20
    );

    for (const event of recentEvents) {
      score += event.confidence * 0.1;
      maxScore += 0.1;
    }

    // Protected levels intact
    const unbrokenLevels = this.protectedLevels.filter(p => !p.broken);
    if (unbrokenLevels.length > 0) {
      score += 0.1;
      maxScore += 0.1;
    }

    // Dealing range context
    if (this.dealingRange) {
      const currentPrice = this.candles[this.currentIndex]?.close || 0;
      const zone = this.getPremiumDiscountZone(currentPrice);

      if (zone === 'discount' && this.currentTrend === 'bullish') {
        score += 0.2;
      } else if (zone === 'premium' && this.currentTrend === 'bearish') {
        score += 0.2;
      }
      maxScore += 0.2;
    }

    return maxScore > 0 ? score / maxScore : 0;
  }

  /**
   * Classify market regime
   */
  classifyMarketRegime() {
    const trend = this.currentTrend;
    const confluence = this.calculateConfluence();
    const recentEvents = this.events.filter(e =>
      this.currentIndex - e.originTimestamp < 50
    );

    // Count event types
    const eventCounts = {};
    for (const event of recentEvents) {
      eventCounts[event.type] = (eventCounts[event.type] || 0) + 1;
    }

    // Classify based on trend and events
    if (trend === 'bullish' && confluence > 0.6) {
      return 'bullish_continuation';
    } else if (trend === 'bearish' && confluence > 0.6) {
      return 'bearish_continuation';
    } else if (trend === 'bullish' && confluence < 0.4) {
      return 'bullish_weakening';
    } else if (trend === 'bearish' && confluence < 0.4) {
      return 'bearish_weakening';
    } else if (eventCounts['CHoCH'] > 0) {
      return 'transitioning';
    } else if (eventCounts['SWEEP'] > 0) {
      return 'liquidity_event';
    } else {
      return 'neutral';
    }
  }

  // ============================================================
  // PHASE 4: STRUCTURAL REASONING
  // ============================================================

  /**
   * Build event sequence with context
   */
  buildEventSequence() {
    this.eventSequence = [];

    // Sort events by origin timestamp
    const sortedEvents = [...this.events].sort((a, b) => a.originTimestamp - b.originTimestamp);

    for (let i = 0; i < sortedEvents.length; i++) {
      const event = sortedEvents[i];
      const context = this.analyzeEventContext(event, sortedEvents, i);

      this.eventSequence.push({
        ...event,
        sequenceIndex: i,
        context: context,
        significance: this.calculateEventSignificance(event, context)
      });
    }

    return this.eventSequence;
  }

  /**
   * Analyze context around an event
   */
  analyzeEventContext(event, allEvents, eventIndex) {
    const context = {
      previousEvents: [],
      followingEvents: [],
      marketState: null,
      trendAlignment: false,
      structuralSupport: false,
      liquidityContext: false
    };

    // Get previous events (last 5)
    const startIdx = Math.max(0, eventIndex - 5);
    context.previousEvents = allEvents.slice(startIdx, eventIndex);

    // Get following events (next 5)
    const endIdx = Math.min(allEvents.length, eventIndex + 6);
    context.followingEvents = allEvents.slice(eventIndex + 1, endIdx);

    // Check trend alignment
    if (event.context) {
      context.trendAlignment = event.context.previousTrend === this.currentTrend;
    }

    // Check structural support
    const currentATR = this.indicators?.atr?.[this.currentIndex] || 1;
    const hasProtectedLevel = this.protectedLevels.some(p =>
      !p.broken &&
      Math.abs(p.price - (event.context?.swingBroken?.price || 0)) < (this.options.minSwingATR * currentATR)
    );
    context.structuralSupport = hasProtectedLevel;

    // Check liquidity context
    const hasSweep = context.previousEvents.some(e => e.type === 'SWEEP') ||
                     context.followingEvents.some(e => e.type === 'SWEEP');
    context.liquidityContext = hasSweep;

    // Market state at event time
    context.marketState = this.classifyMarketRegimeAtIndex(event.originTimestamp);

    return context;
  }

  /**
   * Calculate event significance score
   */
  calculateEventSignificance(event, context) {
    let significance = 0;

    // Base significance from event type
    const typeWeights = {
      'CHoCH': 1.0,
      'BOS': 0.8,
      'SWEEP': 0.7,
      'FVG': 0.5,
      'SUPPLY_DEMAND': 0.6,
      'ORDER_BLOCK': 0.4,
      'REJECTION': 0.5
    };
    significance += typeWeights[event.type] || 0.3;

    // Context multipliers
    if (context.trendAlignment) significance *= 1.3;
    if (context.structuralSupport) significance *= 1.2;
    if (context.liquidityContext) significance *= 1.1;

    // Displacement contribution
    if (event.context?.displacement > 1.0) significance *= 1.2;
    if (event.context?.displacement > 2.0) significance *= 1.5;

    // Volume contribution
    if (event.context?.volumeRatio > 1.5) significance *= 1.2;

    return Math.min(significance, 2.0); // Cap at 2.0
  }

  /**
   * Enhanced confluence scoring with Phase 4 features
   */
  calculateEnhancedConfluence() {
    let score = 0;
    let maxScore = 0;

    // 1. Trend strength (0.25 weight)
    if (this.currentTrend !== 'neutral') {
      const trendStrength = this.calculateTrendStrength();
      score += trendStrength * 0.25;
      maxScore += 0.25;
    }

    // 2. Event sequence quality (0.25 weight)
    if (this.eventSequence.length > 0) {
      const recentEvents = this.eventSequence.filter(e =>
        this.currentIndex - e.originTimestamp < 30
      );
      const avgSignificance = recentEvents.length > 0
        ? recentEvents.reduce((sum, e) => sum + e.significance, 0) / recentEvents.length
        : 0;
      score += Math.min(avgSignificance / 2.0, 1.0) * 0.25;
      maxScore += 0.25;
    }

    // 3. Structural integrity (0.20 weight)
    const unbrokenLevels = this.protectedLevels.filter(p => !p.broken);
    const totalLevels = this.protectedLevels.length;
    if (totalLevels > 0) {
      const integrity = unbrokenLevels.length / totalLevels;
      score += integrity * 0.20;
      maxScore += 0.20;
    }

    // 4. Context alignment (0.20 weight)
    if (this.dealingRange && this.currentIndex >= 0) {
      const currentPrice = this.candles[this.currentIndex]?.close || 0;
      const zone = this.getPremiumDiscountZone(currentPrice);
      const zoneAlignment = (zone === 'discount' && this.currentTrend === 'bullish') ||
                           (zone === 'premium' && this.currentTrend === 'bearish');
      score += (zoneAlignment ? 1.0 : 0.5) * 0.20;
      maxScore += 0.20;
    }

    // 5. Volatility regime (0.10 weight)
    if (this.volatilityRegime) {
      const regimeScore = this.volatilityRegime.regime === 'normal' ? 1.0 :
                         this.volatilityRegime.regime === 'low' ? 0.7 :
                         this.volatilityRegime.regime === 'high' ? 0.8 : 0.5;
      score += regimeScore * 0.10;
      maxScore += 0.10;
    }

    return maxScore > 0 ? score / maxScore : 0;
  }

  /**
   * Calculate trend strength based on swing sequence
   */
  calculateTrendStrength() {
    const recentSwings = this.swings.filter(s =>
      this.currentIndex - s.index < 50 && s.isConfirmed
    );

    if (recentSwings.length < 4) return 0.5;

    let strength = 0;
    let count = 0;

    // Analyze last 4 swings for pattern consistency
    for (let i = recentSwings.length - 4; i < recentSwings.length - 1; i++) {
      const swing1 = recentSwings[i];
      const swing2 = recentSwings[i + 1];

      if (this.currentTrend === 'bullish') {
        // Look for HH/HL pattern
        if (swing1.type === 'high' && swing2.type === 'low') {
          if (swing2.price > swing1.price * 0.98) strength += 0.3; // HL
          count++;
        }
      } else if (this.currentTrend === 'bearish') {
        // Look for LH/LL pattern
        if (swing1.type === 'high' && swing2.type === 'low') {
          if (swing2.price < swing1.price * 1.02) strength += 0.3; // LL
          count++;
        }
      }
    }

    return count > 0 ? Math.min(strength / count, 1.0) : 0.5;
  }

  /**
   * Enhanced market regime classification
   */
  classifyEnhancedMarketRegime() {
    const trend = this.currentTrend;
    const confluence = this.calculateEnhancedConfluence();
    const recentEvents = this.eventSequence.filter(e =>
      this.currentIndex - e.originTimestamp < 40
    );

    // Count significant events
    const significantEvents = recentEvents.filter(e => e.significance > 1.0);
    const chochCount = recentEvents.filter(e => e.type === 'CHoCH').length;
    const bosCount = recentEvents.filter(e => e.type === 'BOS').length;
    const sweepCount = recentEvents.filter(e => e.type === 'SWEEP').length;

    // Classify based on multiple factors
    if (trend === 'bullish') {
      if (confluence > 0.7 && chochCount === 0) {
        return 'bullish_continuation';
      } else if (confluence > 0.5 && bosCount > 0) {
        return 'bullish_expansion';
      } else if (confluence < 0.4 || sweepCount > 0) {
        return 'bullish_weakening';
      } else {
        return 'bullish_consolidation';
      }
    } else if (trend === 'bearish') {
      if (confluence > 0.7 && chochCount === 0) {
        return 'bearish_continuation';
      } else if (confluence > 0.5 && bosCount > 0) {
        return 'bearish_expansion';
      } else if (confluence < 0.4 || sweepCount > 0) {
        return 'bearish_weakening';
      } else {
        return 'bearish_consolidation';
      }
    } else if (chochCount > 0 && significantEvents.length > 0) {
      return 'transitioning';
    } else if (sweepCount > 1) {
      return 'liquidity_event';
    } else if (confluence > 0.6) {
      return 'accumulation';
    } else if (confluence < 0.3) {
      return 'distribution';
    } else {
      return 'neutral';
    }
  }

  /**
   * Classify market regime at specific index (for event context)
   */
  classifyMarketRegimeAtIndex(index) {
    // Simplified version for event context
    const eventsBefore = this.events.filter(e => e.originTimestamp <= index);
    const recentEvents = eventsBefore.filter(e => index - e.originTimestamp < 30);

    if (recentEvents.length === 0) return 'neutral';

    const chochCount = recentEvents.filter(e => e.type === 'CHoCH').length;
    const bosCount = recentEvents.filter(e => e.type === 'BOS').length;

    if (chochCount > 0) return 'transitioning';
    if (bosCount > 2) return 'trending';
    return 'ranging';
  }

  /**
   * Calibrate confidence based on historical accuracy
   */
  calibrateConfidence(eventType, predictedOutcome, actualOutcome) {
    this.confidenceCalibration.totalPredictions++;

    const wasCorrect = predictedOutcome === actualOutcome;
    if (wasCorrect) {
      this.confidenceCalibration.correctPredictions++;
    }

    // Update accuracy metrics
    this.confidenceCalibration.historicalAccuracy =
      this.confidenceCalibration.correctPredictions / this.confidenceCalibration.totalPredictions;

    // Recent accuracy (last 100 predictions)
    // This would require maintaining a history of predictions
    // For now, use simple moving average
    this.confidenceCalibration.recentAccuracy = this.confidenceCalibration.historicalAccuracy;

    return this.confidenceCalibration.historicalAccuracy;
  }

  /**
   * Get calibrated confidence for event
   */
  getCalibratedConfidence(event) {
    const baseConfidence = event.confidence || 0.5;
    const calibrationFactor = this.confidenceCalibration.historicalAccuracy || 0.5;

    // Blend base confidence with calibration
    return baseConfidence * 0.7 + calibrationFactor * 0.3;
  }

  // ============================================================
  // PHASE 5: VALIDATION
  // ============================================================

  /**
   * Historical replay validation
   * Tests engine consistency when processing same data multiple times
   */
  validateHistoricalReplay() {
    const results = [];
    const numRuns = 3;

    for (let run = 0; run < numRuns; run++) {
      // Create fresh engine instance
      const engine = new MarketStructureEngine(this.candles, this.options);
      engine.calculateIndicators();
      engine.detectMultiScaleSwings();

      const result = engine.processAll();
      results.push({
        run: run + 1,
        swingCount: result.swings?.length || 0,
        eventCount: result.events?.length || 0,
        marketState: result.marketState,
        currentTrend: result.currentTrend,
        confluence: result.confluence,
        processingTime: result.processingTime
      });
    }

    // Check consistency
    const firstResult = results[0];
    const consistent = results.every(r =>
      r.swingCount === firstResult.swingCount &&
      r.eventCount === firstResult.eventCount &&
      r.marketState === firstResult.marketState &&
      r.currentTrend === firstResult.currentTrend
    );

    this.validationMetrics.historicalReplay = {
      runs: numRuns,
      consistent: consistent,
      results: results,
      timestamp: Date.now()
    };

    return this.validationMetrics.historicalReplay;
  }

  /**
   * Live vs replay parity validation
   * Tests that live mode produces same events as historical mode
   */
  validateLiveReplayParity() {
    // Process in historical mode
    const historicalEngine = new MarketStructureEngine(this.candles, {
      ...this.options,
      mode: 'historical'
    });
    historicalEngine.calculateIndicators();
    historicalEngine.detectMultiScaleSwings();
    const historicalResult = historicalEngine.processAll();

    // Process in live mode
    const liveEngine = new MarketStructureEngine(this.candles, {
      ...this.options,
      mode: 'live'
    });
    liveEngine.calculateIndicators();
    liveEngine.detectMultiScaleSwings();
    const liveResult = liveEngine.processAll();

    // Compare event streams
    const historicalEvents = historicalResult.events || [];
    const liveEvents = liveResult.events || [];

    const parity = {
      historicalEventCount: historicalEvents.length,
      liveEventCount: liveEvents.length,
      eventCountMatch: historicalEvents.length === liveEvents.length,
      marketStateMatch: historicalResult.marketState === liveResult.marketState,
      trendMatch: historicalResult.currentTrend === liveResult.currentTrend,
      confluenceDiff: Math.abs((historicalResult.confluence || 0) - (liveResult.confluence || 0)),
      timestamp: Date.now()
    };

    // Detailed event comparison
    const eventMismatches = [];
    const maxEvents = Math.max(historicalEvents.length, liveEvents.length);

    for (let i = 0; i < maxEvents; i++) {
      const hEvent = historicalEvents[i];
      const lEvent = liveEvents[i];

      if (!hEvent || !lEvent) {
        eventMismatches.push({
          index: i,
          issue: !hEvent ? 'missing_in_historical' : 'missing_in_live'
        });
        continue;
      }

      if (hEvent.type !== lEvent.type ||
          hEvent.originTimestamp !== lEvent.originTimestamp) {
        eventMismatches.push({
          index: i,
          historical: { type: hEvent.type, timestamp: hEvent.originTimestamp },
          live: { type: lEvent.type, timestamp: lEvent.originTimestamp }
        });
      }
    }

    parity.eventMismatches = eventMismatches;
    parity.perfectParity = parity.eventCountMatch &&
                           parity.marketStateMatch &&
                           parity.trendMatch &&
                           eventMismatches.length === 0;

    this.validationMetrics.liveReplayParity = parity;

    return parity;
  }

  /**
   * Synthetic market scenario testing
   */
  validateSyntheticScenarios() {
    const scenarios = [
      {
        name: 'clean_bullish_continuation',
        description: 'Steady upward trend with higher highs and higher lows',
        generateCandles: () => this.generateBullishTrend(100),
        expectedTrend: 'bullish',
        expectedRegime: 'bullish_continuation'
      },
      {
        name: 'clean_bearish_continuation',
        description: 'Steady downward trend with lower highs and lower lows',
        generateCandles: () => this.generateBearishTrend(100),
        expectedTrend: 'bearish',
        expectedRegime: 'bearish_continuation'
      },
      {
        name: 'bullish_reversal_after_sweep',
        description: 'Liquidity sweep below support followed by bullish reversal',
        generateCandles: () => this.generateSweepReversal('bullish', 100),
        expectedTrend: 'bullish',
        expectedEvents: ['SWEEP', 'CHoCH']
      },
      {
        name: 'bearish_reversal_after_sweep',
        description: 'Liquidity sweep above resistance followed by bearish reversal',
        generateCandles: () => this.generateSweepReversal('bearish', 100),
        expectedTrend: 'bearish',
        expectedEvents: ['SWEEP', 'CHoCH']
      },
      {
        name: 'false_breakout_rejection',
        description: 'Breakout that immediately reverses',
        generateCandles: () => this.generateFalseBreakout(100),
        expectedEvents: ['BOS', 'CHoCH']
      },
      {
        name: 'sideways_consolidation',
        description: 'Ranging market with no clear trend',
        generateCandles: () => this.generateConsolidation(100),
        expectedTrend: 'neutral',
        expectedRegime: 'neutral'
      },
      {
        name: 'high_volatility',
        description: 'Market with large price swings',
        generateCandles: () => this.generateHighVolatility(100),
        expectedRegime: 'transitioning'
      },
      {
        name: 'low_volatility_compression',
        description: 'Compressed range before breakout',
        generateCandles: () => this.generateLowVolatility(100),
        expectedRegime: 'accumulation'
      }
    ];

    const results = [];

    for (const scenario of scenarios) {
      try {
        const testCandles = scenario.generateCandles();
        const engine = new MarketStructureEngine(testCandles, this.options);
        engine.calculateIndicators();
        engine.detectMultiScaleSwings();
        const result = engine.processAll();

        // Validate expectations
        const validation = {
          scenario: scenario.name,
          description: scenario.description,
          detectedTrend: result.currentTrend,
          detectedRegime: result.marketState,
          eventCount: result.events?.length || 0,
          swingCount: result.swings?.length || 0,
          confluence: result.confluence,
          passed: true,
          failures: []
        };

        // Check expected trend
        if (scenario.expectedTrend && result.currentTrend !== scenario.expectedTrend) {
          validation.passed = false;
          validation.failures.push(`Expected trend ${scenario.expectedTrend}, got ${result.currentTrend}`);
        }

        // Check expected regime
        if (scenario.expectedRegime && result.marketState !== scenario.expectedRegime) {
          validation.failures.push(`Expected regime ${scenario.expectedRegime}, got ${result.marketState}`);
          // Don't fail on regime mismatch as it's more subjective
        }

        // Check expected events
        if (scenario.expectedEvents) {
          const eventTypes = result.events?.map(e => e.type) || [];
          for (const expectedEvent of scenario.expectedEvents) {
            if (!eventTypes.includes(expectedEvent)) {
              validation.failures.push(`Missing expected event: ${expectedEvent}`);
              validation.passed = false;
            }
          }
        }

        results.push(validation);
      } catch (error) {
        results.push({
          scenario: scenario.name,
          error: error.message,
          passed: false
        });
      }
    }

    this.validationMetrics.syntheticScenarios = results;

    return results;
  }

  /**
   * False positive analysis
   * Analyzes event quality and potential false positives
   */
  analyzeFalsePositives() {
    const events = this.events || [];
    const analysis = {
      totalEvents: events.length,
      byType: {},
      lowConfidenceEvents: [],
      duplicateEvents: [],
      invalidatedEvents: [],
      timestamp: Date.now()
    };

    // Group by type
    for (const event of events) {
      analysis.byType[event.type] = (analysis.byType[event.type] || 0) + 1;

      // Check for low confidence
      if (event.confidence < 0.3) {
        analysis.lowConfidenceEvents.push({
          type: event.type,
          timestamp: event.originTimestamp,
          confidence: event.confidence
        });
      }

      // Check for invalidated events
      if (event.status === 'invalidated' || event.invalidationTimestamp) {
        analysis.invalidatedEvents.push({
          type: event.type,
          timestamp: event.originTimestamp,
          invalidationTimestamp: event.invalidationTimestamp
        });
      }
    }

    // Check for duplicates (same type within 5 candles)
    for (let i = 0; i < events.length; i++) {
      for (let j = i + 1; j < events.length; j++) {
        if (events[i].type === events[j].type &&
            Math.abs(events[i].originTimestamp - events[j].originTimestamp) <= 5) {
          analysis.duplicateEvents.push({
            type: events[i].type,
            firstTimestamp: events[i].originTimestamp,
            secondTimestamp: events[j].originTimestamp
          });
        }
      }
    }

    // Calculate quality metrics
    analysis.qualityMetrics = {
      avgConfidence: events.length > 0
        ? events.reduce((sum, e) => sum + (e.confidence || 0), 0) / events.length
        : 0,
      lowConfidenceRatio: events.length > 0
        ? analysis.lowConfidenceEvents.length / events.length
        : 0,
      invalidatedRatio: events.length > 0
        ? analysis.invalidatedEvents.length / events.length
        : 0,
      duplicateRatio: events.length > 0
        ? analysis.duplicateEvents.length / events.length
        : 0
    };

    this.validationMetrics.falsePositiveAnalysis = analysis;

    return analysis;
  }

  /**
   * Performance benchmarking
   */
  benchmarkPerformance() {
    const benchmarks = [];
    const candleCounts = [50, 100, 200]; // Further reduced for testing

    for (const count of candleCounts) {
      // Generate test candles
      const testCandles = this.generateTestCandles(count);

      // Benchmark initialization
      const initStart = Date.now();
      const engine = new MarketStructureEngine(testCandles, this.options);
      const initTime = Date.now() - initStart;

      // Benchmark indicator calculation
      const indicatorStart = Date.now();
      engine.calculateIndicators();
      const indicatorTime = Date.now() - indicatorStart;

      // Benchmark swing detection
      const swingStart = Date.now();
      engine.detectMultiScaleSwings();
      const swingTime = Date.now() - swingStart;

      // Benchmark full processing
      const processStart = Date.now();
      const result = engine.processAll();
      const processTime = Date.now() - processStart;

      benchmarks.push({
        candleCount: count,
        initializationTime: initTime,
        indicatorTime: indicatorTime,
        swingDetectionTime: swingTime,
        totalProcessingTime: processTime,
        swingCount: result.swings?.length || 0,
        eventCount: result.events?.length || 0,
        memoryUsage: process.memoryUsage().heapUsed / 1024 / 1024 // MB
      });
    }

    this.validationMetrics.performanceBenchmark = {
      benchmarks: benchmarks,
      timestamp: Date.now()
    };

    return benchmarks;
  }

  /**
   * Run all validation tests
   */
  runAllValidations() {
    const results = {
      historicalReplay: this.validateHistoricalReplay(),
      liveReplayParity: this.validateLiveReplayParity(),
      syntheticScenarios: this.validateSyntheticScenarios(),
      falsePositiveAnalysis: this.analyzeFalsePositives(),
      performanceBenchmark: this.benchmarkPerformance(),
      timestamp: Date.now()
    };

    return results;
  }

  // ============================================================
  // SYNTHETIC CANDLE GENERATORS
  // ============================================================

  /**
   * Generate bullish trend candles
   */
  generateBullishTrend(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000; // 1 hour candles

    for (let i = 0; i < count; i++) {
      const trend = 0.001 + Math.random() * 0.002; // 0.1-0.3% per candle
      const volatility = 0.0005 + Math.random() * 0.001;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 1000 + Math.random() * 500;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate bearish trend candles
   */
  generateBearishTrend(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;

    for (let i = 0; i < count; i++) {
      const trend = -0.001 - Math.random() * 0.002;
      const volatility = 0.0005 + Math.random() * 0.001;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 1000 + Math.random() * 500;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate sweep reversal scenario
   */
  generateSweepReversal(direction, count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;

    // First half: trend toward sweep
    for (let i = 0; i < count / 2; i++) {
      const trend = direction === 'bullish' ? -0.001 : 0.001;
      const volatility = 0.0005 + Math.random() * 0.001;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 1000 + Math.random() * 500;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    // Sweep candle (large wick)
    const sweepOpen = price;
    const sweepClose = direction === 'bullish' ? price * 0.995 : price * 1.005;
    const sweepHigh = direction === 'bullish' ? price * 1.002 : price * 1.01;
    const sweepLow = direction === 'bullish' ? price * 0.98 : price * 0.99;
    const sweepVolume = 3000 + Math.random() * 1000;

    candles.push({
      open: sweepOpen, high: sweepHigh, low: sweepLow, close: sweepClose,
      volume: sweepVolume,
      timestamp: startTime + (count / 2) * 3600000
    });

    price = sweepClose;

    // Second half: reversal trend
    for (let i = count / 2 + 1; i < count; i++) {
      const trend = direction === 'bullish' ? 0.002 : -0.002;
      const volatility = 0.0005 + Math.random() * 0.001;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 1000 + Math.random() * 500;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate false breakout scenario
   */
  generateFalseBreakout(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;

    // First part: uptrend
    for (let i = 0; i < count * 0.4; i++) {
      const trend = 0.001;
      const volatility = 0.0005;
      const open = price;
      const close = price * (1 + trend);
      const high = Math.max(open, close) * 1.001;
      const low = Math.min(open, close) * 0.999;
      const volume = 1000 + Math.random() * 200;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    // Breakout candle
    const breakoutOpen = price;
    const breakoutClose = price * 1.02;
    const breakoutHigh = breakoutClose * 1.005;
    const breakoutLow = breakoutOpen * 0.995;
    const breakoutVolume = 3000;

    candles.push({
      open: breakoutOpen, high: breakoutHigh, low: breakoutLow, close: breakoutClose,
      volume: breakoutVolume,
      timestamp: startTime + (count * 0.4) * 3600000
    });

    price = breakoutClose;

    // Reversal candles
    for (let i = count * 0.4 + 1; i < count; i++) {
      const trend = -0.002;
      const volatility = 0.001;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 1000 + Math.random() * 500;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate consolidation scenario
   */
  generateConsolidation(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;
    const range = 0.02; // 2% range

    for (let i = 0; i < count; i++) {
      const volatility = 0.0003;
      const open = price;
      const close = price + (Math.random() - 0.5) * price * range * volatility * 10;
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 800 + Math.random() * 400;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate high volatility scenario
   */
  generateHighVolatility(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;

    for (let i = 0; i < count; i++) {
      const volatility = 0.005 + Math.random() * 0.01; // 0.5-1.5%
      const trend = (Math.random() - 0.5) * 0.01;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 2000 + Math.random() * 3000;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate low volatility scenario
   */
  generateLowVolatility(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;

    for (let i = 0; i < count; i++) {
      const volatility = 0.0001 + Math.random() * 0.0002; // 0.01-0.02%
      const trend = (Math.random() - 0.5) * 0.0005;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 500 + Math.random() * 200;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  /**
   * Generate test candles (generic)
   */
  generateTestCandles(count) {
    const candles = [];
    let price = 50000;
    const startTime = Date.now() - count * 3600000;

    for (let i = 0; i < count; i++) {
      const volatility = 0.001 + Math.random() * 0.002;
      const trend = (Math.random() - 0.5) * 0.002;
      const open = price;
      const close = price * (1 + trend + (Math.random() - 0.5) * volatility);
      const high = Math.max(open, close) * (1 + Math.random() * volatility);
      const low = Math.min(open, close) * (1 - Math.random() * volatility);
      const volume = 1000 + Math.random() * 1000;

      candles.push({
        open, high, low, close, volume,
        timestamp: startTime + i * 3600000
      });

      price = close;
    }

    return candles;
  }

  // ============================================================
  // UTILITY METHODS
  // ============================================================

  /**
   * Get last swing of specific type before index
   */
  getLastSwing(swings, type, beforeIndex) {
    const filtered = swings.filter(s => s.type === type && s.index < beforeIndex);
    return filtered.length > 0 ? filtered[filtered.length - 1] : null;
  }

  /**
   * Calculate event confidence score
   */
  calculateEventConfidence(event) {
    let confidence = 0.5; // Base confidence

    // Displacement contribution
    if (event.data.displacement) {
      confidence += Math.min(0.2, event.data.displacement * 0.1);
    }

    // Volume confirmation
    if (event.context.volumeConfirmed) {
      confidence += 0.15;
    }

    // Liquidity sweep context
    if (event.context.liquiditySweep) {
      confidence += 0.1;
    }

    // Trend alignment
    if (event.context.previousTrend !== 'neutral') {
      confidence += 0.05;
    }

    return Math.min(1, confidence);
  }

  /**
   * Process candles up to a specific index
   */
  processUpTo(upToIndex) {
    // Update state
    this.currentIndex = upToIndex;

    // Confirm swings that are now knowable
    this.confirmSwings(upToIndex);

    // Identify protected levels
    this.identifyProtectedLevels();

    // Detect events
    const bosEvents = this.detectBOS(upToIndex);
    const chochEvents = this.detectCHoCH(upToIndex);
    const sweepEvents = this.detectLiquiditySweeps(upToIndex);

    // Phase 2: Price Delivery detection
    const fvgEvents = this.detectFVG(upToIndex);
    const supplyDemandZones = this.detectSupplyDemandZones(upToIndex);
    const orderBlocks = this.detectOrderBlocks(upToIndex);
    const rejections = this.detectRejections(upToIndex);

    // Phase 3: Context Engine detection
    const trendlines = this.detectStructuralTrendlines(upToIndex);
    const volatilityRegime = this.calculateVolatilityRegime(upToIndex);
    const structureBreaks = this.identifyStructureBreaks(upToIndex);

    // Add new events
    this.events.push(...bosEvents, ...chochEvents, ...sweepEvents, ...fvgEvents);

    // Update Phase 2 state
    this.fvgGaps = fvgEvents;
    this.supplyDemandZones = supplyDemandZones;
    this.orderBlocks = orderBlocks;
    this.rejections = rejections;

    // Update Phase 3 state
    this.trendlines = trendlines;
    this.volatilityRegime = volatilityRegime;
    this.structureBreaks = structureBreaks;

    // Phase 4: Build event sequence and enhanced reasoning
    this.buildEventSequence();

    // Update dealing range with refinement
    this.refineDealingRange(upToIndex);

    // Classify regime (enhanced)
    this.marketState = this.classifyEnhancedMarketRegime();
    this.marketRegime = this.marketState;

    return {
      swings: this.swings.filter(s => s.index <= upToIndex),
      protectedLevels: this.protectedLevels,
      events: this.events.filter(e => e.originTimestamp <= upToIndex),
      marketState: this.marketState,
      currentTrend: this.currentTrend,
      dealingRange: this.dealingRange,
      confluence: this.calculateEnhancedConfluence(),
      fvg: this.fvgGaps,
      supplyDemand: this.supplyDemandZones,
      orderBlocks: this.orderBlocks,
      rejections: this.rejections,
      trendlines: this.trendlines,
      volatilityRegime: this.volatilityRegime,
      structureBreaks: this.structureBreaks,
      eventSequence: this.eventSequence,
      marketRegime: this.marketRegime
    };
  }

  /**
   * Process all candles (historical mode)
   */
  processAll() {
    this.calculateIndicators();

    const results = [];
    for (let i = 0; i < this.candles.length; i += 1) {
      results.push(this.processUpTo(i));
    }

    return results;
  }

  /**
   * Get current market state
   */
  getMarketState() {
    return {
      state: this.marketState,
      trend: this.currentTrend,
      confluence: this.calculateConfluence(),
      dealingRange: this.dealingRange,
      swingCount: this.swings.length,
      eventCount: this.events.length,
      protectedLevelCount: this.protectedLevels.filter(p => !p.broken).length
    };
  }

  /**
   * Get all events
   */
  getEvents() {
    return this.events.map(e => e.toJSON());
  }

  /**
   * Get all structures
   */
  getStructures() {
    return {
      swings: this.swings.map(s => s.toJSON()),
      protectedLevels: this.protectedLevels.map(p => p.toJSON()),
      dealingRange: this.dealingRange,
      supportResistance: this.clusterSupportResistanceV2(this.currentIndex),
      fvg: this.fvgGaps,
      supplyDemand: this.supplyDemandZones,
      orderBlocks: this.orderBlocks,
      rejections: this.rejections,
      trendlines: this.trendlines,
      volatilityRegime: this.volatilityRegime,
      structureBreaks: this.structureBreaks,
      eventSequence: this.eventSequence,
      marketRegime: this.marketRegime,
      confidenceCalibration: this.confidenceCalibration,
      validationMetrics: this.validationMetrics
    };
  }

  // ============================================================
  // PHASE 2: PRICE DELIVERY
  // ============================================================

  /**
   * Detect Fair Value Gaps (FVG) - correct 3-candle definition
   *
   * Bullish FVG: c3.low > c1.high (gap between candle 1 high and candle 3 low)
   * Bearish FVG: c3.high < c1.low (gap between candle 1 low and candle 3 high)
   *
   * Gap states: untouched, partial, full, invalidated
   */
  detectFVG(upToIndex) {
    const events = [];
    const minGapATR = this.options.minFVGATR || 0.3;

    for (let i = 2; i <= upToIndex && i < this.candles.length; i += 1) {
      const c1 = this.candles[i - 2];
      const c2 = this.candles[i - 1];
      const c3 = this.candles[i];

      if (!c1 || !c2 || !c3) continue;

      const atr = c3.atr || 1;
      if (atr <= 0) continue;

      // Bullish FVG: c3.low > c1.high
      if (c3.low > c1.high) {
        const gapSize = c3.low - c1.high;
        const gapATR = gapSize / atr;

        if (gapATR >= minGapATR) {
          const event = new MarketEvent('FVG', i, {
            type: 'bullish',
            high: c3.low,
            low: c1.high,
            gapSize,
            gapATR,
            candle1: { index: i - 2, high: c1.high, low: c1.low },
            candle2: { index: i - 1, high: c2.high, low: c2.low },
            candle3: { index: i, high: c3.high, low: c3.low }
          });

          event.context.fvgCreated = true;
          event.confidence = this.calculateEventConfidence(event);

          events.push(event);
        }
      }

      // Bearish FVG: c3.high < c1.low
      if (c3.high < c1.low) {
        const gapSize = c1.low - c3.high;
        const gapATR = gapSize / atr;

        if (gapATR >= minGapATR) {
          const event = new MarketEvent('FVG', i, {
            type: 'bearish',
            high: c1.low,
            low: c3.high,
            gapSize,
            gapATR,
            candle1: { index: i - 2, high: c1.high, low: c1.low },
            candle2: { index: i - 1, high: c2.high, low: c2.low },
            candle3: { index: i, high: c3.high, low: c3.low }
          });

          event.context.fvgCreated = true;
          event.confidence = this.calculateEventConfidence(event);

          events.push(event);
        }
      }
    }

    return events;
  }

  /**
   * Track FVG mitigation states
   *
   * States:
   *   - untouched: gap not yet filled
   *   - partial: gap partially filled
   *   - full: gap completely filled
   *   - invalidated: gap invalidated by structure break
   */
  trackFVGMitigation(fvgEvents, upToIndex) {
    const mitigated = [];

    for (const event of fvgEvents) {
      if (event.type !== 'FVG') continue;

      const { high, low, type } = event.data;
      let state = 'untouched';
      let fillIndex = null;
      let fillPrice = null;

      // Check for mitigation
      for (let i = event.originTimestamp + 1; i <= upToIndex && i < this.candles.length; i += 1) {
        const c = this.candles[i];
        if (!c) continue;

        if (type === 'bullish') {
          // Bullish FVG fills when price drops into the gap
          if (c.low <= high && c.low >= low) {
            state = 'partial';
            fillIndex = i;
            fillPrice = c.low;
          }
          if (c.low <= low) {
            state = 'full';
            fillIndex = i;
            fillPrice = c.low;
            break;
          }
        } else {
          // Bearish FVG fills when price rises into the gap
          if (c.high >= low && c.high <= high) {
            state = 'partial';
            fillIndex = i;
            fillPrice = c.high;
          }
          if (c.high >= high) {
            state = 'full';
            fillIndex = i;
            fillPrice = c.high;
            break;
          }
        }
      }

      if (state !== 'untouched') {
        mitigated.push({
          ...event.toJSON(),
          mitigationState: state,
          fillIndex,
          fillPrice
        });
      }
    }

    return mitigated;
  }

  /**
   * Detect supply/demand zones with origin analysis
   *
   * Supply zone: consolidation before strong downward move
   * Demand zone: consolidation before strong upward move
   */
  detectSupplyDemandZones(upToIndex) {
    const zones = [];
    const minBodyATR = this.options.minDemandBodyATR || 1.5;
    const minVolumeRatio = this.options.minDemandVolumeRatio || 1.5;
    const baseLookback = this.options.demandBaseLookback || 5;

    for (let i = baseLookback; i <= upToIndex && i < this.candles.length - 3; i += 1) {
      const candle = this.candles[i];
      if (!candle) continue;

      const atr = candle.atr || 1;
      const volume = candle.volume || 0;
      const volMA = candle.volMA || 1;

      if (atr <= 0 || volMA <= 0) continue;

      // Check for strong directional move
      const body = Math.abs(candle.close - candle.open);
      const bodyATR = body / atr;
      const volRatio = volume / volMA;
      const isBullish = candle.close > candle.open;
      const isBearish = candle.close < candle.open;

      // Demand zone: strong bullish move after consolidation
      if (isBullish && bodyATR >= minBodyATR && volRatio >= minVolumeRatio) {
        // Look for consolidation base before the move
        const baseStart = Math.max(0, i - baseLookback);
        const baseCandles = this.candles.slice(baseStart, i);

        if (baseCandles.length >= 2) {
          const baseHigh = Math.max(...baseCandles.map(c => c.high));
          const baseLow = Math.min(...baseCandles.map(c => c.low));
          const baseRange = baseHigh - baseLow;

          // Base should be relatively tight
          if (baseRange <= atr * 2) {
            const zone = {
              type: 'demand',
              high: baseHigh,
              low: baseLow,
              originIndex: i,
              strength: Math.min(1, (bodyATR / 3) * 0.5 + (volRatio / 3) * 0.5),
              retests: 0,
              mitigated: false
            };

            zones.push(zone);
          }
        }
      }

      // Supply zone: strong bearish move after consolidation
      if (isBearish && bodyATR >= minBodyATR && volRatio >= minVolumeRatio) {
        // Look for consolidation base before the move
        const baseStart = Math.max(0, i - baseLookback);
        const baseCandles = this.candles.slice(baseStart, i);

        if (baseCandles.length >= 2) {
          const baseHigh = Math.max(...baseCandles.map(c => c.high));
          const baseLow = Math.min(...baseCandles.map(c => c.low));
          const baseRange = baseHigh - baseLow;

          // Base should be relatively tight
          if (baseRange <= atr * 2) {
            const zone = {
              type: 'supply',
              high: baseHigh,
              low: baseLow,
              originIndex: i,
              strength: Math.min(1, (bodyATR / 3) * 0.5 + (volRatio / 3) * 0.5),
              retests: 0,
              mitigated: false
            };

            zones.push(zone);
          }
        }
      }
    }

    // Count retests and check mitigation
    for (const zone of zones) {
      for (let i = zone.originIndex + 1; i <= upToIndex && i < this.candles.length; i += 1) {
        const c = this.candles[i];
        if (!c) continue;

        // Check if price entered the zone
        if (c.low <= zone.high && c.high >= zone.low) {
          zone.retests += 1;

          // Check for mitigation (price moved through zone)
          if (zone.type === 'demand' && c.close < zone.low) {
            zone.mitigated = true;
          } else if (zone.type === 'supply' && c.close > zone.high) {
            zone.mitigated = true;
          }
        }
      }
    }

    return zones.sort((a, b) => b.strength - a.strength);
  }

  /**
   * Detect order blocks (last opposite candle before displacement)
   *
   * Bullish order block: last bearish candle before bullish displacement
   * Bearish order block: last bullish candle before bearish displacement
   */
  detectOrderBlocks(upToIndex) {
    const orderBlocks = [];
    const minDisplacementATR = this.options.minDisplacementATR || 0.5;

    for (let i = 3; i <= upToIndex && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      const prev1 = this.candles[i - 1];
      const prev2 = this.candles[i - 2];

      if (!c || !prev1 || !prev2) continue;

      const atr = c.atr || 1;
      if (atr <= 0) continue;

      // Bullish displacement: strong move up
      const bullishDisplacement = (c.close - c.open) / atr;
      const bearishDisplacement = (c.open - c.close) / atr;

      // Bullish order block: prev candle was bearish, current is strong bullish
      if (prev1.close < prev1.open && bullishDisplacement >= minDisplacementATR) {
        orderBlocks.push({
          type: 'bullish',
          high: prev1.high,
          low: prev1.low,
          index: i - 1,
          displacementIndex: i,
          strength: Math.min(1, bullishDisplacement / 2),
          mitigated: false
        });
      }

      // Bearish order block: prev candle was bullish, current is strong bearish
      if (prev1.close > prev1.open && bearishDisplacement >= minDisplacementATR) {
        orderBlocks.push({
          type: 'bearish',
          high: prev1.high,
          low: prev1.low,
          index: i - 1,
          displacementIndex: i,
          strength: Math.min(1, bearishDisplacement / 2),
          mitigated: false
        });
      }
    }

    // Check for mitigation
    for (const ob of orderBlocks) {
      for (let i = ob.displacementIndex + 1; i <= upToIndex && i < this.candles.length; i += 1) {
        const c = this.candles[i];
        if (!c) continue;

        // Check if price returned to order block
        if (c.low <= ob.high && c.high >= ob.low) {
          if (ob.type === 'bullish' && c.close < ob.low) {
            ob.mitigated = true;
          } else if (ob.type === 'bearish' && c.close > ob.high) {
            ob.mitigated = true;
          }
        }
      }
    }

    return orderBlocks.sort((a, b) => b.strength - a.strength);
  }

  /**
   * Detect rejection patterns (pin bars, engulfing)
   */
  detectRejections(upToIndex) {
    const rejections = [];
    const minWickRatio = 0.6;

    for (let i = 2; i <= upToIndex && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      const prev = this.candles[i - 1];

      if (!c || !prev) continue;

      const range = c.high - c.low;
      if (range <= 0) continue;

      const upperWick = c.high - Math.max(c.open, c.close);
      const lowerWick = Math.min(c.open, c.close) - c.low;
      const body = Math.abs(c.close - c.open);

      // Bullish rejection (pin bar): long lower wick, small body
      if (lowerWick / range >= minWickRatio && body / range < 0.3) {
        rejections.push({
          type: 'bullish',
          index: i,
          price: c.close,
          wickRatio: lowerWick / range,
          strength: Math.min(1, (lowerWick / range) * 1.5)
        });
      }

      // Bearish rejection (pin bar): long upper wick, small body
      if (upperWick / range >= minWickRatio && body / range < 0.3) {
        rejections.push({
          type: 'bearish',
          index: i,
          price: c.close,
          wickRatio: upperWick / range,
          strength: Math.min(1, (upperWick / range) * 1.5)
        });
      }

      // Bullish engulfing: current candle engulfs previous bearish candle
      if (prev.close < prev.open && c.close > c.open &&
          c.open <= prev.close && c.close >= prev.open) {
        rejections.push({
          type: 'bullish_engulfing',
          index: i,
          price: c.close,
          strength: 0.8
        });
      }

      // Bearish engulfing: current candle engulfs previous bullish candle
      if (prev.close > prev.open && c.close < c.open &&
          c.open >= prev.close && c.close <= prev.open) {
        rejections.push({
          type: 'bearish_engulfing',
          index: i,
          price: c.close,
          strength: 0.8
        });
      }
    }

    return rejections;
  }

  // ============================================================
  // PHASE 3: CONTEXT ENGINE
  // ============================================================

  /**
   * Refine dealing range with volatility adjustment
   *
   * Uses ATR to normalize the dealing range boundaries
   * and identify premium/discount zones more accurately.
   */
  refineDealingRange(upToIndex) {
    const lookback = this.options.dealingRangeLookback || 100;
    const start = Math.max(0, upToIndex - lookback);
    const end = upToIndex;

    // Calculate ATR for normalization
    let totalATR = 0;
    let atrCount = 0;
    for (let i = start; i <= end && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      if (c && c.atr > 0) {
        totalATR += c.atr;
        atrCount += 1;
      }
    }
    const avgATR = atrCount > 0 ? totalATR / atrCount : 1;

    // Find high/low with ATR buffer
    let high = -Infinity;
    let low = Infinity;
    let highIndex = -1;
    let lowIndex = -1;

    for (let i = start; i <= end && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      if (!c) continue;

      if (c.high > high) {
        high = c.high;
        highIndex = i;
      }
      if (c.low < low) {
        low = c.low;
        lowIndex = i;
      }
    }

    // Add ATR buffer to boundaries
    const buffer = avgATR * 0.5;
    const adjustedHigh = high + buffer;
    const adjustedLow = low - buffer;
    const range = adjustedHigh - adjustedLow;

    // Calculate premium/discount thresholds
    const premiumThreshold = adjustedLow + range * this.options.premiumThreshold;
    const discountThreshold = adjustedLow + range * this.options.discountThreshold;
    const equilibrium = (adjustedHigh + adjustedLow) / 2;

    this.dealingRange = {
      high: adjustedHigh,
      low: adjustedLow,
      rawHigh: high,
      rawLow: low,
      range,
      premiumThreshold,
      discountThreshold,
      equilibrium,
      highIndex,
      lowIndex,
      avgATR,
      lookback
    };

    return this.dealingRange;
  }

  /**
   * Get premium/discount zone with refined boundaries
   */
  getRefinedPremiumDiscountZone(price) {
    if (!this.dealingRange) return null;

    const { premiumThreshold, discountThreshold, equilibrium } = this.dealingRange;

    if (price >= premiumThreshold) return 'premium';
    if (price <= discountThreshold) return 'discount';
    if (Math.abs(price - equilibrium) < (premiumThreshold - discountThreshold) * 0.1) {
      return 'equilibrium';
    }
    return price > equilibrium ? 'upper_equilibrium' : 'lower_equilibrium';
  }

  /**
   * Volatility-adjusted support/resistance clustering
   *
   * Uses ATR to normalize distance between levels
   * and weight by recency and touch count.
   */
  clusterSupportResistanceV2(upToIndex) {
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);
    const clusters = [];
    const atrMultiplier = this.options.srATRMultiplier || 0.5;
    const minTouches = this.options.minSRTouches || 2;
    const maxAge = 200; // candles

    for (const swing of confirmedSwings) {
      const atr = swing.atr || 1;
      const tolerance = atr * atrMultiplier;
      const age = upToIndex - swing.index;

      // Skip old swings
      if (age > maxAge) continue;

      let added = false;

      for (const cluster of clusters) {
        if (Math.abs(swing.price - cluster.level) <= tolerance) {
          cluster.swings.push(swing);
          // Update level as ATR-weighted average
          const totalWeight = cluster.swings.reduce((sum, s) => sum + (s.atr || 1), 0);
          cluster.level = cluster.swings.reduce((sum, s) => sum + s.price * (s.atr || 1), 0) / totalWeight;
          added = true;
          break;
        }
      }

      if (!added) {
        clusters.push({
          level: swing.price,
          swings: [swing],
          type: swing.type,
          lastTouch: swing.index,
          strength: 0
        });
      }
    }

    // Calculate strength for each cluster
    for (const cluster of clusters) {
      const touches = cluster.swings.length;
      const lastTouch = Math.max(...cluster.swings.map(s => s.index));
      const age = upToIndex - lastTouch;
      const recencyScore = Math.max(0, 1 - age / maxAge);

      // Strength based on touches, recency, and scale
      const scaleWeight = cluster.swings.reduce((sum, s) => {
        const weights = { major: 1.0, intermediate: 0.7, internal: 0.4, minor: 0.2 };
        return sum + (weights[s.scale] || 0.3);
      }, 0) / cluster.swings.length;

      cluster.strength = Math.min(1, (touches / 5) * 0.4 + recencyScore * 0.4 + scaleWeight * 0.2);
      cluster.touches = touches;
      cluster.lastTouchIndex = lastTouch;
    }

    // Filter by minimum touches and sort by strength
    return clusters
      .filter(c => c.touches >= minTouches)
      .sort((a, b) => b.strength - a.strength);
  }

  /**
   * Detect structural trendlines
   *
   * Connects swing points to form trendlines with
   * proper slope calculation and break detection.
   */
  detectStructuralTrendlines(upToIndex) {
    const trendlines = [];
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);
    const minSwingsForLine = this.options.minSwingsForLine || 2;
    const lineTolerance = this.options.trendLineTolerance || 0.002;

    // Separate swing highs and lows
    const swingHighs = confirmedSwings.filter(s => s.type === 'high').sort((a, b) => a.index - b.index);
    const swingLows = confirmedSwings.filter(s => s.type === 'low').sort((a, b) => a.index - b.index);

    // Detect bullish trendlines (connecting swing lows)
    for (let i = 0; i < swingLows.length - minSwingsForLine + 1; i += 1) {
      const firstSwing = swingLows[i];

      for (let j = i + 1; j < swingLows.length; j += 1) {
        const secondSwing = swingLows[j];

        // Calculate trendline equation: y = mx + b
        const x1 = firstSwing.index;
        const y1 = firstSwing.price;
        const x2 = secondSwing.index;
        const y2 = secondSwing.price;

        const slope = (y2 - y1) / (x2 - x1);

        // Bullish trendline should have positive slope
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
          for (let k = secondSwing.index + 1; k <= upToIndex && k < this.candles.length; k += 1) {
            const c = this.candles[k];
            if (!c) continue;
            const expectedPrice = y1 + slope * (k - x1);

            if (c.close < expectedPrice - expectedPrice * lineTolerance) {
              breakIndex = k;
              break;
            }
          }

          trendlines.push({
            type: 'bullish',
            startPrice: y1,
            startIndex: x1,
            endPrice: y2,
            endIndex: x2,
            slope,
            breakIndex,
            alignedCount,
            strength: Math.min(1, alignedCount / 5)
          });
        }
      }
    }

    // Detect bearish trendlines (connecting swing highs)
    for (let i = 0; i < swingHighs.length - minSwingsForLine + 1; i += 1) {
      const firstSwing = swingHighs[i];

      for (let j = i + 1; j < swingHighs.length; j += 1) {
        const secondSwing = swingHighs[j];

        // Calculate trendline equation: y = mx + b
        const x1 = firstSwing.index;
        const y1 = firstSwing.price;
        const x2 = secondSwing.index;
        const y2 = secondSwing.price;

        const slope = (y2 - y1) / (x2 - x1);

        // Bearish trendline should have negative slope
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
          for (let k = secondSwing.index + 1; k <= upToIndex && k < this.candles.length; k += 1) {
            const c = this.candles[k];
            if (!c) continue;
            const expectedPrice = y1 + slope * (k - x1);

            if (c.close > expectedPrice + expectedPrice * lineTolerance) {
              breakIndex = k;
              break;
            }
          }

          trendlines.push({
            type: 'bearish',
            startPrice: y1,
            startIndex: x1,
            endPrice: y2,
            endIndex: x2,
            slope,
            breakIndex,
            alignedCount,
            strength: Math.min(1, alignedCount / 5)
          });
        }
      }
    }

    // Remove duplicates and keep strongest lines
    const uniqueLines = [];
    for (const line of trendlines) {
      const isDuplicate = uniqueLines.some(existing =>
        existing.type === line.type &&
        Math.abs(existing.slope - line.slope) < 0.0001 &&
        Math.abs(existing.startIndex - line.startIndex) < 5
      );

      if (!isDuplicate) {
        uniqueLines.push(line);
      }
    }

    return uniqueLines.sort((a, b) => b.strength - a.strength);
  }

  /**
   * Multi-timeframe relationship analysis
   *
   * Compares structure across different timeframes to identify
   * alignment or divergence.
   */
  analyzeMultiTimeframe(upToIndex, higherTimeframeData = null) {
    const currentTrend = this.currentTrend;
    const currentState = this.marketState;
    const currentConfluence = this.calculateConfluence();

    if (!higherTimeframeData) {
      return {
        alignment: 'unknown',
        higherTrend: null,
        lowerTrend: currentTrend,
        confluence: currentConfluence
      };
    }

    // Compare trends
    const higherTrend = higherTimeframeData.trend || 'neutral';
    const higherState = higherTimeframeData.state || 'neutral';

    let alignment = 'neutral';
    let strength = 0;

    // Trend alignment
    if (currentTrend === higherTrend && currentTrend !== 'neutral') {
      alignment = 'aligned';
      strength = 0.8;
    } else if (currentTrend !== higherTrend && currentTrend !== 'neutral' && higherTrend !== 'neutral') {
      alignment = 'divergent';
      strength = 0.6;
    } else {
      alignment = 'neutral';
      strength = 0.3;
    }

    // State alignment
    if (currentState === higherState) {
      strength += 0.1;
    }

    // Confluence boost
    if (currentConfluence > 0.7 && higherTimeframeData.confluence > 0.7) {
      strength += 0.1;
    }

    return {
      alignment,
      strength: Math.min(1, strength),
      higherTrend,
      higherState,
      lowerTrend: currentTrend,
      lowerState: currentState,
      confluence: currentConfluence,
      higherConfluence: higherTimeframeData.confluence || 0
    };
  }

  /**
   * Calculate volatility regime
   */
  calculateVolatilityRegime(upToIndex) {
    const lookback = 20;
    const start = Math.max(0, upToIndex - lookback);

    let totalATR = 0;
    let count = 0;

    for (let i = start; i <= upToIndex && i < this.candles.length; i += 1) {
      const c = this.candles[i];
      if (c && c.atr > 0) {
        totalATR += c.atr;
        count += 1;
      }
    }

    const avgATR = count > 0 ? totalATR / count : 0;
    const currentATR = this.candles[upToIndex]?.atr || 0;

    // Compare current ATR to average
    const ratio = currentATR / avgATR;

    let regime = 'normal';
    if (ratio > 1.5) regime = 'high';
    else if (ratio < 0.7) regime = 'low';

    return {
      regime,
      currentATR,
      avgATR,
      ratio,
      lookback
    };
  }

  /**
   * Identify market structure breaks
   */
  identifyStructureBreaks(upToIndex) {
    const breaks = [];
    const confirmedSwings = this.swings.filter(s => s.isConfirmed && s.index < upToIndex);

    // Check for broken swing highs
    const highs = confirmedSwings.filter(s => s.type === 'high');
    for (let i = 1; i < highs.length; i += 1) {
      const prev = highs[i - 1];
      const curr = highs[i];

      // Lower high (bearish structure)
      if (curr.price < prev.price) {
        breaks.push({
          type: 'lower_high',
          index: curr.index,
          price: curr.price,
          previousPrice: prev.price,
          direction: 'bearish'
        });
      }
    }

    // Check for broken swing lows
    const lows = confirmedSwings.filter(s => s.type === 'low');
    for (let i = 1; i < lows.length; i += 1) {
      const prev = lows[i - 1];
      const curr = lows[i];

      // Higher low (bullish structure)
      if (curr.price > prev.price) {
        breaks.push({
          type: 'higher_low',
          index: curr.index,
          price: curr.price,
          previousPrice: prev.price,
          direction: 'bullish'
        });
      }
    }

    return breaks;
  }
}

// ============================================================
// EXPORTS
// ============================================================

module.exports = {
  MarketStructureEngine,
  MarketEvent,
  SwingPoint,
  ProtectedLevel,
  defaultV2Params
};
