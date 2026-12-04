# V4 Trading Logic - How It Works

## Executive Summary

V4 is an **experimental trading strategy** that uses field-theory-inspired mathematical metrics to detect market opportunities. It does NOT use actual physics equations for trading - it's an analogy/model that applies similar mathematical structures to market data.

**Important**: V4 has experienced losses. This document explains what's happening so you can understand, tweak, or fix it.

---

## The V4 Signal Pipeline

### 1. Data Requirements

V4 requires candle data with these **indicators pre-calculated**:
- `ema20` - 20-period Exponential Moving Average
- `ema50` - 50-period Exponential Moving Average
- `rsi` - Relative Strength Index
- `atr` - Average True Range
- `volma` - Volume Moving Average

These are calculated by the strategy lab manager before V4 sees the data.

### 2. Feature Calculation (`computeV4Features`)

For each candle, V4 calculates 5 "field" components:

#### A. Velocity & Acceleration
```javascript
logReturn = log(close / previousClose)
velocity = logReturn / atrFraction
acceleration = (logReturn - previousLogReturn) / atrFraction
```
- **Velocity**: Price change normalized by volatility (ATR)
- **Acceleration**: Change in velocity (momentum acceleration)

#### B. Normalized Fields (using tanh to clamp to -1 to 1)
```javascript
trendField = tanh((ema20 - ema50) / atr)
momentumField = tanh(velocity / 0.9)
accelerationField = tanh(acceleration / 0.8)
```
- **Trend**: EMA crossover strength (positive = bullish trend)
- **Momentum**: Normalized price velocity
- **Acceleration**: Momentum change direction

#### C. Candle Pressure & Volume
```javascript
closeLocation = (2*close - high - low) / range  // -1 to 1
volumeActivity = (volume / volma - 1) / 1.5     // normalized volume
volumePressure = volumeActivity * closeLocation
```
- **Close location**: Where price closed within the candle (-1 = low, +1 = high)
- **Volume pressure**: High volume + bullish close = bullish pressure

#### D. Structure & Sweep Detection
```javascript
// Look back N candles (default 12)
priorHigh = max(high of lookback period)
priorLow = min(low of lookback period)

sweptHigh = (high > priorHigh) AND (close < priorHigh)  // Bull trap
sweptLow = (low < priorLow) AND (close > priorLow)      // Bear trap

structureField = sweptLow ? 1 : sweptHigh ? -1 : 0
```
- **Swept low**: Price broke below recent low but closed above it (bullish reversal)
- **Swept high**: Price broke above recent high but closed below it (bearish reversal)

#### E. Combined Score
```javascript
score = 0.30*trendField +
        0.25*momentumField +
        0.15*accelerationField +
        0.15*volumePressure +
        0.15*structureField
```
The score is clamped to [-1, 1]. Higher = more bullish, Lower = more bearish.

**Current weights (NOT optimized)**:
- Trend: 30%
- Momentum: 25%
- Acceleration: 15%
- Volume Pressure: 15%
- Structure: 15%

### 3. Signal Generation (`detectV4Signals`)

A signal is generated when:
```javascript
if (score >= minScore AND rsi between minRsi and maxRsi) {
    direction = 'bullish'
} else if (score <= -minScore AND rsi between minRsi and maxRsi) {
    direction = 'bearish'
}
```

**Default parameters**:
- `minScore = 0.42` (42% bullish/bearish conviction)
- `minRsi = 20`, `maxRsi = 80` (avoid extreme overbought/oversold)
- `structureLookback = 12` candles

### 4. Trade Execution (in Strategy Lab Manager)

When a V4 signal is detected:

#### A. Entry Price
- Uses the **close price of the signal candle**
- Trade enters on the **next candle** (no look-ahead bias)

#### B. Take-Profit (TP) Calculation
```javascript
tpOff = max(tpDistance, atr * 2.6)
tp = bullish ? close + tpOff : close - tpOff
```
- Default `tpDistance = 50` (or can be 30, 75 from permutations)
- Also uses ATR: `atr * 2.6` takes the larger value

#### C. Stop-Loss (SL) Calculation
```javascript
slOff = max(tpDistance / 2, atr * 1.3)
sl = bullish ? close - slOff : close + slOff
```
- Stop-loss is half the TP distance
- Also uses ATR: `atr * 1.3` takes the larger value

#### D. Position Sizing
- Fixed percentage of account balance (not clearly configurable in current code)
- No compounding or risk-based sizing visible

#### E. Exit Conditions
Trade exits when:
1. Price hits TP → Close with profit
2. Price hits SL → Close with loss
3. Time-based exit? (not clearly visible in code)

---

## Why V4 Might Be Losing Money

### Potential Issues:

#### 1. **Default Weights Are Arbitrary**
The weights (30% trend, 25% momentum, etc.) are "initial research weights" that have **not been optimized or validated**. They're guesses.

#### 2. **Sweep Detection May Be Too Sensitive**
- Structure field looks back only 12 candles
- In volatile markets, sweeps happen frequently but many are false breakouts
- Default lookback may not capture true market structure

#### 3. **RSI Filter May Be Too Loose**
- RSI range 20-80 is very wide
- Allows signals in overbought/oversold territory
- Could enter when momentum is exhausted

#### 4. **TP/SL Ratios May Be Wrong**
- TP:SL ratio is always 2:1 (tpDistance vs tpDistance/2)
- This assumes markets will move 2x the distance before reversing
- In choppy/ranging markets, this fails often

#### 5. **No Trend Context**
- V4 can give signals in ranging markets
- The trend field only looks at EMA crossover, not overall trend
- No filter for ADX or other trend strength indicators

#### 6. **Volume Pressure May Be Misleading**
- High volume doesn't always mean continuation
- Can signal climactic tops/bottoms (reversals)
- Volume analysis needs more context

#### 7. **No Volatility Filter**
- Low volatility (small ATR) still generates signals
- Small moves may not cover fees/slippage
- Should have minimum ATR threshold

#### 8. **Signal Frequency vs Quality**
- With minScore=0.42, signals may be too frequent
- Lower score threshold = more signals = lower quality
- Need to find the optimal balance

---

## How to Debug and Improve V4

### Step 1: Analyze Your Losses

Add logging to see what's happening:

```javascript
// In v4_market_adapter.js, add before signal push:
console.log({
  timestamp: candle.openTime,
  close,
  score: features.score,
  trend: features.trendField,
  momentum: features.momentumField,
  acceleration: features.accelerationField,
  volumePressure: features.volumePressure,
  structure: features.structureField,
  rsi: features.rsi,
  direction
});
```

### Step 2: Check Signal Distribution

Run backtests and collect:
- How many signals per day/week?
- Win rate for bullish vs bearish?
- Win rate by timeframe?
- Win rate by RSI range?
- Win rate by structure field value?

### Step 3: Test Tweaks

#### A. Adjust MinScore
```javascript
// Try higher threshold for fewer, higher-quality signals
minScore: 0.50  // instead of 0.42
minScore: 0.60  // even more selective
```

#### B. Tighten RSI Filter
```javascript
// Avoid extreme zones
minRsi: 30, maxRsi: 70  // instead of 20-80
minRsi: 35, maxRsi: 65  // even tighter
```

#### C. Change Structure Lookback
```javascript
// Look at more candles for true structure
structureLookback: 20  // instead of 12
structureLookback: 24  // daily-ish on 1h
```

#### D. Adjust Weights
```javascript
// In v4_market_adapter.js, line 245-252:
// Try different weight combinations:
score = 0.40*trendField +      // More weight on trend
        0.20*momentumField +
        0.10*accelerationField +
        0.15*volumePressure +
        0.15*structureField

// Or emphasize structure:
score = 0.25*trendField +
        0.20*momentumField +
        0.10*accelerationField +
        0.15*volumePressure +
        0.30*structureField    // More weight on sweeps
```

#### E. Add Volatility Filter
```javascript
// In computeV4Features, add:
if (atrFraction < 0.005) {  // Less than 0.5% volatility
  return null;  // Skip signal
}
```

#### F. Add Trend Strength Filter
```javascript
// Only trade when trend is strong
if (Math.abs(trendField) < 0.3) {
  return null;  // Trend too weak
}
```

#### G. Change TP/SL Ratio
```javascript
// In strategy_lab_manager.js, line 897-905:
// Try different ratios:
const tpOff = Math.max(tpDistance, atr * 3.0);  // Wider TP
const slOff = Math.max(tpDistance / 3, atr * 1.0);  // Tighter SL
// Or use ATR-only:
const tpOff = atr * 2.0;
const slOff = atr * 1.0;
```

### Step 4: A/B Test

Use the Strategy Lab to test variants:
1. Generate permutations with different V4 parameters
2. Run backtests on all variants
3. Compare win rate, Sharpe ratio, max drawdown
4. Pick the best performer

### Step 5: Out-of-Sample Testing

Critical step:
1. Optimize on historical data (e.g., Jan 2023 - June 2023)
2. Test on unseen data (e.g., July 2023 - Dec 2023)
3. If performance drops significantly, you're overfitting
4. Go back to step 3 with simpler logic

---

## Quick Diagnostic Checklist

Run these checks to understand your losses:

- [ ] What's the overall win rate? (should be >50% for 2:1 TP:SL)
- [ ] What's the average risk:reward actually achieved?
- [ ] Are losses concentrated in specific timeframes?
- [ ] Are losses from trending or ranging markets?
- [ ] Is RSI filtering working? (check signal RSI distribution)
- [ ] Are structure sweeps actually predictive? (check structure field vs outcome)
- [ ] Is volume pressure helping or hurting? (separate win rate by volume activity)
- [ ] Are you losing more on bulls or bears?
- [ ] What's the average trade duration?

---

## Recommended Immediate Actions

1. **Increase minScore to 0.50 or 0.55** - Reduce signal frequency, increase quality
2. **Tighten RSI to 30-70** - Avoid extreme zones
3. **Add volatility filter** - Skip low-volatility periods
4. **Analyze your trade log** - Identify which component is causing losses
5. **Test one change at a time** - Don't change everything at once

---

## Important Notes

- V4 is **not using actual physics equations** for trading
- It's a **mathematical analogy** - field theory structures applied to markets
- The physics modules (v4_*.py) are for **research only**, not trading
- Only `v4_market_adapter.js` affects trading decisions
- This is **experimental software** - no guarantee of profit
- Always backtest thoroughly before live trading
- Consider fees, slippage, and emotional factors

---

## Files to Modify

To tweak V4 trading logic:
- `v4_market_adapter.js` - Signal detection logic, weights, filters
- `strategy_lab_manager.js` - TP/SL calculation, entry/exit logic

To monitor V4:
- `strategyLab.html` - Visual dashboard
- `v4_adapter_self_test.js` - Run basic validation

To understand the theory (not for trading):
- `v4_theory.py` - Symbolic field theory research
- `v4_consistency.py` - Physics consistency checks
