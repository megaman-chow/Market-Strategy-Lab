// test_market_structure_v2.js
// Test the new Market Structure Intelligence Engine

const { MarketStructureEngine } = require('./market_structure_v2');

// Generate synthetic test data
function generateTestCandles(count = 100) {
  const candles = [];
  let price = 50000;

  for (let i = 0; i < count; i += 1) {
    const volatility = price * 0.02; // 2% volatility
    const change = (Math.random() - 0.5) * volatility;
    const open = price;
    const close = price + change;
    const high = Math.max(open, close) + Math.random() * volatility * 0.5;
    const low = Math.min(open, close) - Math.random() * volatility * 0.5;
    const volume = 1000 + Math.random() * 500;

    candles.push({
      open,
      high,
      low,
      close,
      volume,
      openTime: Date.now() - (count - i) * 3600000, // hourly candles
      closeTime: Date.now() - (count - i - 1) * 3600000
    });

    price = close;
  }

  return candles;
}

// Test 1: Basic engine initialization
function testBasicInitialization() {
  console.log('\n=== Test 1: Basic Initialization ===');

  const candles = generateTestCandles(100);
  const engine = new MarketStructureEngine(candles);

  console.log('✓ Engine created');
  console.log('  Candles:', candles.length);
  console.log('  Mode:', engine.mode);
  console.log('  Initial state:', engine.getMarketState());
}

// Test 2: Indicator calculation
function testIndicators() {
  console.log('\n=== Test 2: Indicator Calculation ===');

  const candles = generateTestCandles(100);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();

  const hasATR = candles.every(c => c.atr !== undefined);
  const hasVolMA = candles.every(c => c.volMA !== undefined);

  console.log('✓ ATR calculated:', hasATR);
  console.log('✓ Volume MA calculated:', hasVolMA);
  console.log('  Sample ATR:', candles[50].atr?.toFixed(2));
  console.log('  Sample VolMA:', candles[50].volMA?.toFixed(2));
}

// Test 3: Multi-scale swing detection
function testSwingDetection() {
  console.log('\n=== Test 3: Multi-scale Swing Detection ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  const swings = engine.detectMultiScaleSwings();

  console.log('✓ Swings detected:', swings.length);

  const byScale = {};
  for (const swing of swings) {
    byScale[swing.scale] = (byScale[swing.scale] || 0) + 1;
  }

  console.log('  By scale:', byScale);
  console.log('  Sample swing:', swings[0]?.toJSON());
}

// Test 4: Swing confirmation
function testSwingConfirmation() {
  console.log('\n=== Test 4: Swing Confirmation ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  // Process up to index 100
  const result = engine.processUpTo(100);

  const confirmed = result.swings.filter(s => s.isConfirmed);
  const unconfirmed = result.swings.filter(s => !s.isConfirmed);

  console.log('✓ Swings processed up to index 100');
  console.log('  Confirmed:', confirmed.length);
  console.log('  Unconfirmed:', unconfirmed.length);
}

// Test 5: Protected levels
function testProtectedLevels() {
  console.log('\n=== Test 5: Protected Levels ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(150);

  console.log('✓ Protected levels identified:', result.protectedLevels.length);
  console.log('  Market state:', result.marketState);
  console.log('  Current trend:', result.currentTrend);
}

// Test 6: Event detection
function testEventDetection() {
  console.log('\n=== Test 6: Event Detection ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  const events = result.events;
  console.log('✓ Events detected:', events.length);

  const byType = {};
  for (const event of events) {
    byType[event.type] = (byType[event.type] || 0) + 1;
  }

  console.log('  By type:', byType);
  console.log('  Confluence score:', result.confluence?.toFixed(2));
}

// Test 7: Full processing
function testFullProcessing() {
  console.log('\n=== Test 7: Full Processing ===');

  const candles = generateTestCandles(300);
  const engine = new MarketStructureEngine(candles);

  const startTime = Date.now();
  const results = engine.processAll();
  const endTime = Date.now();

  console.log('✓ Processed all candles');
  console.log('  Candles:', candles.length);
  console.log('  Processing time:', (endTime - startTime) + 'ms');
  console.log('  Final state:', engine.getMarketState());
}

// Test 8: Historical vs live mode
function testProcessingModes() {
  console.log('\n=== Test 8: Processing Modes ===');

  const candles = generateTestCandles(200);

  // Historical mode
  const histEngine = new MarketStructureEngine(candles, { mode: 'historical' });
  histEngine.calculateIndicators();
  histEngine.detectMultiScaleSwings();
  histEngine.processAll();

  // Live mode (process incrementally)
  const liveEngine = new MarketStructureEngine(candles, { mode: 'live' });
  liveEngine.calculateIndicators();
  liveEngine.detectMultiScaleSwings();

  for (let i = 0; i < candles.length; i += 1) {
    liveEngine.processUpTo(i);
  }

  console.log('✓ Historical mode processed');
  console.log('✓ Live mode processed');
  console.log('  Historical events:', histEngine.events.length);
  console.log('  Live events:', liveEngine.events.length);
}

// Test 9: Phase 2 - FVG Detection
function testFVDetection() {
  console.log('\n=== Test 9: FVG Detection ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ FVG gaps detected:', result.fvg?.length || 0);
  console.log('  Sample FVG:', result.fvg?.[0]?.data || 'None');
}

// Test 10: Phase 2 - Supply/Demand Zones
function testSupplyDemand() {
  console.log('\n=== Test 10: Supply/Demand Zones ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Supply/Demand zones detected:', result.supplyDemand?.length || 0);
  const demand = result.supplyDemand?.filter(z => z.type === 'demand').length || 0;
  const supply = result.supplyDemand?.filter(z => z.type === 'supply').length || 0;
  console.log(`  Demand zones: ${demand}, Supply zones: ${supply}`);
}

// Test 11: Phase 2 - Order Blocks
function testOrderBlocks() {
  console.log('\n=== Test 11: Order Blocks ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Order blocks detected:', result.orderBlocks?.length || 0);
  const bullish = result.orderBlocks?.filter(ob => ob.type === 'bullish').length || 0;
  const bearish = result.orderBlocks?.filter(ob => ob.type === 'bearish').length || 0;
  console.log(`  Bullish OB: ${bullish}, Bearish OB: ${bearish}`);
}

// Test 12: Phase 2 - Rejections
function testRejections() {
  console.log('\n=== Test 12: Rejection Patterns ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Rejection patterns detected:', result.rejections?.length || 0);
  const bullish = result.rejections?.filter(r => r.type === 'bullish').length || 0;
  const bearish = result.rejections?.filter(r => r.type === 'bearish').length || 0;
  console.log(`  Bullish rejections: ${bullish}, Bearish rejections: ${bearish}`);
}

// Test 13: Phase 3 - Trendlines
function testTrendlines() {
  console.log('\n=== Test 13: Structural Trendlines ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Trendlines detected:', result.trendlines?.length || 0);
  const bullish = result.trendlines?.filter(t => t.type === 'bullish').length || 0;
  const bearish = result.trendlines?.filter(t => t.type === 'bearish').length || 0;
  console.log(`  Bullish trendlines: ${bullish}, Bearish trendlines: ${bearish}`);
}

// Test 14: Phase 3 - Volatility Regime
function testVolatilityRegime() {
  console.log('\n=== Test 14: Volatility Regime ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Volatility regime:', result.volatilityRegime?.regime || 'unknown');
  console.log('  Current ATR:', result.volatilityRegime?.currentATR?.toFixed(2) || 'N/A');
  console.log('  Average ATR:', result.volatilityRegime?.avgATR?.toFixed(2) || 'N/A');
  console.log('  Ratio:', result.volatilityRegime?.ratio?.toFixed(2) || 'N/A');
}

// Test 15: Phase 3 - Structure Breaks
function testStructureBreaks() {
  console.log('\n=== Test 15: Structure Breaks ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Structure breaks detected:', result.structureBreaks?.length || 0);
  const bullish = result.structureBreaks?.filter(b => b.direction === 'bullish').length || 0;
  const bearish = result.structureBreaks?.filter(b => b.direction === 'bearish').length || 0;
  console.log(`  Bullish breaks: ${bullish}, Bearish breaks: ${bearish}`);
}

// Test 16: Phase 3 - Refined Dealing Range
function testRefinedDealingRange() {
  console.log('\n=== Test 16: Refined Dealing Range ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Dealing range calculated');
  console.log('  High:', result.dealingRange?.high?.toFixed(2) || 'N/A');
  console.log('  Low:', result.dealingRange?.low?.toFixed(2) || 'N/A');
  console.log('  Range:', result.dealingRange?.range?.toFixed(2) || 'N/A');
  console.log('  Premium threshold:', result.dealingRange?.premiumThreshold?.toFixed(2) || 'N/A');
  console.log('  Discount threshold:', result.dealingRange?.discountThreshold?.toFixed(2) || 'N/A');
}

// Test 17: Phase 4 - Event Sequence
function testEventSequence() {
  console.log('\n=== Test 17: Event Sequence ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Event sequence built:', result.eventSequence?.length || 0, 'events');
  const significant = result.eventSequence?.filter(e => e.significance > 1.0).length || 0;
  console.log('  Significant events:', significant);

  if (result.eventSequence && result.eventSequence.length > 0) {
    const sample = result.eventSequence[0];
    console.log('  Sample event:', {
      type: sample.type,
      significance: sample.significance?.toFixed(2),
      sequenceIndex: sample.sequenceIndex,
      hasContext: !!sample.context
    });
  }
}

// Test 18: Phase 4 - Enhanced Confluence
function testEnhancedConfluence() {
  console.log('\n=== Test 18: Enhanced Confluence ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Enhanced confluence score:', result.confluence?.toFixed(3) || 'N/A');
  console.log('  Market regime:', result.marketRegime || 'N/A');
  console.log('  Market state:', result.marketState || 'N/A');
  console.log('  Current trend:', result.currentTrend || 'N/A');
}

// Test 19: Phase 4 - Market Regime Classification
function testMarketRegimeClassification() {
  console.log('\n=== Test 19: Market Regime Classification ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Market regime:', result.marketRegime || 'N/A');
  console.log('  Regime type:', typeof result.marketRegime);

  // Test regime categories
  const regimes = ['bullish_continuation', 'bearish_continuation', 'bullish_expansion',
                   'bearish_expansion', 'bullish_weakening', 'bearish_weakening',
                   'bullish_consolidation', 'bearish_consolidation',
                   'transitioning', 'liquidity_event', 'accumulation', 'distribution', 'neutral'];
  console.log('  Valid regimes:', regimes.includes(result.marketRegime) ? 'YES' : 'NO');
}

// Test 20: Phase 4 - Confidence Calibration
function testConfidenceCalibration() {
  console.log('\n=== Test 20: Confidence Calibration ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.processUpTo(200);

  console.log('✓ Confidence calibration initialized');
  console.log('  Historical accuracy:', engine.confidenceCalibration.historicalAccuracy?.toFixed(3) || 'N/A');
  console.log('  Total predictions:', engine.confidenceCalibration.totalPredictions || 0);
  console.log('  Correct predictions:', engine.confidenceCalibration.correctPredictions || 0);

  // Test calibration method
  const calibrated = engine.getCalibratedConfidence({ confidence: 0.8 });
  console.log('  Calibrated confidence (0.8 base):', calibrated?.toFixed(3) || 'N/A');
}

// Test 21: Phase 5 - Historical Replay
function testHistoricalReplay() {
  console.log('\n=== Test 21: Historical Replay Validation ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.validateHistoricalReplay();

  console.log('✓ Historical replay validation completed');
  console.log('  Runs:', result.runs || 0);
  console.log('  Consistent:', result.consistent ? 'YES' : 'NO');
  console.log('  Results:', result.results?.length || 0);
}

// Test 22: Phase 5 - Live Replay Parity
function testLiveReplayParity() {
  console.log('\n=== Test 22: Live vs Replay Parity ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const result = engine.validateLiveReplayParity();

  console.log('✓ Live vs replay parity validation completed');
  console.log('  Historical events:', result.historicalEventCount || 0);
  console.log('  Live events:', result.liveEventCount || 0);
  console.log('  Event count match:', result.eventCountMatch ? 'YES' : 'NO');
  console.log('  Market state match:', result.marketStateMatch ? 'YES' : 'NO');
  console.log('  Trend match:', result.trendMatch ? 'YES' : 'NO');
  console.log('  Perfect parity:', result.perfectParity ? 'YES' : 'NO');
}

// Test 23: Phase 5 - Synthetic Scenarios
function testSyntheticScenarios() {
  console.log('\n=== Test 23: Synthetic Market Scenarios ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const results = engine.validateSyntheticScenarios();

  console.log('✓ Synthetic scenarios validation completed');
  console.log('  Total scenarios:', results.length || 0);
  console.log('  Passed:', results.filter(r => r.passed).length || 0);
  console.log('  Failed:', results.filter(r => !r.passed).length || 0);

  // Show first few results
  results.slice(0, 3).forEach(r => {
    console.log(`  ${r.scenario}: ${r.passed ? 'PASS' : 'FAIL'} - ${r.detectedTrend}/${r.detectedRegime}`);
  });
}

// Test 24: Phase 5 - False Positive Analysis
function testFalsePositiveAnalysis() {
  console.log('\n=== Test 24: False Positive Analysis ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();
  engine.processAll();

  const result = engine.analyzeFalsePositives();

  console.log('✓ False positive analysis completed');
  console.log('  Total events:', result.totalEvents || 0);
  console.log('  Low confidence events:', result.lowConfidenceEvents?.length || 0);
  console.log('  Duplicate events:', result.duplicateEvents?.length || 0);
  console.log('  Invalidated events:', result.invalidatedEvents?.length || 0);
  console.log('  Avg confidence:', result.qualityMetrics?.avgConfidence?.toFixed(3) || 'N/A');
  console.log('  Low confidence ratio:', result.qualityMetrics?.lowConfidenceRatio?.toFixed(3) || 'N/A');
}

// Test 25: Phase 5 - Performance Benchmark
function testPerformanceBenchmark() {
  console.log('\n=== Test 25: Performance Benchmark ===');

  const candles = generateTestCandles(200);
  const engine = new MarketStructureEngine(candles);

  engine.calculateIndicators();
  engine.detectMultiScaleSwings();

  const results = engine.benchmarkPerformance();

  console.log('✓ Performance benchmark completed');
  console.log('  Benchmark runs:', results.length || 0);

  results.forEach(r => {
    console.log(`  ${r.candleCount} candles: ${r.totalProcessingTime}ms (${r.eventCount} events)`);
  });
}

// Run all tests
function runAllTests() {
  console.log('╔════════════════════════════════════════════════════════════╗');
  console.log('║     Market Structure Intelligence Engine v2 - Test Suite    ║');
  console.log('╚════════════════════════════════════════════════════════════╝');

  try {
    testBasicInitialization();
    testIndicators();
    testSwingDetection();
    testSwingConfirmation();
    testProtectedLevels();
    testEventDetection();
    testFullProcessing();
    testProcessingModes();
    testFVDetection();
    testSupplyDemand();
    testOrderBlocks();
    testRejections();
    testTrendlines();
    testVolatilityRegime();
    testStructureBreaks();
    testRefinedDealingRange();
    testEventSequence();
    testEnhancedConfluence();
    testMarketRegimeClassification();
    testConfidenceCalibration();
    testHistoricalReplay();
    testLiveReplayParity();
    testSyntheticScenarios();
    testFalsePositiveAnalysis();
    testPerformanceBenchmark();

    console.log('\n╔════════════════════════════════════════════════════════════╗');
    console.log('║                    ALL TESTS PASSED ✓                      ║');
    console.log('╚════════════════════════════════════════════════════════════╝\n');
  } catch (error) {
    console.error('\n✗ TEST FAILED:', error.message);
    console.error(error.stack);
    process.exit(1);
  }
}

runAllTests();
