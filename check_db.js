const sqlite3 = require('sqlite3').verbose();

const db = new sqlite3.Database('./trading.db', (err) => {
  if (err) {
    console.error('Database error:', err);
    process.exit(1);
  }

  db.all('SELECT DISTINCT timeframe FROM candles_v2', (err, rows) => {
    if (err) {
      console.error('Error:', err);
    } else {
      console.log('Timeframes:', rows.map(r => r.timeframe));
    }

    db.all('SELECT DISTINCT symbol FROM candles_v2', (err, rows) => {
      if (err) {
        console.error('Error:', err);
      } else {
        console.log('Symbols:', rows.map(r => r.symbol));
      }

      db.all('SELECT symbol, timeframe, MIN(openTime) as earliest, MAX(openTime) as latest, COUNT(*) as count FROM candles_v2 GROUP BY symbol, timeframe', (err, rows) => {
        if (err) {
          console.error('Error:', err);
        } else {
          console.log('\nData summary:');
          rows.forEach(r => {
            const earliest = new Date(r.earliest);
            const latest = new Date(r.latest);
            const days = Math.round((latest - earliest) / (1000 * 60 * 60 * 24));
            console.log(`${r.symbol} ${r.timeframe}: ${r.count} candles, ${earliest.toISOString().split('T')[0]} to ${latest.toISOString().split('T')[0]} (${days} days)`);
          });
        }
        db.close();
      });
    });
  });
});
