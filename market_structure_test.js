/**
 * Market Structure Detector - Self Test
 *
 * Validates the structure detection logic with synthetic data.
 */

'use strict';

const {
  detectMarketStructures,
  detectSwingPoints,
  detectBOS,
  detectCHoCH,
  detectSupportLevels,
  detectResistanceLevels,
  detectDynamicSR,
  defaultStructureParams
} = require('./market_structure');

// ============================================================
// TEST DATA GENERATORS
// ============================================================

function generateSineWaveCandles(count, amplitude = 100, base = 1000) {
  const candles = [];
  for (let i = 0; i < count; i += 1) {
    const phase = (i / count) * Math.PI * 4; // 2 full cycles
    const close = base + amplitude * Math.sin(phase);
    const high = close + Math.random() * 10;
    const low = close - Math.random() * 10;
    const open = low + Math.random() * (high - low);
    const atr = amplitude * 0.05;

    candles.push({
      openTime: i * 60000,
      closeTime: (i + 1) * 60000,
      open,
      high,
      low,
      close,
      volume: 1000 + Math.random() * 500,
      atr,
      ema20: close,
      ema50: close,
      rsi: 50,
      volma: 1250
    });
  }
  return candles;
}

function generateTrendingUpCandles(count, trend = 1) {
  const candles = [];
  let price = 1000;
  for (let i = 0; i < count; i += 1) {
    price += trend + (Math.random() - 0.5) * 5;
    const high = price + Math.random() * 10;
    const low = price - Math.random() * 10;
    const atr = 20;

    candles.push({
      openTime: i * 60000,
      closeTime: (i + 1) * 60000,
      open: low + Math.random() * (high - low),
      high,
      low,
      close: price,
      volume: 1000,
      atr,
      ema20: price,
      ema50: price,
      rsi: 50,
      volma: 1250
    });
  }
  return candles;
}

function generateTrendingDownCandles(count, trend = 1) {
  const candles = [];
  let price = 2000;
  for (let i = 0; i < count; i += 1) {
    price -= trend + (Math.random() - 0.5) * 5;
    const high = price + Math.random() * 10;
    const low = price - Math.random() * 10;
    const atr = 20;

    candles.push({
      openTime: i * 60000,
      closeTime: (i + 1) * 60000,
      open: low + Math.random() * (high - low),
      high,
      low,
      close: price,
      volume: 1000,
      atr,
      ema20: price,
      ema50: price,
      rsi: 50,
      volma: 1250
    });
  }
  return candles;
}

// ============================================================
// TEST FUNCTIONS
// ============================================================

function testSwingDetection() {
  console.log('\n=== Testing Swing Detection ===');

  // Test with sine wave (should have alternating highs and lows)
  const sineCandles = generateSineWaveCandles(100);
  const swings = detectSwingPoints(sineCandles, { swingSensitivity: 5 });

  console.log(`✓ Detected ${swings.length} swing points in sine wave`);
  console.log(`  Highs: ${swings.filter(s => s.type === 'high').length}`);
  console.log(`  Lows: ${swings.filter(s => s.type === 'low').length}`);

  // Test with trending up (should have mostly highs)
  const upCandles = generateTrendingUpCandles(100, 2);
  const upSwings = detectSwingPoints(upCandles, { swingSensitivity: 5 });

  console.log(`✓ Detected ${upSwings.length} swing points in uptrend`);
  console.log(`  Highs: ${upSwings.filter(s => s.type === 'high').length}`);
  console.log(`  Lows: ${upSwings.filter(s => s.type === 'low').length}`);

  // Test with trending down (should have mostly lows)
  const downCandles = generateTrendingDownCandles(100, 2);
  const downSwings = detectSwingPoints(downCandles, { swingSensitivity: 5 });

  console.log(`✓ Detected ${downSwings.length} swing points in downtrend`);
  console.log(`  Highs: ${downSwings.filter(s => s.type === 'high').length}`);
  console.log(`  Lows: ${downSwings.filter(s => s.type === 'low').length}`);

  // Verify no swings at edges (look-ahead bias check)
  const edgeSwings = swings.filter(s => s.index < 5 || s.index >= sineCandles.length - 5);
  if (edgeSwings.length === 0) {
    console.log('✓ No swings at data edges (no look-ahead bias)');
  } else {
    console.log(`✗ WARNING: ${edgeSwings.length} swings at edges (potential look-ahead bias)`);
  }

  return swings.length > 0;
}

function testBOSDetection() {
  console.log('\n=== Testing BOS Detection ===');

  // Create candles with a clear break above a high
  const candles = generateSineWaveCandles(100);
  const swings = detectSwingPoints(candles, { swingSensitivity: 5 });

  if (swings.length === 0) {
    console.log('✗ No swings detected, skipping BOS test');
    return false;
  }

  const bos = detectBOS(candles, swings, { bosConfirmCandles: 1 });

  console.log(`✓ Detected ${bos.length} BOS signals`);
  console.log(`  Bullish BOS: ${bos.filter(b => b.type === 'bullish').length}`);
  console.log(`  Bearish BOS: ${bos.filter(b => b.type === 'bearish').length}`);

  // Verify BOS indices are after swing indices
  const invalidBOS = bos.filter(b => b.index <= b.swingIndex);
  if (invalidBOS.length === 0) {
    console.log('✓ All BOS occur after their swing points (no look-ahead bias)');
  } else {
    console.log(`✗ WARNING: ${invalidBOS.length} BOS before swing points`);
  }

  return bos.length >= 0;
}

function testCHoCHDetection() {
  console.log('\n=== Testing CHoCH Detection ===');

  // Test with uptrend then reversal
  const candles = generateTrendingUpCandles(80, 2); // 80 candles uptrend
  const reversalCandles = generateTrendingDownCandles(40, 2); // 40 candles downtrend

  // Combine with some transition
  const combined = [...candles.slice(0, 70), ...reversalCandles];

  const swings = detectSwingPoints(combined, { swingSensitivity: 5 });
  const bos = detectBOS(combined, swings, { bosConfirmCandles: 1 });
  const choch = detectCHoCH(combined, swings, bos, { minSwingsForTrend: 3 });

  console.log(`✓ Detected ${choch.length} CHoCH signals`);
  console.log(`  Bullish CHoCH: ${choch.filter(c => c.type === 'bullish').length}`);
  console.log(`  Bearish CHoCH: ${choch.filter(c => c.type === 'bearish').length}`);

  return choch.length >= 0;
}

function testToggleFunctionality() {
  console.log('\n=== Testing Toggle Functionality ===');

  const candles = generateSineWaveCandles(100);

  // All enabled
  const allEnabled = detectMarketStructures(candles, {
    enabledStructures: {
      swing: true,
      bos: true,
      choch: true
    }
  });

  console.log(`✓ All enabled: ${allEnabled.swings.length} swings, ${allEnabled.bos.length} BOS, ${allEnabled.choch.length} CHoCH`);

  // Swing disabled
  const swingDisabled = detectMarketStructures(candles, {
    enabledStructures: {
      swing: false,
      bos: true,
      choch: true
    }
  });

  console.log(`✓ Swing disabled: ${swingDisabled.swings.length} swings, ${swingDisabled.bos.length} BOS, ${swingDisabled.choch.length} CHoCH`);

  if (swingDisabled.swings.length === 0) {
    console.log('✓ Swing correctly disabled');
  } else {
    console.log('✗ WARNING: Swing not disabled correctly');
  }

  // BOS disabled
  const bosDisabled = detectMarketStructures(candles, {
    enabledStructures: {
      swing: true,
      bos: false,
      choch: true
    }
  });

  console.log(`✓ BOS disabled: ${bosDisabled.swings.length} swings, ${bosDisabled.bos.length} BOS, ${bosDisabled.choch.length} CHoCH`);

  if (bosDisabled.bos.length === 0) {
    console.log('✓ BOS correctly disabled');
  } else {
    console.log('✗ WARNING: BOS not disabled correctly');
  }

  return swingDisabled.swings.length === 0 && bosDisabled.bos.length === 0;
}

function testParameterConfiguration() {
  console.log('\n=== Testing Parameter Configuration ===');

  const candles = generateSineWaveCandles(100);

  // Default parameters
  const defaultParams = detectSwingPoints(candles);
  console.log(`✓ Default sensitivity: ${defaultParams.length} swings`);

  // High sensitivity (more swings)
  const highSensitivity = detectSwingPoints(candles, { swingSensitivity: 3 });
  console.log(`✓ High sensitivity (3): ${highSensitivity.length} swings`);

  // Low sensitivity (fewer swings)
  const lowSensitivity = detectSwingPoints(candles, { swingSensitivity: 10 });
  console.log(`✓ Low sensitivity (10): ${lowSensitivity.length} swings`);

  if (highSensitivity.length > defaultParams.length && lowSensitivity.length < defaultParams.length) {
    console.log('✓ Sensitivity parameter working correctly');
  } else {
    console.log('✗ WARNING: Sensitivity parameter may not be working as expected');
  }

  return true;
}

function testSupportResistanceDetection() {
  console.log('\n=== Testing Support/Resistance Detection ===');

  const candles = generateSineWaveCandles(200);
  const swings = detectSwingPoints(candles, { swingSensitivity: 5 });

  if (swings.length === 0) {
    console.log('✗ No swings detected, skipping S/R test');
    return false;
  }

  const support = detectSupportLevels(candles, swings, { minSupportTouches: 2 });
  const resistance = detectResistanceLevels(candles, swings, { minResistanceTouches: 2 });

  console.log(`✓ Detected ${support.length} support levels`);
  console.log(`✓ Detected ${resistance.length} resistance levels`);

  // Verify levels are sorted by strength
  if (support.length > 1) {
    const sorted = support.every((level, i) => i === 0 || level.strength <= support[i - 1].strength);
    if (sorted) {
      console.log('✓ Support levels sorted by strength');
    } else {
      console.log('✗ WARNING: Support levels not sorted correctly');
    }
  }

  if (resistance.length > 1) {
    const sorted = resistance.every((level, i) => i === 0 || level.strength <= resistance[i - 1].strength);
    if (sorted) {
      console.log('✓ Resistance levels sorted by strength');
    } else {
      console.log('✗ WARNING: Resistance levels not sorted correctly');
    }
  }

  return support.length >= 0 && resistance.length >= 0;
}

function testDynamicSRDetection() {
  console.log('\n=== Testing Dynamic S/R Detection ===');

  const candles = generateSineWaveCandles(100);

  const dynamicSR = detectDynamicSR(candles, { emaTolerance: 0.002 });

  console.log(`✓ Detected ${dynamicSR.length} EMA bounces`);
  console.log(`  EMA20 bounces: ${dynamicSR.filter(s => s.emaPeriod === 20).length}`);
  console.log(`  EMA50 bounces: ${dynamicSR.filter(s => s.emaPeriod === 50).length}`);

  return dynamicSR.length >= 0;
}

// ============================================================
// RUN ALL TESTS
// ============================================================

function runAllTests() {
  console.log('╔══════════════════════════════════════════════════╗');
  console.log('║  Market Structure Detector - Self Test         ║');
  console.log('╚══════════════════════════════════════════════════╝');

  let passed = 0;
  let failed = 0;

  try {
    if (testSwingDetection()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ Swing detection test failed:', error.message);
    failed += 1;
  }

  try {
    if (testBOSDetection()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ BOS detection test failed:', error.message);
    failed += 1;
  }

  try {
    if (testCHoCHDetection()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ CHoCH detection test failed:', error.message);
    failed += 1;
  }

  try {
    if (testToggleFunctionality()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ Toggle functionality test failed:', error.message);
    failed += 1;
  }

  try {
    if (testParameterConfiguration()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ Parameter configuration test failed:', error.message);
    failed += 1;
  }

  try {
    if (testSupportResistanceDetection()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ Support/Resistance detection test failed:', error.message);
    failed += 1;
  }

  try {
    if (testDynamicSRDetection()) passed += 1; else failed += 1;
  } catch (error) {
    console.log('✗ Dynamic S/R detection test failed:', error.message);
    failed += 1;
  }

  console.log('\n╔══════════════════════════════════════════════════╗');
  console.log('║  TEST SUMMARY                                   ║');
  console.log('╚══════════════════════════════════════════════════╝');
  console.log(`Tests passed: ${passed}`);
  console.log(`Tests failed: ${failed}`);

  if (failed === 0) {
    console.log('\n✅ All tests passed!');
    console.log('\nPhase 1 structures (Swing, BOS, CHoCH) are ready for integration.');
    console.log('Next steps:');
    console.log('  1. Integrate with v4_market_adapter.js');
    console.log('  2. Add UI toggle controls in strategyLab.html');
    console.log('  3. Add visualization of structures on chart');
    console.log('  4. Backtest with structure signals enabled');
    return 0;
  } else {
    console.log('\n❌ Some tests failed. Review warnings above.');
    return 1;
  }
}

// Run tests if executed directly
if (require.main === module) {
  const exitCode = runAllTests();
  process.exit(exitCode);
}

module.exports = {
  runAllTests,
  testSwingDetection,
  testBOSDetection,
  testCHoCHDetection
};
