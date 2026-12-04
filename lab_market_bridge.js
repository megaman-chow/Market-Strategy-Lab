'use strict';

const WebSocket = require('ws');

const TRADER_WS_URL =
  process.env.TRADER_WS_URL ||
  `ws://127.0.0.1:${process.env.TRADER_PORT || process.env.PORT || '3000'}`;

const RECONNECT_DELAY_MS = 2000;
const CONNECT_TIMEOUT_MS = 8000;

function subscriptionKey(symbol, timeframe) {
  return `${symbol}__${timeframe}`;
}

class LabMarketBridge {
  constructor(options = {}) {
    this.url = options.url || TRADER_WS_URL;

    this.WebSocketImpl = options.WebSocketImpl || WebSocket;

    this.reconnectDelayMs =
      options.reconnectDelayMs || RECONNECT_DELAY_MS;

    this.connectTimeoutMs =
      options.connectTimeoutMs || CONNECT_TIMEOUT_MS;

    this.socket = null;
    this.connectionPromise = null;

    this.connected = false;
    this.closedManually = false;
    this.reconnectTimer = null;

    // key -> { symbol, timeframe, listeners:Set<Function> }
    this.subscriptions = new Map();

    this.lastError = null;
    this.connectedAt = null;
    this.lastMessageAt = null;
  }

  // ----------------------------------------------------------
  // CONNECTION
  // ----------------------------------------------------------

  connect() {
    if (
      this.socket &&
      this.socket.readyState === this.WebSocketImpl.OPEN
    ) {
      return Promise.resolve(this.socket);
    }

    if (this.connectionPromise) {
      return this.connectionPromise;
    }

    this.closedManually = false;

    this.connectionPromise = new Promise((resolve, reject) => {
      let settled = false;

      const settleResolve = (socket) => {
        if (settled) return;

        settled = true;
        clearTimeout(timeout);
        resolve(socket);
      };

      const settleReject = (error) => {
        if (settled) return;

        settled = true;
        clearTimeout(timeout);
        reject(error);
      };

      const timeout = setTimeout(() => {
        try {
          this.socket?.terminate();
        } catch {
          // Ignore termination errors.
        }

        settleReject(
          new Error(`Trader WebSocket connection timed out: ${this.url}`)
        );
      }, this.connectTimeoutMs);

      timeout.unref?.();

      let socket;

      try {
        socket = new this.WebSocketImpl(this.url);
      } catch (error) {
        clearTimeout(timeout);

        this.connectionPromise = null;
        this.lastError = error.message;

        reject(error);
        return;
      }

      this.socket = socket;

      socket.on('open', () => {
        this.connected = true;
        this.connectedAt = Date.now();
        this.lastError = null;

        this.sendAllSubscriptions();

        console.log('[Lab Bridge] Connected to trader market relay');

        settleResolve(socket);
      });

      socket.on('message', (raw) => {
        this.handleMessage(raw);
      });

      socket.on('error', (error) => {
        this.lastError = error.message;

        // Only fail connect() if the connection did not open yet.
        settleReject(error);
      });

      socket.on('close', () => {
        this.connected = false;

        if (this.socket === socket) {
          this.socket = null;
        }

        this.connectionPromise = null;

        if (!this.closedManually && this.subscriptions.size > 0) {
          this.scheduleReconnect();
        }
      });
    });

    // Clear a failed attempt so callers can retry immediately.
    this.connectionPromise = this.connectionPromise.catch((error) => {
      this.connected = false;
      this.lastError = error.message;
      this.connectionPromise = null;

      if (!this.closedManually && this.subscriptions.size > 0) {
        this.scheduleReconnect();
      }

      throw error;
    });

    return this.connectionPromise;
  }

  scheduleReconnect() {
    if (this.closedManually) return;
    if (this.reconnectTimer) return;

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;

      if (this.closedManually || this.subscriptions.size === 0) {
        return;
      }

      this.connect().catch((error) => {
        this.lastError = error.message;
      });
    }, this.reconnectDelayMs);

    this.reconnectTimer.unref?.();
  }

  // ----------------------------------------------------------
  // SUBSCRIPTIONS
  // ----------------------------------------------------------

  subscribe(symbol, timeframe, listener) {
    if (typeof listener !== 'function') {
      throw new TypeError('Market bridge listener must be a function');
    }

    symbol = String(symbol || '').toUpperCase();
    timeframe = String(timeframe || '');

    if (!/^[A-Z0-9]{4,25}$/.test(symbol)) {
      throw new Error('Invalid market symbol');
    }

    if (!/^[0-9]+[mhdwM]$/.test(timeframe)) {
      throw new Error('Invalid timeframe');
    }

    const key = subscriptionKey(symbol, timeframe);

    let entry = this.subscriptions.get(key);

    if (!entry) {
      entry = {
        symbol,
        timeframe,
        listeners: new Set(),
        sent: false,
      };

      this.subscriptions.set(key, entry);
    }

    entry.listeners.add(listener);

    this.connect()
      .then(() => {
        this.sendSubscribe(entry);
      })
      .catch((error) => {
        this.lastError = error.message;

        console.error(
          `[Lab Bridge] Subscribe failed for ${symbol} ${timeframe}:`,
          error.message
        );
      });

    let active = true;

    return () => {
      if (!active) return;
      active = false;

      entry.listeners.delete(listener);

      if (entry.listeners.size > 0) {
        return;
      }

      this.subscriptions.delete(key);

      this.send({
        type: 'market_unsubscribe',
        symbol,
        timeframe,
      });

      entry.sent = false;

      if (this.subscriptions.size === 0) {
        this.clearReconnectTimer();
      }
    };
  }

  sendSubscribe(entry) {
    if (!entry || entry.listeners.size === 0) return;

    const sent = this.send({
      type: 'market_subscribe',
      symbol: entry.symbol,
      timeframe: entry.timeframe,
    });

    entry.sent = sent;
  }

  sendAllSubscriptions() {
    for (const entry of this.subscriptions.values()) {
      entry.sent = false;
      this.sendSubscribe(entry);
    }
  }

  // ----------------------------------------------------------
  // MESSAGES
  // ----------------------------------------------------------

  send(payload) {
    if (
      !this.socket ||
      this.socket.readyState !== this.WebSocketImpl.OPEN
    ) {
      return false;
    }

    try {
      this.socket.send(JSON.stringify(payload));
      return true;
    } catch (error) {
      this.lastError = error.message;
      return false;
    }
  }

  handleMessage(raw) {
    let message;

    try {
      message = JSON.parse(
        Buffer.isBuffer(raw) ? raw.toString('utf8') : String(raw)
      );
    } catch {
      this.lastError = 'Received invalid JSON from trader relay';
      return;
    }

    this.lastMessageAt = Date.now();

    if (message.type === 'market_relay_ready') {
      this.sendAllSubscriptions();
      return;
    }

    if (message.type === 'market_error') {
      this.lastError = message.error || 'Market relay error';

      console.warn('[Lab Bridge]', this.lastError);
      return;
    }

    if (message.type !== 'market_candle') {
      return;
    }

    const key = subscriptionKey(
      String(message.symbol || '').toUpperCase(),
      String(message.timeframe || '')
    );

    const entry = this.subscriptions.get(key);

    if (!entry) return;

    const candle = message.candle;

    if (!candle) return;

    // Normalize the wire timestamp while preserving the rest
    // of the original candle fields.
    let openTime = Number(candle.openTime);

    if (!Number.isFinite(openTime)) {
      openTime = candle.t
        ? Date.parse(candle.t)
        : NaN;
    }

    if (!Number.isFinite(openTime)) {
      this.lastError = 'Received candle with invalid openTime';
      return;
    }

    const normalized = {
      ...candle,
      t: new Date(openTime),
      openTime,
      closeTime: Number(candle.closeTime),
      open: Number(candle.open),
      high: Number(candle.high),
      low: Number(candle.low),
      close: Number(candle.close),
      volume: Number(candle.volume),
      isLive: true,
    };

    for (const listener of [...entry.listeners]) {
      try {
        listener(normalized);
      } catch (error) {
        console.error(
          '[Lab Bridge] Candle listener failed:',
          error.message
        );
      }
    }
  }

  // ----------------------------------------------------------
  // STATUS / SHUTDOWN
  // ----------------------------------------------------------

  getStatus() {
    return {
      url: this.url,
      connected: this.connected,
      closedManually: this.closedManually,
      subscriptionCount: this.subscriptions.size,
      subscriptions: [...this.subscriptions.values()].map((entry) => ({
        symbol: entry.symbol,
        timeframe: entry.timeframe,
        listenerCount: entry.listeners.size,
        active: entry.sent,
      })),
      connectedAt: this.connectedAt,
      lastMessageAt: this.lastMessageAt,
      lastError: this.lastError,
    };
  }

  clearReconnectTimer() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  close() {
    this.closedManually = true;

    this.clearReconnectTimer();

    this.subscriptions.clear();

    const socket = this.socket;

    this.socket = null;
    this.connected = false;
    this.connectionPromise = null;

    if (socket) {
      try {
        socket.close();
      } catch {
        try {
          socket.terminate();
        } catch {
          // Ignore shutdown errors.
        }
      }
    }
  }
}

module.exports = {
  LabMarketBridge,
};