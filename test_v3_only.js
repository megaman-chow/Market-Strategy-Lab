// Test V3 engine alone with real BTC data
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
    console.log(`Fetched ${candles.length} candles\n`);
    
    // Import V3 engine
    const { MarketStructureEngine: V3Engine } = require('./market_strategy_v3');
    
    console.log('--- V3 ENGINE (Causal Intelligence) ---');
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
      
      // Swing breakdown by scale
      console.log('\nV3 Swings by Scale:');
      const swingScales = {};
      v3Result.swings.forEach(s => {
        swingScales[s.scale] = (swingScales[s.scale] || 0) + 1;
      });
      Object.entries(swingScales).forEach(([scale, count]) => {
        console.log(`  ${scale}: ${count}`);
      });
      
      // Protected levels status
      console.log('\nV3 Protected Levels:');
      const protectedStatus = {};
      v3Result.protectedLevels.forEach(p => {
        protectedStatus[p.status] = (protectedStatus[p.status] || 0) + 1;
      });
      Object.entries(protectedStatus).forEach(([status, count]) => {
        console.log(`  ${status}: ${count}`);
      });
      
      // FVG status
      console.log('\nV3 FVG Status:');
      const fvgStatus = {};
      v3Result.fvg.forEach(f => {
        fvgStatus[f.status] = (fvgStatus[f.status] || 0) + 1;
      });
      Object.entries(fvgStatus).forEach(([status, count]) => {
        console.log(`  ${status}: ${count}`);
      });
      
    } catch (e) {
      console.log(`V3 Error: ${e.message}`);
      console.log(e.stack);
    }
    
  } catch (e) {
    console.error('Error fetching data:', e.message);
  }
}

main();