// Fetch real BTC candle data from Binance and test all engines
const https = require('https');

function fetchBinanceKlines(symbol, interval, limit = 500) {
  return new Promise((resolve, reject) => {
    const url = `https://api.binance.com/api/v3/klines?symbol=${symbol}&interval=${interval}&limit=${limit}`;
    
    https.get(url, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const klines = JSON.parse(data);
          if (!Array.isArray(klines)) {
            reject(new Error('Invalid response from Binance'));
            return;
          }
          
          const candles = klines.map(k => ({
            timestamp: k[0],
            open: parseFloat(k[1]),
            high: parseFloat(k[2]),
            low: parseFloat(k[3]),
            close: parseFloat(k[4]),
            volume: parseFloat(k[5])
          }));
          
          resolve(candles);
        } catch (e) {
          reject(e);
        }
      });
    }).on('error', reject);
  });
}

async function main() {
  console.log('Fetching BTC 1h candles from Binance...');
  
  try {
    const candles = await fetchBinanceKlines('BTCUSDT', '1h', 500);
    console.log(`Fetched ${candles.length} candles`);
    console.log(`Date range: ${new Date(candles[0].timestamp).toISOString()} to ${new Date(candles[candles.length-1].timestamp).toISOString()}\n`);
    
    // Import all three engines
    const { MarketStructureEngine: V3Engine } = require('./market_strategy_v3');
    const { MarketStructureEngine: V2Engine } = require('./market_structure_v2');
    const { detectMarketStructures: V1Detect } = require('./market_structure');
    
    // Test V1 Engine
    console.log('--- V1 ENGINE (Legacy) ---');
    const v1Start = Date.now();
    try {
      const v1Result = V1Detect(candles, {
        lookback: 20,
        srLookback: 100,
        trendLookback: 10,
        patternLookback: 5
      });
      const v1Time = Date.now() - v1Start;
      
      console.log(`Processing time: ${v1Time}ms`);
      console.log(`Swings: ${v1Result.swings?.length || 0}`);
      console.log(`Support/Resistance: ${v1Result.supportResistance?.length || 0}`);
      console.log(`Trend Lines: ${v1Result.trendLines?.length || 0}`);
      console.log(`Supply/Demand: ${(v1Result.demandZones?.length || 0) + (v1Result.supplyZones?.length || 0)}`);
      console.log(`FVGs: ${v1Result.fvgs?.length || 0}`);
      console.log(`Premium/Discount: ${v1Result.premiumDiscount ? 'Yes' : 'No'}`);
      console.log(`Current Trend: ${v1Result.trend || 'N/A'}`);
    } catch (e) {
      console.log(`V1 Error: ${e.message}`);
    }
    
    // Test V2 Engine
    console.log('\n--- V2 ENGINE (Intelligence) ---');
    const v2Start = Date.now();
    try {
      const v2Engine = new V2Engine(candles, {
        atrPeriod: 14,
        volumePeriod: 20,
        swingScales: {
          major: { sensitivity: 10, minATR: 1.8 },
          intermediate: { sensitivity: 7, minATR: 1.0 },
          internal: { sensitivity: 4, minATR: 0.55 },
          minor: { sensitivity: 2, minATR: 0.25 }
        }
      });
      const v2Result = v2Engine.processAll();
      const v2Time = Date.now() - v2Start;
      
      console.log(`Processing time: ${v2Time}ms`);
      console.log(`Swings: ${v2Result.swings?.length || 0}`);
      console.log(`Events: ${v2Result.events?.length || 0}`);
      console.log(`Protected Levels: ${v2Result.protectedLevels?.length || 0}`);
      console.log(`FVGs: ${v2Result.fvg?.length || 0}`);
      console.log(`Supply/Demand: ${v2Result.supplyDemand?.length || 0}`);
      console.log(`Order Blocks: ${v2Result.orderBlocks?.length || 0}`);
      console.log(`Rejections: ${v2Result.rejections?.length || 0}`);
      console.log(`Trendlines: ${v2Result.trendlines?.length || 0}`);
      console.log(`Liquidity Pools: ${v2Result.liquidityPools?.length || 0}`);
      console.log(`Support/Resistance: ${v2Result.supportResistance?.length || 0}`);
      console.log(`Current Trend: ${v2Result.currentTrend || 'N/A'}`);
      console.log(`Market State: ${v2Result.marketState || 'N/A'}`);
      console.log(`Confluence: ${v2Result.confluence?.toFixed(3) || 'N/A'}`);
      
      // Run V2 validations
      console.log('\nV2 Validations:');
      const v2Validations = v2Engine.runAllValidations();
      console.log(`  Historical Replay: ${v2Validations.historicalReplay.consistent ? 'PASS' : 'FAIL'}`);
      console.log(`  Live/Replay Parity: ${v2Validations.liveReplayParity.perfectParity ? 'PASS' : 'FAIL'}`);
      console.log(`  Causality: ${v2Validations.causality.passed ? 'PASS' : 'FAIL'}`);
    } catch (e) {
      console.log(`V2 Error: ${e.message}`);
      console.log(e.stack);
    }
    
    // Test V3 Engine
    console.log('\n--- V3 ENGINE (Causal Intelligence) ---');
    const v3Start = Date.now();
    try {
      const v3Engine = new V3Engine(candles, {
        atrPeriod: 14,
        volumePeriod: 20,
        swingScales: {
          major: { sensitivity: 10, minATR: 1.8 },
          intermediate: { sensitivity: 7, minATR: 1.0 },
          internal: { sensitivity: 4, minATR: 0.55 },
          minor: { sensitivity: 2, minATR: 0.25 }
        }
      });
      const v3Result = v3Engine.processAll();
      const v3Time = Date.now() - v3Start;
      
      console.log(`Processing time: ${v3Time}ms`);
      console.log(`Swings: ${v3Result.swings?.length || 0}`);
      console.log(`Events: ${v3Result.events?.length || 0}`);
      console.log(`Protected Levels: ${v3Result.protectedLevels?.length || 0}`);
      console.log(`FVGs: ${v3Result.fvg?.length || 0}`);
      console.log(`Supply/Demand: ${v3Result.supplyDemand?.length || 0}`);
      console.log(`Order Blocks: ${v3Result.orderBlocks?.length || 0}`);
      console.log(`Rejections: ${v3Result.rejections?.length || 0}`);
      console.log(`Trendlines: ${v3Result.trendlines?.length || 0}`);
      console.log(`Liquidity Pools: ${v3Result.liquidityPools?.length || 0}`);
      console.log(`Support/Resistance: ${v3Result.supportResistance?.length || 0}`);
      console.log(`Current Trend: ${v3Result.currentTrend || 'N/A'}`);
      console.log(`External Trend: ${v3Result.externalTrend || 'N/A'}`);
      console.log(`Internal Trend: ${v3Result.internalTrend || 'N/A'}`);
      console.log(`Transition State: ${v3Result.transitionState || 'N/A'}`);
      console.log(`Market State: ${v3Result.marketState || 'N/A'}`);
      console.log(`Confluence: ${v3Result.confluence?.toFixed(3) || 'N/A'}`);
      console.log(`Premium/Discount: ${v3Result.premiumDiscount || 'N/A'}`);
      
      // Run V3 validations
      console.log('\nV3 Validations:');
      const v3Validations = v3Engine.runAllValidations();
      console.log(`  Historical Replay: ${v3Validations.historicalReplay.consistent ? 'PASS' : 'FAIL'}`);
      console.log(`  Live/Replay Parity: ${v3Validations.liveReplayParity.perfectParity ? 'PASS' : 'FAIL'}`);
      console.log(`  Causality: ${v3Validations.causality.passed ? 'PASS' : 'FAIL'}`);
      
      // Event breakdown
      console.log('\nV3 Event Breakdown:');
      const eventTypes = {};
      v3Result.events.forEach(e => {
        eventTypes[e.type] = (eventTypes[e.type] || 0) + 1;
      });
      Object.entries(eventTypes).forEach(([type, count]) => {
        console.log(`  ${type}: ${count}`);
      });
      
      // Recent events (last 10)
      console.log('\nV3 Recent Events (last 10):');
      const recentEvents = v3Result.events.slice(-10);
      recentEvents.forEach(e => {
        const idx = e.originIndex;
        const candle = candles[idx];
        const time = candle ? new Date(candle.timestamp).toISOString() : 'N/A';
        console.log(`  [${time}] ${e.type} ${e.data.direction || ''} @ ${e.data.brokenLevel || e.data.liquidityPrice || e.data.closePrice || 'N/A'} (conf: ${e.confidence?.toFixed(2) || 'N/A'})`);
      });
      
    } catch (e) {
      console.log(`V3 Error: ${e.message}`);
      console.log(e.stack);
    }
    
    console.log('\n=== Comparison Summary ===');
    console.log('V1: Legacy pattern matching, no state, no confirmation tracking');
    console.log('V2: Stateful but has lookahead bias, non-incremental processing');
    console.log('V3: Causal, incremental, persistent state, proper confirmation');
    
  } catch (e) {
    console.error('Error fetching data:', e.message);
  }
}

main();