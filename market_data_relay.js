'use strict';

const ALLOWED_TIMEFRAMES = new Set([
  '1m', '3m', '5m', '15m', '30m',
  '1h', '2h', '4h', '6h', '8h', '12h',
  '1d', '3d', '1w', '1M',
]);

const MAX_SUBSCRIPTIONS_PER_CLIENT = 10;

function isLoopbackAddress(address) {
  if (!address) return false;

  return (
    address === '127.0.0.1' ||
    address === '::1' ||
    address === '::ffff:127.0.0.1'
  );
}

function isValidSymbol(symbol) {
  return (
    typeof symbol === 'string' &&
    /^[A-Z0-9]{4,25}$/.test(symbol)
  );
}

function subscriptionKey(symbol, timeframe) {
  return `${symbol}__${timeframe}`;
}

/**
 * Relays closed candles from the main process's existing klineHub.
 *
 * Usage in trader_engine_manager.js:
 *   const { attachMarketDataRelay } = require('./market_data_relay');
 *   attachMarketDataRelay({ wss, klineHub });
 *
 * The WebSocket server is expected to be the main trader server's
 * existing WebSocket.Server instance, not a second server.
 */
function attachMarketDataRelay({
  wss,
  klineHub,
  logger = console,
}) {
  if (!wss || typeof wss.on !== 'function') {
    throw new Error('market relay requires the existing WebSocket server');
  }

  if (
    !klineHub ||
    typeof klineHub.subscribe !== 'function' ||
    typeof klineHub.unsubscribe !== 'function'
  ) {
    throw new Error('market relay requires the existing klineHub');
  }

  // One upstream klineHub listener per symbol/timeframe.
  const streams = new Map();

  // Each client remembers its own subscriptions.
  const clientSubscriptions = new WeakMap();

  function sendJson(client, payload) {
    if (!client || client.readyState !== 1) return false;

    try {
      client.send(JSON.stringify(payload));
      return true;
    } catch (error) {
      logger.warn(
        '[Market Relay] Client send failed:',
        error.message
      );

      return false;
    }
  }

  function getClientSubscriptions(client) {
    let subscriptions = clientSubscriptions.get(client);

    if (!subscriptions) {
      subscriptions = new Set();
      clientSubscriptions.set(client, subscriptions);
    }

    return subscriptions;
  }

  function createStream(symbol, timeframe) {
    const key = subscriptionKey(symbol, timeframe);

    const stream = {
      key,
      symbol,
      timeframe,
      clients: new Set(),
      listener: null,
    };

    stream.listener = (candle) => {
      if (!candle) return;

      const payload = {
        type: 'market_candle',
        symbol,
        timeframe,
        candle: {
          ...candle,
          t: candle.t instanceof Date
            ? candle.t.toISOString()
            : candle.t,
          isLive: true,
        },
        source: 'shared_kline_hub',
      };

      for (const client of [...stream.clients]) {
        if (client.readyState !== 1) {
          stream.clients.delete(client);
          continue;
        }

        sendJson(client, payload);
      }

      if (stream.clients.size === 0) {
        removeStream(key);
      }
    };

    streams.set(key, stream);

    try {
      klineHub.subscribe(
        symbol,
        timeframe,
        stream.listener
      );
    } catch (error) {
      streams.delete(key);

      logger.error(
        `[Market Relay] Could not subscribe ${symbol} ${timeframe}:`,
        error.message
      );

      throw error;
    }

    logger.log(
      `[Market Relay] Shared stream active: ${symbol} ${timeframe}`
    );

    return stream;
  }

  function removeStream(key) {
    const stream = streams.get(key);
    if (!stream) return;

    streams.delete(key);

    try {
      klineHub.unsubscribe(
        stream.symbol,
        stream.timeframe,
        stream.listener
      );
    } catch (error) {
      logger.warn(
        '[Market Relay] Unsubscribe failed:',
        error.message
      );
    }

    logger.log(
      `[Market Relay] Shared stream stopped: ${stream.symbol} ${stream.timeframe}`
    );
  }

  function subscribeClient(client, symbol, timeframe) {
    if (!isValidSymbol(symbol)) {
      sendJson(client, {
        type: 'market_error',
        error: 'Invalid market symbol',
      });
      return;
    }

    if (!ALLOWED_TIMEFRAMES.has(timeframe)) {
      sendJson(client, {
        type: 'market_error',
        error: 'Unsupported timeframe',
      });
      return;
    }

    const clientSubs = getClientSubscriptions(client);
    const key = subscriptionKey(symbol, timeframe);

    if (clientSubs.has(key)) {
      sendJson(client, {
        type: 'market_subscribed',
        symbol,
        timeframe,
        alreadySubscribed: true,
      });
      return;
    }

    if (
      clientSubs.size >= MAX_SUBSCRIPTIONS_PER_CLIENT
    ) {
      sendJson(client, {
        type: 'market_error',
        error: `Subscription limit is ${MAX_SUBSCRIPTIONS_PER_CLIENT}`,
      });
      return;
    }

    let stream = streams.get(key);

    try {
      if (!stream) {
        stream = createStream(symbol, timeframe);
      }

      stream.clients.add(client);
      clientSubs.add(key);

      sendJson(client, {
        type: 'market_subscribed',
        symbol,
        timeframe,
        source: 'shared_kline_hub',
      });
    } catch (error) {
      sendJson(client, {
        type: 'market_error',
        symbol,
        timeframe,
        error: error.message,
      });
    }
  }

  function unsubscribeClient(client, symbol, timeframe) {
    const key = subscriptionKey(symbol, timeframe);
    const clientSubs = getClientSubscriptions(client);

    if (!clientSubs.has(key)) return;

    clientSubs.delete(key);

    const stream = streams.get(key);

    if (stream) {
      stream.clients.delete(client);

      if (stream.clients.size === 0) {
        removeStream(key);
      }
    }

    sendJson(client, {
      type: 'market_unsubscribed',
      symbol,
      timeframe,
    });
  }

  function cleanupClient(client) {
    const clientSubs = clientSubscriptions.get(client);

    if (!clientSubs) return;

    for (const key of [...clientSubs]) {
      const stream = streams.get(key);

      if (stream) {
        stream.clients.delete(client);

        if (stream.clients.size === 0) {
          removeStream(key);
        }
      }
    }

    clientSubs.clear();
    clientSubscriptions.delete(client);
  }

  function handleMessage(client, raw) {
    let message;

    try {
      message = JSON.parse(
        Buffer.isBuffer(raw) ? raw.toString('utf8') : String(raw)
      );
    } catch {
      sendJson(client, {
        type: 'market_error',
        error: 'Invalid JSON message',
      });
      return;
    }

    if (!message || typeof message.type !== 'string') {
      sendJson(client, {
        type: 'market_error',
        error: 'Message type is required',
      });
      return;
    }

    if (
      message.type === 'market_subscribe' ||
      message.type === 'market_unsubscribe'
    ) {
      const symbol = String(message.symbol || '').toUpperCase();
      const timeframe = String(message.timeframe || '');

      if (message.type === 'market_subscribe') {
        subscribeClient(client, symbol, timeframe);
      } else {
        unsubscribeClient(client, symbol, timeframe);
      }

      return;
    }

    // The relay deliberately does not expose arbitrary trading
    // commands through this channel.
    sendJson(client, {
      type: 'market_error',
      error: 'Unsupported relay message type',
    });
  }

  function handleConnection(client, request) {
    const remoteAddress =
      request?.socket?.remoteAddress ||
      client?._socket?.remoteAddress;

    if (!isLoopbackAddress(remoteAddress)) {
      logger.warn(
        '[Market Relay] Rejected non-loopback client:',
        remoteAddress || 'unknown'
      );

      try {
        client.close(1008, 'Local relay connections only');
      } catch {
        client.terminate?.();
      }

      return;
    }

    getClientSubscriptions(client);

    client.on('message', (raw) => {
      handleMessage(client, raw);
    });

    client.on('close', () => {
      cleanupClient(client);
    });

    client.on('error', (error) => {
      logger.warn(
        '[Market Relay] Client WebSocket error:',
        error.message
      );

      cleanupClient(client);
    });

    sendJson(client, {
      type: 'market_relay_ready',
      source: 'shared_kline_hub',
    });
  }

  wss.on('connection', handleConnection);

  logger.log('[Market Relay] Attached to the existing trader WebSocket');

  return {
    getStatus() {
      return {
        streams: [...streams.values()].map((stream) => ({
          symbol: stream.symbol,
          timeframe: stream.timeframe,
          clients: stream.clients.size,
        })),
        streamCount: streams.size,
      };
    },

    close() {
      wss.off('connection', handleConnection);

      for (const key of [...streams.keys()]) {
        removeStream(key);
      }
    },
  };
}

module.exports = {
  attachMarketDataRelay,
};