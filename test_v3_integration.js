// Test V3 integration with V4 adapter using Strategy Lab Manager's indicator calculation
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

// Calculate indicators (same as Strategy Lab Manager)
function calculateIndicators(candles) {
  const calcEMA = (p) => {
    const em = [];
    const k = 2 / (p + 1);
    let sum = 0;
    
    for (let i = 0; i < candles.length; i += 1) {
      if (i < p - 1) {
        sum += candles[i].close;
        em.push(null);
      } else if (i === p - 1) {
        sum += candles[i].close;
        em.push(sum / p);
      } else {
        em.push(
          candles[i].close * k +
          em[i - 1] * (1 - k)
        );
      }
    }
    
    return em;
  };
  
  const ema20 = calcEMA(20);
  const ema50 = calcEMA(50);
  
  const calcRSI = (p = 14) => {
    const rsi = [];
    for (let i = 0; i < candles.length; i += 1) {
      if (i < p) {
        rsi.push(null);
        continue;
      }
      let g = 0;
      let l = 0;
      for (let j = i - p + 1; j <= i; j += 1) {
        const diff = candles[j].close - candles[j - 1].close;
        if (diff >= 0) g += diff;
        else l -= diff;
      }
      rsi.push(100 - 100 / (1 + (g / p) / Math.max(l / p, 1e-9)));
    }
    return rsi;
  };
  
  const rsi = calcRSI();
  
  const calcATR = (p = 14) => {
    const tr = [0];
    for (let i = 1; i < candles.length; i += 1) {
      tr.push(
        Math.max(
          candles[i].high - candles[i].low,
          Math.abs(candles[i].high - candles[i - 1].close),
          Math.abs(candles[i].low - candles[i - 1].close)
        )
      );
    }
    const atr = [tr[0]];
    for (let i = 1; i < tr.length; i += 1) {
      if (i < p) {
        atr.push(tr.slice(0, i + 1).reduce((a, b) => a + b, 0) / (i + 1));
      } else {
        atr.push((atr[i - 1] * (p - 1) + tr[i]) / p);
      }
    }
    return atr;
  };
  
  const atr = calcATR(14);
  
  const calcVolMA = (p = 20) => {
    const volma = [];
    for (let i = 0; i < candles.length; i += 1) {
      if (i < p - 1) {
        volma.push(null);
      } else {
        const start = Math.max(0, i - p + 1);
        const window = candles.slice(start, i + 1);
        volma.push(window.reduce((sum, c) => sum + c.volume, 0) / window.length);
      }
    }
    return volma;
  };
  
  const volma = calcVolMA(20);
  
  // Add indicators to candles
  for (let i = 0; i < candles.length; i += 1) {
    candles[i].ema20 = ema20[i];
    candles[i].ema50 = ema50[i];
    candles[i].rsi = rsi[i];
    candles[i].atr = atr[i];
    candles[i].volma = volma[i];
  }
  
  return candles;
}

async function main() {
  console.log('Testing V3 integration with V4 adapter...\n');
  
  try {
    let candles = await fetchBinanceKlines('BTCUSDT', '1h', 500);
    console.log(`Fetched ${candles.length} candles`);
    
    // Calculate indicators
    candles = calculateIndicators(candles);
    console.log('Calculated indicators (EMA, RSI, ATR, Volume MA)\n');
    
    const { computeV4Features, detectV4Signals } = require('./v4_market_adapter');
    
    // Test V3 engine
    console.log('--- V3 ENGINE ---');
    const v3Start = Date.now();
    const v3Signals = detectV4Signals(candles, {
      minScore: 0.42,
      enableStructures: true,
      structureEngine: 'v3',
      structureLookback: 20,
      minATRFraction: 0.003
    });
    const v3Time = Date.now() - v3Start;
    
    console.log(`Processing time: ${v3Time}ms`);
    console.log(`Signals detected: ${v3Signals.length}`);
    
    if (v3Signals.length > 0) {
      const lastSignal = v3Signals[v3Signals.length - 1];
      console.log(`\nLast signal:`);
      console.log(`  Index: ${lastSignal.i}`);
      console.log(`  Direction: ${lastSignal.direction}`);
      console.log(`  Score: ${lastSignal.score?.toFixed(3)}`);
      console.log(`  Confidence: ${(lastSignal.confidence * 100).toFixed(1)}%`);
      
      if (lastSignal.features?.v2Metrics) {
        console.log(`\nV3 Metrics:`);
        console.log(`  Engine: ${lastSignal.features.v2Metrics.engine}`);
        console.log(`  Market State: ${lastSignal.features.v2Metrics.marketState}`);
        console.log(`  Trend: ${lastSignal.features.v2Metrics.currentTrend}`);
        console.log(`  Confluence: ${(lastSignal.features.v2Metrics.confluence * 100).toFixed(1)}%`);
        console.log(`  Regime: ${lastSignal.features.v2Metrics.marketRegime}`);
        console.log(`  Events: ${lastSignal.features.v2Metrics.events}`);
        console.log(`  Swings: ${lastSignal.features.v2Metrics.swings}`);
      }
    }
    
    // Test V2 engine for comparison
    console.log('\n--- V2 ENGINE ---');
    const v2Start = Date.now();
    const v2Signals = detectV4Signals(candles, {
      minScore: 0.42,
      enableStructures: true,
      structureEngine: 'v2',
      structureLookback: 20,
      minATRFraction: 0.003
    });
    const v2Time = Date.now() - v2Start;
    
    console.log(`Processing time: ${v2Time}ms`);
    console.log(`Signals detected: ${v2Signals.length}`);
    
    // Test V1 engine for comparison
    console.log('\n--- V1 ENGINE ---');
    const v1Start = Date.now();
    const v1Signals = detectV4Signals(candles, {
      minScore: 0.42,
      enableStructures: true,
      structureEngine: 'v1',
      structureLookback: 20,
      minATRFraction: 0.003
    });
    const v1Time = Date.now() - v1Start;
    
    console.log(`Processing time: ${v1Time}ms`);
    console.log(`Signals detected: ${v1Signals.length}`);
    
    console.log('\n=== Summary ===');
    console.log(`V3: ${v3Signals.length} signals in ${v3Time}ms`);
    console.log(`V2: ${v2Signals.length} signals in ${v2Time}ms`);
    console.log(`V1: ${v1Signals.length} signals in ${v1Time}ms`);
    
    // Show signal distribution
    if (v3Signals.length > 0) {
      console.log('\nV3 Signal Distribution:');
      const bullish = v3Signals.filter(s => s.direction === 'bullish').length;
      const bearish = v3Signals.filter(s => s.direction === 'bearish').length;
      console.log(`  Bullish: ${bullish}`);
      console.log(`  Bearish: ${bearish}`);
    }
    
  } catch (e) {
    console.error('Error:', e.message);
    console.log(e.stack);
  }
}

main();