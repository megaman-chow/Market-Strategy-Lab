// test_v4_v2_integration.js
'use strict';

const { computeV4Features, detectV4Signals } = require('./v4_market_adapter');

// Generate test candles with more realistic structure
function generateTestCandles(count) {
  const candles = [];
  let price = 50000;
  const startTime = Date.now() - count * 3600000;

  for (let i = 0; i < count; i++) {
    // Create trend with swings
    const trendPhase = Math.sin(i * 0.1) * 0.002;
    const volatility = 0.001 + Math.random() * 0.002;
    const open = price;
    const close = price * (1 + trendPhase + (Math.random() - 0.5) * volatility);
    const high = Math.max(open, close) * (1 + Math.random() * volatility);
    const low = Math.min(open, close) * (1 - Math.random() * volatility);
    const volume = 1000 + Math.random() * 1000;

    // Add required indicators with realistic values
    candles.push({
      open, high, low, close, volume,
      timestamp: startTime + i * 3600000,
      atr: volatility * close * 3, // Ensure atrFraction > 0.003 (3x multiplier)
      ema20: close * (1 + trendPhase * 0.5),
      ema50: close * (1 + trendPhase * 0.3),
      rsi: 50 + Math.sin(i * 0.05) * 20 + (Math.random() - 0.5) * 10,
      volma: volume * 1.2 // Ensure volumeMA > 0
    });

    price = close;
  }

  return candles;
}

console.log('=== V4 V2 Engine Integration Test ===\n');

// Test 1: V1 Engine (legacy)
console.log('Test 1: V1 Engine (legacy)');
const candles1 = generateTestCandles(200);
const features1 = computeV4Features(candles1, 100, {
  enableStructures: true,
  useV2Engine: false
});

console.log('  Engine:', features1?.structureData?.engine || 'N/A');
console.log('  Swings:', features1?.structureData?.swings || 0);
console.log('  BOS:', features1?.structureData?.bos || 0);
console.log('  CHoCH:', features1?.structureData?.choch || 0);
console.log('  V2 Metrics:', features1?.v2Metrics ? 'YES' : 'NO');

// Test 2: V2 Engine
console.log('\nTest 2: V2 Engine');
const candles2 = generateTestCandles(200);

// Debug: Check candle at index 100
const debugCandle = candles2[100];
console.log('  Debug candle 100:', {
  close: debugCandle.close?.toFixed(2),
  atr: debugCandle.atr?.toFixed(2),
  atrFraction: (debugCandle.atr / debugCandle.close)?.toFixed(4),
  ema20: debugCandle.ema20?.toFixed(2),
  ema50: debugCandle.ema50?.toFixed(2),
  rsi: debugCandle.rsi?.toFixed(2),
  volma: debugCandle.volma?.toFixed(2)
});

const features2 = computeV4Features(candles2, 100, {
  enableStructures: true,
  useV2Engine: true
});

console.log('  Features null?', features2 === null);
if (features2) {
  console.log('  Engine:', features2?.structureData?.engine || 'N/A');
  console.log('  Swings:', features2?.structureData?.swings || 0);
  console.log('  Events:', features2?.structureData?.events || 0);
  console.log('  Market State:', features2?.structureData?.marketState || 'N/A');
  console.log('  Current Trend:', features2?.structureData?.currentTrend || 'N/A');
  console.log('  Confluence:', features2?.structureData?.confluence?.toFixed(3) || 'N/A');
  console.log('  Market Regime:', features2?.structureData?.marketRegime || 'N/A');
  console.log('  V2 Metrics:', features2?.v2Metrics ? 'YES' : 'NO');
}

// Test 3: Signal detection with V2
console.log('\nTest 3: Signal Detection with V2 Engine');
const signals = detectV4Signals(candles2, {
  enableStructures: true,
  useV2Engine: true,
  minScore: 0.3
});

console.log('  Signals detected:', signals.length);
if (signals.length > 0) {
  const sample = signals[0];
  console.log('  Sample signal:', {
    direction: sample.direction,
    confidence: sample.confidence?.toFixed(3),
    v4Score: sample.v4Score?.toFixed(3),
    engine: sample.structureData?.engine,
    hasV2Metrics: !!sample.v2Metrics
  });
}

// Test 4: Compare V1 vs V2 performance
console.log('\nTest 4: V1 vs V2 Comparison');
const startTime = Date.now();
const signalsV1 = detectV4Signals(candles1, {
  enableStructures: true,
  useV2Engine: false,
  minScore: 0.3
});
const v1Time = Date.now() - startTime;

const startTime2 = Date.now();
const signalsV2 = detectV4Signals(candles2, {
  enableStructures: true,
  useV2Engine: true,
  minScore: 0.3
});
const v2Time = Date.now() - startTime2;

console.log('  V1 signals:', signalsV1.length, `(${v1Time}ms)`);
console.log('  V2 signals:', signalsV2.length, `(${v2Time}ms)`);
console.log('  Performance ratio:', (v2Time / v1Time).toFixed(2) + 'x');

console.log('\n=== Integration Test Complete ===');
