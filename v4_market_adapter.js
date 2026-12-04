
// v4_market_adapter.js
'use strict';

/**
 * V4 Market-Model Adapter for Strategy Lab
 *
 * Experimental market signals inspired by interacting fields,
 * market state, momentum, acceleration and structure.
 *
 * IMPORTANT:
 * This is an experimental market model, NOT a direct mathematical
 * consequence of the V4 Unified Field Theory.
 *
 * Required candle fields:
 * open, high, low, close, volume
 *
 * Required indicators:
 * ema20, ema50, rsi, atr, volma
 *
 * Optional structure detection:
 * - Can enable universal market structure detection
 * - Structures: Swing, BOS, CHoCH, Support/Resistance, etc.
 * - Use options.enableStructures to enable
 *
 * Exports:
 * computeV4Features(candles, index, options)
 * detectV4Signals(candles, options)
 */

const {
  detectMarketStructures
} = require('./market_structure');

// Import v2 and v3 engines for enhanced structure detection
const { MarketStructureEngine: V2Engine } = require('./market_structure_v2');
const { MarketStructureEngine: V3Engine } = require('./market_strategy_v3');

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function safeNumber(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function tanh(value) {
  return Math.tanh(clamp(value, -20, 20));
}

/**
 * Calculate the V4-inspired market state at a given candle.
 *
 * Only candles at indices <= index are used.
 * Future candles are never accessed.
 */
function computeV4Features(candles, index, options = {}) {
  const lookback = Math.max(
    3,
    Math.floor(options.structureLookback ?? 20)  // Increased from 12 to 20
  );

  if (
    !Array.isArray(candles) ||
    !Number.isInteger(index) ||
    index < lookback ||
    index >= candles.length
  ) {
    return null;
  }

  const candle = candles[index];
  const previous = candles[index - 1];
  const previous2 = candles[index - 2];

  if (!candle || !previous || !previous2) {
    return null;
  }

  const close = safeNumber(candle.close, NaN);
  const open = safeNumber(candle.open, NaN);
  const high = safeNumber(candle.high, NaN);
  const low = safeNumber(candle.low, NaN);

  const previousClose = safeNumber(
    previous.close,
    NaN
  );

  const previous2Close = safeNumber(
    previous2.close,
    NaN
  );

  if (
    ![
      close,
      open,
      high,
      low,
      previousClose,
      previous2Close
    ].every(Number.isFinite)
  ) {
    return null;
  }

  if (
    close <= 0 ||
    previousClose <= 0 ||
    previous2Close <= 0 ||
    high < low ||
    open <= 0
  ) {
    return null;
  }

  const atr = safeNumber(candle.atr, 0);

  const atrFraction = atr > 0
    ? atr / close
    : 0;

  const ema20 = safeNumber(candle.ema20, NaN);
  const ema50 = safeNumber(candle.ema50, NaN);
  const rsi = safeNumber(candle.rsi, NaN);

  const volume = Math.max(
    0,
    safeNumber(candle.volume, 0)
  );

  const volumeMA = safeNumber(candle.volma, 0);

  // Require valid indicators before generating a signal.
  if (
    !(atrFraction > 0) ||
    !Number.isFinite(ema20) ||
    !Number.isFinite(ema50) ||
    !Number.isFinite(rsi)
  ) {
    return null;
  }

  // Volatility filter: skip low-volatility periods (can't cover fees)
  const minATRFraction = safeNumber(options.minATRFraction, 0.003);
  if (atrFraction < minATRFraction) {
    return null;
  }

  // ----------------------------------------------------------
  // 1. MARKET VELOCITY AND ACCELERATION
  // ----------------------------------------------------------

  const logReturn = Math.log(
    close / previousClose
  );

  const previousLogReturn = Math.log(
    previousClose / previous2Close
  );

  const velocity = logReturn / atrFraction;

  const acceleration =
    (logReturn - previousLogReturn) /
    atrFraction;

  // ----------------------------------------------------------
  // 2. NORMALIZED MARKET FIELDS
  // ----------------------------------------------------------

  const trendField = tanh(
    (ema20 - ema50) /
    Math.max(atr, close * 0.0001)
  );

  const momentumField = tanh(
    velocity / 0.9
  );

  const accelerationField = tanh(
    acceleration / 0.8
  );

  // ----------------------------------------------------------
  // 3. CANDLE PRESSURE AND VOLUME
  // ----------------------------------------------------------

  const range = Math.max(
    high - low,
    close * 1e-8
  );

  const closeLocation = clamp(
    (2 * close - high - low) / range,
    -1,
    1
  );

  let volumeActivity = 0;

  if (volumeMA > 0) {
    volumeActivity = clamp(
      (volume / volumeMA - 1) / 1.5,
      -1,
      1
    );
  }

  const volumePressure =
    volumeActivity * closeLocation;

  // ----------------------------------------------------------
  // 4. MARKET STRUCTURE AND SWEEP DETECTION
  // ----------------------------------------------------------

  // The current candle is excluded from the reference range.
  const first = Math.max(
    0,
    index - lookback
  );

  let priorHigh = -Infinity;
  let priorLow = Infinity;

  for (let j = first; j < index; j += 1) {
    priorHigh = Math.max(
      priorHigh,
      safeNumber(candles[j].high, -Infinity)
    );

    priorLow = Math.min(
      priorLow,
      safeNumber(candles[j].low, Infinity)
    );
  }

  const sweptHigh =
    Number.isFinite(priorHigh) &&
    high > priorHigh &&
    close < priorHigh;

  const sweptLow =
    Number.isFinite(priorLow) &&
    low < priorLow &&
    close > priorLow;

  let structureField = 0;

  if (sweptLow && !sweptHigh) {
    structureField = 1;
  } else if (sweptHigh && !sweptLow) {
    structureField = -1;
  }

  // ----------------------------------------------------------
  // 5. MARKET STRUCTURE SIGNALS (UNIVERSAL)
  // ----------------------------------------------------------

  let bosSignal = 0;
  let chochSignal = 0;
  let structureData = null;

  if (options.enableStructures) {
    // Detect structures on candles up to current index
    const historicalCandles = candles.slice(0, index + 1);

    // Use selected engine (v1, v2, or v3), fallback to v1
    let structures;
    const engineVersion = options.structureEngine || 'v3'; // Default to V3

    if (engineVersion === 'v3') {
      // V3 Engine integration (causal, incremental)
      try {
        const engine = new V3Engine(historicalCandles, {
          mode: 'historical',
          ...options.structureParams
        });

        const result = engine.processAll();

        // Extract recent events at current index
        const recentEvents = result.events?.filter(e => e.originIndex === index) || [];
        const recentBOS = recentEvents.filter(e => e.type === 'BOS');
        const recentCHoCH = recentEvents.filter(e => e.type === 'CHoCH');
        const recentMSS = recentEvents.filter(e => e.type === 'MSS');
        const recentSWEEP = recentEvents.filter(e => e.type === 'SWEEP');

        if (recentBOS.length > 0) {
          bosSignal = recentBOS[0].data?.direction === 'bullish' ? 1 : -1;
        }

        if (recentCHoCH.length > 0) {
          chochSignal = recentCHoCH[0].data?.direction === 'bullish' ? 1 : -1;
        }

        structureData = {
          engine: 'v3',
          swings: result.swings?.length || 0,
          events: result.events?.length || 0,
          protectedLevels: result.protectedLevels?.length || 0,
          fvg: result.fvg?.length || 0,
          supplyDemand: result.supplyDemand?.length || 0,
          orderBlocks: result.orderBlocks?.length || 0,
          rejections: result.rejections?.length || 0,
          liquidityPools: result.liquidityPools?.length || 0,
          supportResistance: result.supportResistance?.length || 0,
          recentBOS: recentBOS.length > 0 ? recentBOS[0] : null,
          recentCHoCH: recentCHoCH.length > 0 ? recentCHoCH[0] : null,
          recentMSS: recentMSS.length > 0 ? recentMSS[0] : null,
          recentSWEEP: recentSWEEP.length > 0 ? recentSWEEP[0] : null,
          marketState: result.marketState,
          marketRegime: result.marketRegime,
          currentTrend: result.currentTrend,
          externalTrend: result.externalTrend,
          internalTrend: result.internalTrend,
          transitionState: result.transitionState,
          confluence: result.confluence,
          premiumDiscount: result.premiumDiscount,
          dealingRange: result.dealingRange
        };
      } catch (error) {
        console.warn('V3 engine failed, falling back to v1:', error.message);
        // Fallback to v1
        structures = detectMarketStructures(historicalCandles, {
          enabledStructures: options.enabledStructures || {
            swing: true,
            bos: true,
            choch: true
          },
          ...options.structureParams
        });

        const recentBOS = structures.bos.filter(b => b.index === index);
        const recentCHoCH = structures.choch.filter(c => c.index === index);

        if (recentBOS.length > 0) {
          bosSignal = recentBOS[0].type === 'bullish' ? 1 : -1;
        }

        if (recentCHoCH.length > 0) {
          chochSignal = recentCHoCH[0].type === 'bullish' ? 1 : -1;
        }

        structureData = {
          engine: 'v1',
          swings: structures.swings.length,
          bos: structures.bos.length,
          choch: structures.choch.length,
          recentBOS: recentBOS.length > 0 ? recentBOS[0] : null,
          recentCHoCH: recentCHoCH.length > 0 ? recentCHoCH[0] : null
        };
      }
    } else if (engineVersion === 'v2') {
      // V2 Engine integration
      try {
        const engine = new V2Engine(historicalCandles, {
          mode: 'historical',
          ...options.structureParams
        });

        engine.calculateIndicators();
        engine.detectMultiScaleSwings();
        const result = engine.processUpTo(index);

        // Extract recent events at current index
        const recentEvents = result.events?.filter(e => e.originTimestamp === index) || [];
        const recentBOS = recentEvents.filter(e => e.type === 'BOS');
        const recentCHoCH = recentEvents.filter(e => e.type === 'CHoCH');

        if (recentBOS.length > 0) {
          bosSignal = recentBOS[0].context?.newTrend === 'bullish' ? 1 : -1;
        }

        if (recentCHoCH.length > 0) {
          chochSignal = recentCHoCH[0].context?.newTrend === 'bullish' ? 1 : -1;
        }

        structureData = {
          engine: 'v2',
          swings: result.swings?.length || 0,
          events: result.events?.length || 0,
          recentBOS: recentBOS.length > 0 ? recentBOS[0] : null,
          recentCHoCH: recentCHoCH.length > 0 ? recentCHoCH[0] : null,
          marketState: result.marketState,
          currentTrend: result.currentTrend,
          confluence: result.confluence,
          marketRegime: result.marketRegime
        };
      } catch (error) {
        console.warn('V2 engine failed, falling back to v1:', error.message);
        // Fallback to v1
        structures = detectMarketStructures(historicalCandles, {
          enabledStructures: options.enabledStructures || {
            swing: true,
            bos: true,
            choch: true
          },
          ...options.structureParams
        });

        const recentBOS = structures.bos.filter(b => b.index === index);
        const recentCHoCH = structures.choch.filter(c => c.index === index);

        if (recentBOS.length > 0) {
          bosSignal = recentBOS[0].type === 'bullish' ? 1 : -1;
        }

        if (recentCHoCH.length > 0) {
          chochSignal = recentCHoCH[0].type === 'bullish' ? 1 : -1;
        }

        structureData = {
          engine: 'v1',
          swings: structures.swings.length,
          bos: structures.bos.length,
          choch: structures.choch.length,
          recentBOS: recentBOS.length > 0 ? recentBOS[0] : null,
          recentCHoCH: recentCHoCH.length > 0 ? recentCHoCH[0] : null
        };
      }
    } else {
      // V1 Engine (legacy)
      structures = detectMarketStructures(historicalCandles, {
        enabledStructures: options.enabledStructures || {
          swing: true,
          bos: true,
          choch: true
        },
        ...options.structureParams
      });

      const recentBOS = structures.bos.filter(b => b.index === index);
      const recentCHoCH = structures.choch.filter(c => c.index === index);

      if (recentBOS.length > 0) {
        bosSignal = recentBOS[0].type === 'bullish' ? 1 : -1;
      }

      if (recentCHoCH.length > 0) {
        chochSignal = recentCHoCH[0].type === 'bullish' ? 1 : -1;
      }

      structureData = {
        engine: 'v1',
        swings: structures.swings.length,
        bos: structures.bos.length,
        choch: structures.choch.length,
        recentBOS: recentBOS.length > 0 ? recentBOS[0] : null,
        recentCHoCH: recentCHoCH.length > 0 ? recentCHoCH[0] : null
      };
    }
  }

  // ----------------------------------------------------------
  // 6. COMBINED MARKET-STATE SCORE
  // ----------------------------------------------------------

  // Initial research weights. These have not been optimized
  // or validated for predictive performance.
  //
  // When structures are enabled, they replace the simple sweep-based
  // structure field with more sophisticated BOS/CHoCH signals.
  let structureScore = structureField;

  if (options.enableStructures) {
    // Weight CHoCH higher than BOS (reversal vs continuation)
    structureScore = (0.6 * chochSignal) + (0.4 * bosSignal);
  }

  // IMPROVED WEIGHTS: More emphasis on trend (40%), less on volume (10%)
  const score = clamp(
    0.40 * trendField +      // Increased from 30% to 40%
    0.25 * momentumField +
    0.15 * accelerationField +
    0.10 * volumePressure +  // Decreased from 15% to 10%
    0.10 * structureScore,  // Decreased from 15% to 10%
    -1,
    1
  );

  // Add V2 engine metrics if available
  const v2Metrics = structureData?.engine === 'v2' ? {
    marketState: structureData.marketState,
    currentTrend: structureData.currentTrend,
    confluence: structureData.confluence,
    marketRegime: structureData.marketRegime,
    eventCount: structureData.events
  } : null;

  return {
    index,
    close,
    atr,
    rsi,

    velocity,
    acceleration,

    trendField,
    momentumField,
    accelerationField,

    volumeActivity,
    volumePressure,

    structureField,
    sweptHigh,
    sweptLow,

    // Market structure signals (if enabled)
    bosSignal,
    chochSignal,
    structureData,

    // V2 engine metrics (if using v2)
    v2Metrics,

    score,
    confidence: Math.abs(score)
  };
}

/**
 * Generate bullish and bearish V4-inspired signals.
 *
 * Signal index i identifies the candle on which the signal
 * was calculated. The manager's trade simulator should enter
 * no earlier than the next candle.
 */
function detectV4Signals(candles, options = {}) {
  if (
    !Array.isArray(candles) ||
    candles.length < 60
  ) {
    return [];
  }

  // IMPROVED DEFAULTS based on performance analysis
  const minScore = clamp(
    safeNumber(options.minScore, 0.50),  // Increased from 0.42 to 0.50
    0.1,
    0.95
  );

  const minRsi = safeNumber(
    options.minRsi,
    30  // Increased from 20 to 30 - avoid extreme oversold
  );

  const maxRsi = safeNumber(
    options.maxRsi,
    70  // Decreased from 80 to 70 - avoid extreme overbought
  );

  const minATRFraction = safeNumber(
    options.minATRFraction,
    0.003  // New: minimum 0.3% volatility to skip low-vol periods
  );

  const signals = [];

  // The indicator warm-up period is 50 candles.
  for (let i = 50; i < candles.length; i += 1) {
    const features = computeV4Features(
      candles,
      i,
      options
    );

    if (!features) {
      continue;
    }

    // Additional volatility filter at signal level
    const atrFraction = features.atr / features.close;
    if (atrFraction < minATRFraction) {
      continue;
    }

    let direction = null;

    if (
      features.score >= minScore &&
      features.rsi >= minRsi &&
      features.rsi <= maxRsi
    ) {
      direction = 'bullish';
    } else if (
      features.score <= -minScore &&
      features.rsi >= minRsi &&
      features.rsi <= maxRsi
    ) {
      direction = 'bearish';
    }

    if (!direction) {
      continue;
    }

    signals.push({
      i,
      direction,

      confidence: features.confidence,
      v4Score: features.score,

      v4Features: {
        trend: features.trendField,
        momentum: features.momentumField,
        acceleration: features.accelerationField,
        volumePressure: features.volumePressure,
        structure: features.structureField,
        rsi: features.rsi
      },

      // Market structure data (if enabled)
      structureData: features.structureData,

      // V2 engine metrics (if using v2)
      v2Metrics: features.v2Metrics
    });
  }

  return signals;
}

module.exports = {
  computeV4Features,
  detectV4Signals
};
