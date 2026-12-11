/**
 * One WebSocket per browser tab to /api/live (see backend/app/routers/live.py).
 *
 * - The access token is sent as the first message, never in the URL.
 * - Reconnects automatically with backoff (1s, 2s, 4s … max 30s), immediately when the browser
 *   comes back online, and after a missed heartbeat (a dead connection that never closed).
 * - A tab watches one article at a time; the most recent subscriber wins (the edit page opened
 *   from the article page, for example) and the previous one resumes when it unsubscribes.
 *
 * Workspace subscribers (subscribeWorkspace) keep the socket open app-wide and receive
 * {"type": "workspace.changed", scope: "articles" | "collections", id, action, by} for any change.
 *
 * The socket only announces that something changed. Page content is always re-read from the API,
 * so nothing is stored in the browser.
 */
import apiClient, { tokenStorage } from '../api/axiosClient';
import { authService } from '../services/authService';

const PING_EVERY_MS = 25000;
const PONG_TIMEOUT_MS = 10000;
const IDLE_CLOSE_MS = 15000;
const MAX_BACKOFF_MS = 30000;
const CLOSE_AUTH = 4401;

function liveUrl() {
  const base = (apiClient.defaults.baseURL || '/api').replace(/\/$/, '');
  const url = new URL(`${base}/live`, window.location.href);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  return url.toString();
}

class LiveClient {
  constructor() {
    this.ws = null;
    this.status = 'idle'; // idle | connecting | live | reconnecting | offline | signed-out
    this.subs = []; // [{ id, articleId, mode, handler }]
    this.workspaceSubs = new Set(); // handlers for workspace.changed
    this.statusListeners = new Set();
    this.retry = 0;
    this.nextId = 1;
    this.timers = {};
    window.addEventListener('online', () => this.handleOnline());
    window.addEventListener('offline', () => this.ws && this.setStatus('offline'));
  }

  get wanted() {
    return this.subs.length > 0 || this.workspaceSubs.size > 0;
  }

  handleOnline() {
    if (!this.wanted) return;
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      // The socket may have survived the blip: show it as live and prove it with a heartbeat
      // (a missing pong closes it, which triggers a normal reconnect).
      this.setStatus('live');
      this.checkAlive();
      this.sendWatch();
    } else {
      this.retry = 0;
      this.connectNow();
    }
  }

  checkAlive() {
    this.send({ type: 'ping' });
    clearTimeout(this.timers.pong);
    this.timers.pong = setTimeout(() => this.forceReconnect(), PONG_TIMEOUT_MS);
  }

  /** A dead socket can take minutes to fire onclose; stop waiting and reconnect now. */
  forceReconnect() {
    const ws = this.ws;
    if (!ws) return;
    ws.onclose = null;
    ws.onmessage = null;
    try {
      ws.close();
    } catch {
      /* already closed */
    }
    this.handleClose(ws, { code: 1006 });
  }

  // ------------------------------------------------------------------ public API
  subscribe(articleId, mode, handler) {
    const sub = { id: this.nextId++, articleId: Number(articleId), mode, handler };
    this.subs.push(sub);
    clearTimeout(this.timers.idle);
    if (this.ws && this.ws.readyState === WebSocket.OPEN && this.status === 'live') this.sendWatch();
    else if (!this.ws) this.connectNow();
    return () => this.unsubscribe(sub.id);
  }

  /** Receive every workspace.changed message while subscribed; keeps the connection open. */
  subscribeWorkspace(handler) {
    this.workspaceSubs.add(handler);
    clearTimeout(this.timers.idle);
    if (!this.ws) this.connectNow();
    return () => {
      this.workspaceSubs.delete(handler);
      this.scheduleIdleClose();
    };
  }

  scheduleIdleClose() {
    if (this.wanted) return;
    // Keep the socket briefly so moving between pages doesn't reconnect every time.
    clearTimeout(this.timers.idle);
    this.timers.idle = setTimeout(() => !this.wanted && this.shutdown(), IDLE_CLOSE_MS);
  }

  onStatus(listener) {
    this.statusListeners.add(listener);
    listener(this.status);
    return () => this.statusListeners.delete(listener);
  }

  // ------------------------------------------------------------------ internals
  get current() {
    return this.subs[this.subs.length - 1] || null;
  }

  unsubscribe(id) {
    const wasCurrent = this.current?.id === id;
    this.subs = this.subs.filter((s) => s.id !== id);
    if (!wasCurrent) return;
    if (this.current) this.sendWatch();
    else {
      this.send({ type: 'unwatch' });
      this.scheduleIdleClose();
    }
  }

  setStatus(status) {
    if (this.status === status) return;
    this.status = status;
    this.statusListeners.forEach((l) => l(status));
  }

  send(message) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(message));
  }

  sendWatch() {
    const sub = this.current;
    if (!sub) return;
    // Re-send the latest token first: it may have been refreshed since the socket opened.
    const token = tokenStorage.get();
    if (token) this.send({ type: 'auth', token });
    this.send({ type: 'watch', article_id: sub.articleId, mode: sub.mode });
  }

  connectNow() {
    clearTimeout(this.timers.retry);
    if (this.ws && this.ws.readyState <= WebSocket.OPEN) return;
    const token = tokenStorage.get();
    if (!token) {
      this.setStatus('signed-out');
      return;
    }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      this.setStatus('offline');
      return;
    }
    this.setStatus(this.retry ? 'reconnecting' : 'connecting');
    let ws;
    try {
      ws = new WebSocket(liveUrl());
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ type: 'auth', token: tokenStorage.get() }));
    ws.onmessage = (event) => this.handleMessage(event);
    ws.onclose = (event) => this.handleClose(ws, event);
    ws.onerror = () => {}; // onclose follows and handles reconnecting
  }

  handleMessage(event) {
    let message;
    try {
      message = JSON.parse(event.data);
    } catch {
      return;
    }
    if (message.type === 'ready') {
      this.retry = 0;
      this.setStatus('live');
      this.startHeartbeat();
      this.sendWatch();
      return;
    }
    if (message.type === 'pong') {
      clearTimeout(this.timers.pong);
      return;
    }
    if (message.type === 'workspace.changed') {
      this.workspaceSubs.forEach((handler) => handler(message));
      return;
    }
    const sub = this.current;
    if (!sub) return;
    if (message.article_id === undefined || message.article_id === sub.articleId) sub.handler(message);
  }

  async handleClose(ws, event) {
    if (this.ws !== ws) return;
    this.ws = null;
    this.stopHeartbeat();
    if (!this.wanted) {
      this.setStatus('idle');
      return;
    }
    if (event.code === CLOSE_AUTH) {
      // The access token expired: any API call refreshes it (or signs the user out).
      try {
        await authService.me();
      } catch {
        this.setStatus('signed-out');
        return;
      }
    }
    this.scheduleReconnect();
  }

  scheduleReconnect() {
    this.retry += 1;
    const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** (this.retry - 1)) + Math.random() * 400;
    this.setStatus(navigator.onLine === false ? 'offline' : 'reconnecting');
    clearTimeout(this.timers.retry);
    this.timers.retry = setTimeout(() => this.connectNow(), delay);
  }

  startHeartbeat() {
    this.stopHeartbeat();
    this.timers.ping = setInterval(() => this.checkAlive(), PING_EVERY_MS);
  }

  stopHeartbeat() {
    clearInterval(this.timers.ping);
    clearTimeout(this.timers.pong);
  }

  shutdown() {
    clearTimeout(this.timers.retry);
    this.stopHeartbeat();
    const ws = this.ws;
    this.ws = null;
    this.retry = 0;
    if (ws) ws.close(1000);
    this.setStatus('idle');
  }
}

export const liveClient = new LiveClient();
