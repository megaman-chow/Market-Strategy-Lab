# Universal Market Structure Enhancement Roadmap

## Overview

This roadmap outlines the phased implementation of advanced market structure detection as a **universal module** that can be used by ALL strategies (v1, v2, v3, v4, etc.). Each structure type will be implemented with toggle controls for enabling/disabling.

## Architecture

- **`market_structure.js`** - Universal structure detector module (shared by all strategies)
- **`market_structure_test.js`** - Self-test suite for structure detection
- Integration points:
  - `v4_market_adapter.js` - V4 strategy integration
  - `v1_adapter.js` - V1 strategy integration (if exists)
  - `v2_adapter.js` - V2 strategy integration (if exists)
  - `strategy_lab_manager.js` - Manager-level structure signals

---

## Phase 1: Foundation & Core Structures (Priority: HIGH)

### Task 1.1: Swing High/Low Detection
**File**: `v4_market_adapter.js`

**Description**: Implement reliable swing point detection algorithm to identify market structure pivots.

**Implementation**:
- ZigZag algorithm or fractal-based swing detection
- Configurable swing sensitivity (number of candles on each side)
- Store swing highs and swing lows with their indices
- Filter swings by minimum pip/ATR distance

**Code Structure**:
```javascript
function detectSwingPoints(candles, options) {
  const sensitivity = options.swingSensitivity ?? 5; // candles on each side
  const minATRDifference = options.minSwingATR ?? 0.5; // minimum ATR multiple

  // Returns array of {index, type: 'high'|'low', price, atr}
}
```

**Toggle Control**: Enable/disable swing detection entirely

**Testing**: Verify swing points align with visual chart structure

---

### Task 1.2: BOS (Break of Structure)
**File**: `v4_market_adapter.js`

**Description**: Detect when price breaks a previous swing high (bullish BOS) or swing low (bearish BOS).

**Implementation**:
- Track last significant swing high/low
- Detect when price closes beyond the swing point
- Confirm with next candle (avoid false breaks)
- Mark BOS with strength rating (how far past the swing)

**Code Structure**:
```javascript
function detectBOS(candles, swingPoints, options) {
  const confirmCandles = options.bosConfirmCandles ?? 1;

  // Returns array of {index, type: 'bullish'|'bearish', swingIndex, strength}
}
```

**Toggle Control**: Enable/disable BOS detection

**Integration**: Add BOS as a new field component to V4 score

---

### Task 1.3: CHoCH (Change of Character)
**File**: `v4_market_adapter.js`

**Description**: Detect trend reversals when structure breaks occur after extended moves.

**Implementation**:
- Track swing sequence to identify current trend direction
- Detect when a BOS occurs against the prevailing trend
- Require minimum swing count before considering CHoCH
- Differentiate from regular BOS

**Code Structure**:
```javascript
function detectCHoCH(candles, swingPoints, bosSignals, options) {
  const minSwingsForTrend = options.minSwingsForTrend ?? 3;

  // Returns array of {index, type: 'bullish'|'bearish', trendBefore, trendAfter}
}
```

**Toggle Control**: Enable/disable CHoCH detection

**Integration**: CHoCH carries higher weight in score (reversal signal)

---

## Phase 2: Support & Resistance Zones (Priority: HIGH)

### Task 2.1: Support Level Detection
**File**: `v4_market_adapter.js`

**Description**: Identify horizontal support levels from swing lows and price rejections.

**Implementation**:
- Cluster swing lows within price tolerance (e.g., 0.5% ATR)
- Count touches/rejections at each level
- Mark level strength by touch count and recent activity
- Filter weak levels (few touches, old)

**Code Structure**:
```javascript
function detectSupportLevels(candles, swingPoints, options) {
  const priceTolerance = options.supportTolerance ?? 0.005; // 0.5%
  const minTouches = options.minSupportTouches ?? 2;

  // Returns array of {level, touches, lastTouchIndex, strength}
}
```

**Toggle Control**: Enable/disable support detection

**Integration**: Detect when price approaches support (within tolerance)

---

### Task 2.2: Resistance Level Detection
**File**: `v4_market_adapter.js`

**Description**: Identify horizontal resistance levels from swing highs and price rejections.

**Implementation**:
- Cluster swing highs within price tolerance
- Count touches/rejections at each level
- Mark level strength by touch count and recent activity
- Filter weak levels

**Code Structure**:
```javascript
function detectResistanceLevels(candles, swingPoints, options) {
  const priceTolerance = options.resistanceTolerance ?? 0.005;
  const minTouches = options.minResistanceTouches ?? 2;

  // Returns array of {level, touches, lastTouchIndex, strength}
}
```

**Toggle Control**: Enable/disable resistance detection

**Integration**: Detect when price approaches resistance

---

### Task 2.3: Dynamic Support/Resistance (EMA-based)
**File**: `v4_market_adapter.js`

**Description**: Use EMAs as dynamic support/resistance levels.

**Implementation**:
- EMA20 as near-term dynamic S/R
- EMA50 as medium-term dynamic S/R
- Detect bounces off EMAs (price closes near EMA then moves away)
- Measure bounce strength

**Code Structure**:
```javascript
function detectDynamicSR(candles, options) {
  const emaTolerance = options.emaTolerance ?? 0.002; // 0.2%
  const bounceCandles = options.bounceCandles ?? 3;

  // Returns array of {index, type: 'support'|'resistance', emaPeriod, strength}
}
```

**Toggle Control**: Enable/disable dynamic S/R

**Integration**: Add to structure field component

---

## Phase 3: Supply & Demand Zones (Priority: MEDIUM)

### Task 3.1: Demand Zone Detection
**File**: `v4_market_adapter.js`

**Description**: Identify institutional demand zones (origin of strong upward moves).

**Implementation**:
- Find large bullish candles with volume spike
- Look for base/consolidation before the move
- Define zone as the range of the base candles
- Mark zone strength by move size and subsequent retests

**Code Structure**:
```javascript
function detectDemandZones(candles, options) {
  const minBodyATR = options.minDemandBodyATR ?? 1.5; // candle body relative to ATR
  const minVolumeRatio = options.minDemandVolumeRatio ?? 1.5; // volume vs average
  const baseLookback = options.demandBaseLookback ?? 5;

  // Returns array of {high, low, originIndex, strength, retests}
}
```

**Toggle Control**: Enable/disable demand zone detection

**Integration**: Signal when price enters demand zone

---

### Task 3.2: Supply Zone Detection
**File**: `v4_market_adapter.js`

**Description**: Identify institutional supply zones (origin of strong downward moves).

**Implementation**:
- Find large bearish candles with volume spike
- Look for base/consolidation before the move
- Define zone as the range of the base candles
- Mark zone strength by move size and subsequent retests

**Code Structure**:
```javascript
function detectSupplyZones(candles, options) {
  const minBodyATR = options.minSupplyBodyATR ?? 1.5;
  const minVolumeRatio = options.minSupplyVolumeRatio ?? 1.5;
  const baseLookback = options.supplyBaseLookback ?? 5;

  // Returns array of {high, low, originIndex, strength, retests}
}
```

**Toggle Control**: Enable/disable supply zone detection

**Integration**: Signal when price enters supply zone

---

### Task 3.3: Zone Retest Logic
**File**: `v4_market_adapter.js`

**Description**: Detect when price retests previously identified supply/demand zones.

**Implementation**:
- Track active zones (not yet invalidated)
- Detect when price enters zone range
- Mark retest with reaction (bounce or break)
- Invalidate zones after break with confirmation

**Code Structure**:
```javascript
function detectZoneRetests(candles, zones, options) {
  const invalidateCandles = options.zoneInvalidateCandles ?? 3;

  // Returns array of {index, zoneType, zoneHigh, zoneLow, reaction: 'bounce'|'break'}
}
```

**Toggle Control**: Enable/disable zone retest detection

**Integration**: Retest reaction influences score (bounce = continuation, break = reversal)

---

## Phase 4: Premium & Discount Zones (Priority: MEDIUM)

### Task 4.1: Fair Value Gap (FVG) Detection
**File**: `v4_market_adapter.js`

**Description**: Identify imbalances where price moved too quickly (fair value gaps).

**Implementation**:
- Detect 3-candle patterns where candle 2's high < candle 1's low (bullish FVG)
- Or candle 2's low > candle 1's high (bearish FVG)
- Track unfilled gaps
- Mark gap fill when price enters the gap

**Code Structure**:
```javascript
function detectFVG(candles, options) {
  const minGapATR = options.minFVGATR ?? 0.3; // minimum gap size

  // Returns array of {index, type: 'bullish'|'bearish', high, low, filledIndex}
}
```

**Toggle Control**: Enable/disable FVG detection

**Integration**: FVG acts as magnet (fill target) or support/resistance

---

### Task 4.2: Premium Zone Detection
**File**: `v4_market_adapter.js`

**Description**: Identify overvalued price zones (above recent range, near resistance).

**Implementation**:
- Calculate recent range (e.g., last 50 candles)
- Premium = upper 20-30% of range
- Combine with resistance levels
- Mark when price is in premium zone

**Code Structure**:
```javascript
function detectPremiumZones(candles, options) {
  const rangeLookback = options.premiumRangeLookback ?? 50;
  const premiumThreshold = options.premiumThreshold ?? 0.7; // top 30%

  // Returns array of {index, zoneHigh, zoneLow, inPremium}
}
```

**Toggle Control**: Enable/disable premium zone detection

**Integration**: Being in premium zone adds bearish bias

---

### Task 4.3: Discount Zone Detection
**File**: `v4_market_adapter.js`

**Description**: Identify undervalued price zones (below recent range, near support).

**Implementation**:
- Calculate recent range
- Discount = lower 20-30% of range
- Combine with support levels
- Mark when price is in discount zone

**Code Structure**:
```javascript
function detectDiscountZones(candles, options) {
  const rangeLookback = options.discountRangeLookback ?? 50;
  const discountThreshold = options.discountThreshold ?? 0.3; // bottom 30%

  // Returns array of {index, zoneHigh, zoneLow, inDiscount}
}
```

**Toggle Control**: Enable/disable discount zone detection

**Integration**: Being in discount zone adds bullish bias

---

## Phase 5: Trend Break Detection (Priority: MEDIUM)

### Task 5.1: Trend Line Detection
**File**: `v4_market_adapter.js`

**Description**: Automatically draw and detect trend line breaks.

**Implementation**:
- Find at least 2 swing lows for bullish trend line
- Find at least 2 swing highs for bearish trend line
- Calculate trend line equation
- Detect when price closes beyond trend line
- Allow tolerance for line touch

**Code Structure**:
```javascript
function detectTrendLines(candles, swingPoints, options) {
  const minSwingsForLine = options.minSwingsForLine ?? 2;
  const lineTolerance = options.trendLineTolerance ?? 0.002;

  // Returns array of {type: 'bullish'|'bearish', startPrice, endPrice, slope, breakIndex}
}
```

**Toggle Control**: Enable/disable trend line detection

**Integration**: Trend line break signals potential reversal

---

### Task 5.2: Moving Average Trend Break
**File**: `v4_market_adapter.js`

**Description**: Detect when price crosses EMAs (already partially implemented, enhance).

**Implementation**:
- Track EMA20 and EMA50 crossovers
- Track price crossing above/below EMAs
- Confirm with candle close
- Rate break strength by distance from EMA

**Code Structure**:
```javascript
function detectEMABreaks(candles, options) {
  const confirmCandles = options.emaBreakConfirm ?? 1;

  // Returns array of {index, type: 'bullish'|'bearish', emaPeriod, strength}
}
```

**Toggle Control**: Enable/disable EMA break detection

**Integration**: Already part of trendField, can enhance

---

## Phase 6: UI Integration (Priority: HIGH)

### Task 6.1: Structure Toggle Controls
**File**: `strategyLab.html`

**Description**: Add toggle buttons for each structure type in the UI.

**Implementation**:
- Add "Structures" panel in the dashboard
- Create toggle switches for:
  - Swing Points
  - BOS
  - CHoCH
  - Support/Resistance
  - Supply/Demand Zones
  - Premium/Discount Zones
  - FVG
  - Trend Lines
- Save toggle state to localStorage
- Send toggle state to backend on change

**UI Layout**:
```html
<div class="structures-panel">
  <div class="panel-header">Market Structures</div>
  <div class="structure-toggles">
    <label><input type="checkbox" id="toggle-swing"> Swing Points</label>
    <label><input type="checkbox" id="toggle-bos"> BOS</label>
    <label><input type="checkbox" id="toggle-choch"> CHoCH</label>
    <label><input type="checkbox" id="toggle-sr"> Support/Resistance</label>
    <label><input type="checkbox" id="toggle-sd"> Supply/Demand</label>
    <label><input type="checkbox" id="toggle-pd"> Premium/Discount</label>
    <label><input type="checkbox" id="toggle-fvg"> FVG</label>
    <label><input type="checkbox" id="toggle-trend"> Trend Lines</label>
  </div>
</div>
```

**Toggle State Management**:
```javascript
const structureToggles = {
  swing: true,
  bos: true,
  choch: true,
  sr: true,
  sd: false,
  pd: false,
  fvg: false,
  trend: true
};
```

---

### Task 6.2: Structure Visualization
**File**: `strategyLab.html`

**Description**: Visualize detected structures on the chart.

**Implementation**:
- Draw swing highs/lows as markers
- Draw BOS/CHoCH as special markers with labels
- Draw support/resistance as horizontal lines
- Draw supply/demand zones as shaded rectangles
- Draw FVG as shaded rectangles
- Draw trend lines as diagonal lines
- Use different colors for bullish/bearish structures
- Hover tooltips showing structure details

**Visualization API**:
```javascript
function drawStructures(ctx, structures, canvas) {
  // Render all enabled structures
}
```

---

### Task 6.3: Structure Signal Integration
**File**: `strategy_lab_manager.js`

**Description**: Integrate structure signals into V4 score calculation.

**Implementation**:
- Pass enabled structures from UI to adapter
- Adapter only calculates enabled structures
- Update score weights based on enabled structures
- Normalize score when some structures disabled

**Code Structure**:
```javascript
computeV4Features(candles, index, options) {
  const enabledStructures = options.enabledStructures ?? {};

  let structureScore = 0;
  let structureWeight = 0;

  if (enabledStructures.bos) {
    structureScore += bosSignal * 0.15;
    structureWeight += 0.15;
  }

  if (enabledStructures.choch) {
    structureScore += chochSignal * 0.20;
    structureWeight += 0.20;
  }

  // Normalize by total weight
  const normalizedStructureScore = structureWeight > 0
    ? structureScore / structureWeight
    : 0;
}
```

---

## Phase 7: Configuration & Parameters (Priority: MEDIUM)

### Task 7.1: Structure Parameters
**File**: `v4_market_adapter.js`

**Description**: Add configurable parameters for all structure types.

**Implementation**:
- Define default parameters for each structure detector
- Allow override via options object
- Document parameter ranges and effects

**Parameter Object**:
```javascript
const defaultStructureParams = {
  swingSensitivity: 5,
  minSwingATR: 0.5,
  bosConfirmCandles: 1,
  minSwingsForTrend: 3,
  supportTolerance: 0.005,
  minSupportTouches: 2,
  resistanceTolerance: 0.005,
  minResistanceTouches: 2,
  emaTolerance: 0.002,
  bounceCandles: 3,
  minDemandBodyATR: 1.5,
  minDemandVolumeRatio: 1.5,
  demandBaseLookback: 5,
  minSupplyBodyATR: 1.5,
  minSupplyVolumeRatio: 1.5,
  supplyBaseLookback: 5,
  zoneInvalidateCandles: 3,
  minFVGATR: 0.3,
  premiumRangeLookback: 50,
  premiumThreshold: 0.7,
  discountRangeLookback: 50,
  discountThreshold: 0.3,
  minSwingsForLine: 2,
  trendLineTolerance: 0.002,
  emaBreakConfirm: 1
};
```

---

### Task 7.2: UI Parameter Controls
**File**: `strategyLab.html`

**Description**: Add UI controls for structure parameters.

**Implementation**:
- Add "Parameters" panel with sliders/inputs
- Group parameters by structure type
- Save parameters to localStorage
- Send parameters to backend on change

**UI Layout**:
```html
<div class="params-panel">
  <div class="panel-header">Structure Parameters</div>
  <div class="param-group">
    <h3>Swing Detection</h3>
    <label>Sensitivity: <input type="range" id="param-swing-sens" min="3" max="10"></label>
    <label>Min ATR: <input type="range" id="param-swing-atr" min="0.1" max="2.0" step="0.1"></label>
  </div>
  <!-- More parameter groups -->
</div>
```

---

## Phase 8: Testing & Validation (Priority: HIGH)

### Task 8.1: Unit Tests
**File**: `v4_structure_tests.js` (new file)

**Description**: Create unit tests for each structure detector.

**Implementation**:
- Test swing detection with known patterns
- Test BOS/CHoCH logic
- Test support/resistance clustering
- Test zone detection
- Verify no look-ahead bias

**Test Structure**:
```javascript
function testSwingDetection() {
  const testCandles = generateTestPattern();
  const swings = detectSwingPoints(testCandles);
  assert(swings.length === expectedCount);
  assert(swings[0].type === 'high');
}

// More tests...
```

---

### Task 8.2: Backtest Validation
**File**: `strategy_lab_manager.js`

**Description**: Backtest V4 with different structure combinations.

**Implementation**:
- Run backtests with each structure individually
- Run backtests with combinations
- Compare win rates, Sharpe ratios
- Identify which structures add value

**Validation Matrix**:
```
Structures ON  | Win Rate | Sharpe | Max DD
-------------------------------------------
BOS only       |    ?     |   ?    |   ?
CHoCH only     |    ?     |   ?    |   ?
SR only        |    ?     |   ?    |   ?
BOS + CHoCH    |    ?     |   ?    |   ?
All enabled    |    ?     |   ?    |   ?
```

---

### Task 8.3: Performance Optimization
**File**: `v4_market_adapter.js`

**Description**: Optimize structure calculation for performance.

**Implementation**:
- Cache swing points (don't recalculate every candle)
- Use efficient data structures for zone lookups
- Limit lookback windows where possible
- Profile and optimize hot paths

---

## Implementation Status

### ✅ Phase 1: Foundation & Core Structures (COMPLETED)
- [x] Task 1.1: Swing High/Low Detection - `market_structure.js`
- [x] Task 1.2: BOS Detection - `market_structure.js`
- [x] Task 1.3: CHoCH Detection - `market_structure.js`
- [x] Testing: `market_structure_test.js` - All tests passing
- [x] V4 Integration: `v4_market_adapter.js` - Integrated with toggle support
- [x] Task 6.1: UI Toggle Controls - SWING, BOS, CHoCH toggles added
- [x] Task 6.2: Structure Visualization - **IMPLEMENTED** (draws markers on chart)
- [x] Task 6.3: Structure Signal Integration - **IMPLEMENTED** (backend config generation)
- [x] API Endpoint: `/api/lab/structures` - Returns structure data for visualization

**Notes**:
- Universal module created (`market_structure.js`) that can be used by all strategies
- V4 adapter updated to support optional structure detection
- Structure signals are weighted: CHoCH (60%) + BOS (40%) in structure score
- Toggle via `options.enableStructures` and `options.enabledStructures`
- **Visualization**: Swing points (triangles), BOS (circles with labels), CHoCH (larger circles with borders)
- **Backend Integration**: Config generation now includes structure permutations (NO_STRUCT, ALL_STRUCT, BOS_ONLY, CHOCH_ONLY)
- **Database Schema**: Added enableStructures, enabledStructures, structureLookback columns

### ✅ Phase 2: Support & Resistance Zones (COMPLETED)
- [x] Task 2.1: Support Level Detection - `market_structure.js`
- [x] Task 2.2: Resistance Level Detection - `market_structure.js`
- [x] Task 2.3: Dynamic S/R (EMA-based) - `market_structure.js`
- [x] Testing: `market_structure_test.js` - All tests passing (7/7)
- [x] Task 6.1: UI Toggle Controls - S/R, DYN SR toggles added
- [ ] Task 6.2: Structure Visualization - PENDING

**Notes**:
- Support/Resistance levels clustered from swing points with configurable tolerance
- Strength calculation based on touch count and recency
- Dynamic S/R detects EMA bounces with confirmation
- All detectors have toggle support

## Implementation Order (Recommended)

### Sprint 1 (Week 1) - ✅ COMPLETED
1. ✅ Task 1.1: Swing High/Low Detection
2. ✅ Task 1.2: BOS Detection
3. ✅ Task 1.3: CHoCH Detection
4. ✅ Task 8.1: Unit Tests for swing/BOS/CHoCH
5. ✅ V4 Integration with structure signals

### Sprint 2 (Week 2)
1. Task 1.3: CHoCH Detection
2. Task 2.1: Support Detection
3. Task 2.2: Resistance Detection
4. Task 6.1: Toggle Controls (CHoCH, SR)
5. Task 6.2: Basic Visualization (markers, lines)

### Sprint 3 (Week 3)
1. Task 2.3: Dynamic S/R
2. Task 3.1: Demand Zones
3. Task 3.2: Supply Zones
4. Task 6.1: Toggle Controls (Dynamic SR, SD)
5. Task 6.2: Zone Visualization

### Sprint 4 (Week 4)
1. Task 3.3: Zone Retest Logic
2. Task 4.1: FVG Detection
3. Task 4.2: Premium Zones
4. Task 4.3: Discount Zones
5. Task 6.1: Toggle Controls (FVG, PD)
6. Task 6.2: FVG/PD Visualization

### Sprint 5 (Week 5)
1. Task 5.1: Trend Line Detection
2. Task 5.2: EMA Break Enhancement
3. Task 6.1: Toggle Controls (Trend)
4. Task 6.2: Trend Line Visualization
5. Task 6.3: Signal Integration

### Sprint 6 (Week 6)
1. Task 7.1: Structure Parameters
2. Task 7.2: UI Parameter Controls
3. Task 8.2: Backtest Validation
4. Task 8.3: Performance Optimization

---

## Success Criteria

- [ ] All 8 structure types implemented and tested
- [ ] Toggle controls working for all structures
- [ ] Visualization rendering all structures correctly
- [ ] Backtests show improvement over baseline V4
- [ ] Performance acceptable (no significant slowdown)
- [ ] Parameters documented and tunable via UI
- [ ] Unit tests passing for all detectors
- [ ] No look-ahead bias in any detector

---

## Notes & Considerations

1. **Look-ahead bias**: Ensure structure detection only uses historical data up to current candle
2. **Repainting**: Swing points may shift as new candles form - handle this carefully
3. **Parameter sensitivity**: Structure detectors can be very sensitive to parameters - need good defaults
4. **Computation cost**: Some detectors (zones, trend lines) are expensive - consider caching
5. **Signal overload**: Too many structures may create conflicting signals - need weighting/prioritization
6. **Market regime**: Different structures work in trending vs ranging markets - consider regime detection

---

## Next Steps

Ready to begin Phase 1? Start with Task 1.1 (Swing High/Low Detection) as it's the foundation for most other structures.
