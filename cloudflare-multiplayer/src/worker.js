// Omega Squadrons - Free Cloudflare Workers + EU Durable Objects Multiplayer Backend
// Strictly 2 dedicated Starfighter Assault servers (cw-main & gcw-main), max 12 players each (6v6).
// 100% RAM-only with WebSocket Hibernation (0 GB-s idle cost on Free Plan, zero SQLite writes).
// Strictly 7-bit ASCII.

export const MAX_PLAYERS_PER_SERVER = 12;
export const MAX_PER_FACTION = 6;
export const MAP_ROTATION_MS = 10 * 60 * 1000;

export const SERVER_SPECS = {
  "cw-main": {
    id: "cw-main",
    name: "Clone Wars Assault (6v6)",
    era: "clone_wars",
    allianceLabel: "Republic",
    empireLabel: "CIS",
    maps: [
      "coruscant",
      "geonosis",
      "geonosis_rings",
      "kamino",
      "naboo",
      "lucrehulk_dock",
      "umbara",
      "mustafar",
    ],
  },
  "gcw-main": {
    id: "gcw-main",
    name: "Galactic Civil War Assault (6v6)",
    era: "gcw",
    allianceLabel: "Rebellion",
    empireLabel: "Empire",
    maps: [
      "scarif",
      "death_star",
      "hoth",
      "hoth_asteroids",
      "bespin_sunset",
      "bespin_day",
      "endor_executor",
      "atollon",
      "tatooine",
      "fondor",
    ],
  },
};

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      ...CORS_HEADERS,
    },
  });
}

function getRoomsNamespace(env) {
  if (env.ASSAULT_ROOMS && typeof env.ASSAULT_ROOMS.jurisdiction === "function") {
    return env.ASSAULT_ROOMS.jurisdiction("eu");
  }
  return env.ASSAULT_ROOMS;
}

function sanitizeName(raw) {
  const clean = String(raw || "Pilot").replace(/[^A-Za-z0-9 _-]/g, "").trim();
  return clean.length > 0 ? clean.slice(0, 18) : "Pilot";
}

function sanitizeShip(raw, era) {
  const clean = String(raw || "").replace(/[^a-z0-9_]/g, "").slice(0, 28);
  if (clean.length > 0) return clean;
  return era === "clone_wars" ? "arc170" : "xwing";
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    if (path === "/" || path === "/api/health" || path === "/health") {
      return jsonResponse({
        ok: true,
        game: "Omega Squadrons",
        version: "0.24.1",
        mode: "starfighter_assault",
        region: "eu",
        servers: Object.keys(SERVER_SPECS).length,
        serverIds: Object.keys(SERVER_SPECS),
        maxPlayersPerServer: MAX_PLAYERS_PER_SERVER,
        maxPerFaction: MAX_PER_FACTION,
      });
    }

    if (path === "/api/servers") {
      const ns = getRoomsNamespace(env);
      const ids = Object.keys(SERVER_SPECS);
      const results = await Promise.all(
        ids.map(async (roomId) => {
          const id = ns.idFromName(roomId);
          const stub = ns.get(id);
          const resp = await stub.fetch(new Request(`https://room.internal/status?room=${roomId}`));
          return resp.json();
        })
      );
      return jsonResponse({
        ok: true,
        game: "Omega Squadrons",
        servers: results,
      });
    }

    if (path.startsWith("/ws/")) {
      const roomId = path.slice(4);
      if (!Object.prototype.hasOwnProperty.call(SERVER_SPECS, roomId)) {
        return jsonResponse({ ok: false, error: "Unknown server room. Use cw-main or gcw-main." }, 404);
      }
      if ((request.headers.get("Upgrade") || "").toLowerCase() !== "websocket") {
        return jsonResponse({ ok: false, error: "Expected WebSocket upgrade." }, 426);
      }
      const ns = getRoomsNamespace(env);
      const id = ns.idFromName(roomId);
      const stub = ns.get(id);
      return stub.fetch(`https://room.internal/ws?room=${roomId}`, request);
    }

    return jsonResponse({ ok: false, error: "Not found" }, 404);
  },
};

export class AssaultServerRoom {
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
    this.roomId = "";
    this.mapIndex = 0;
    this.lastRotateAt = Date.now();
  }

  _spec(roomHint) {
    if (roomHint && SERVER_SPECS[roomHint]) {
      this.roomId = roomHint;
    }
    if (!this.roomId || !SERVER_SPECS[this.roomId]) {
      this.roomId = "cw-main";
    }
    return SERVER_SPECS[this.roomId];
  }

  _maybeRotateMap(spec) {
    const now = Date.now();
    if (now - this.lastRotateAt >= MAP_ROTATION_MS) {
      this.lastRotateAt = now;
      this.mapIndex = (this.mapIndex + 1) % spec.maps.length;
      this._broadcast({ t: "map", mapId: spec.maps[this.mapIndex] });
    }
  }

  _getAllPlayers() {
    const sockets = this.ctx.getWebSockets();
    const players = [];
    for (const ws of sockets) {
      const att = ws.deserializeAttachment ? ws.deserializeAttachment() : null;
      if (att && att.joined) {
        players.push(att);
      }
    }
    return players;
  }

  _send(ws, obj) {
    try {
      ws.send(JSON.stringify(obj));
    } catch {
      // Closed socket cleaned up on webSocketClose.
    }
  }

  _broadcast(obj, excludeWs = null) {
    const raw = JSON.stringify(obj);
    for (const ws of this.ctx.getWebSockets()) {
      if (ws === excludeWs) continue;
      const att = ws.deserializeAttachment ? ws.deserializeAttachment() : null;
      if (att && att.joined) {
        try {
          ws.send(raw);
        } catch {
          // Ignore broken peer socket.
        }
      }
    }
  }

  async fetch(request) {
    const url = new URL(request.url);
    const spec = this._spec(url.searchParams.get("room"));
    this._maybeRotateMap(spec);

    if (url.pathname === "/status") {
      const players = this._getAllPlayers();
      let allianceCount = 0;
      let empireCount = 0;
      for (const p of players) {
        if (p.faction === "alliance") allianceCount++;
        else if (p.faction === "empire") empireCount++;
      }
      return jsonResponse({
        id: spec.id,
        name: spec.name,
        era: spec.era,
        allianceLabel: spec.allianceLabel,
        empireLabel: spec.empireLabel,
        mapId: spec.maps[this.mapIndex % spec.maps.length],
        maxPlayers: MAX_PLAYERS_PER_SERVER,
        maxPerFaction: MAX_PER_FACTION,
        players: players.length,
        allianceCount,
        empireCount,
        roster: players.map((p) => ({
          id: p.id,
          name: p.name,
          faction: p.faction,
          ship: p.ship,
        })),
      });
    }

    if (url.pathname === "/ws") {
      const current = this._getAllPlayers();
      if (current.length >= MAX_PLAYERS_PER_SERVER) {
        return jsonResponse({ ok: false, code: "server_full", error: "Server is full (12/12)" }, 503);
      }
      const pair = new WebSocketPair();
      const client = pair[0];
      const server = pair[1];
      this.ctx.acceptWebSocket(server);
      server.serializeAttachment({
        id: crypto.randomUUID().slice(0, 8),
        roomId: spec.id,
        joined: false,
        name: "Pilot",
        faction: "alliance",
        ship: spec.era === "clone_wars" ? "arc170" : "xwing",
      });
      return new Response(null, { status: 101, webSocket: client });
    }

    return new Response("Not found", { status: 404 });
  }

  async webSocketMessage(ws, rawMessage) {
    let msg;
    try {
      msg = JSON.parse(typeof rawMessage === "string" ? rawMessage : new TextDecoder().decode(rawMessage));
    } catch {
      return;
    }
    if (!msg || typeof msg !== "object") return;

    const att = ws.deserializeAttachment ? ws.deserializeAttachment() : null;
    if (!att) return;
    const spec = this._spec(att.roomId);
    this._maybeRotateMap(spec);

    if (msg.t === "ping") {
      this._send(ws, { t: "pong", ts: msg.ts || Date.now() });
      return;
    }

    if (msg.t === "join") {
      if (att.joined) return;
      const peers = this._getAllPlayers();
      if (peers.length >= MAX_PLAYERS_PER_SERVER) {
        this._send(ws, { t: "error", code: "server_full", message: "Server is full (12/12)" });
        try {
          ws.close(1013, "server_full");
        } catch {}
        return;
      }

      let aCount = 0;
      let eCount = 0;
      for (const p of peers) {
        if (p.faction === "alliance") aCount++;
        else if (p.faction === "empire") eCount++;
      }

      let chosen = String(msg.faction || "auto").toLowerCase();
      if (chosen !== "alliance" && chosen !== "empire") {
        chosen = aCount <= eCount ? "alliance" : "empire";
      }
      if (chosen === "alliance" && aCount >= MAX_PER_FACTION) {
        this._send(ws, { t: "error", code: "faction_full", message: spec.allianceLabel + " team is full (6/6)" });
        try {
          ws.close(1013, "faction_full");
        } catch {}
        return;
      }
      if (chosen === "empire" && eCount >= MAX_PER_FACTION) {
        this._send(ws, { t: "error", code: "faction_full", message: spec.empireLabel + " team is full (6/6)" });
        try {
          ws.close(1013, "faction_full");
        } catch {}
        return;
      }

      const player = {
        id: att.id,
        roomId: spec.id,
        joined: true,
        name: sanitizeName(msg.name),
        faction: chosen,
        ship: sanitizeShip(msg.ship, spec.era),
      };
      ws.serializeAttachment(player);

      this._send(ws, {
        t: "welcome",
        id: player.id,
        roomId: spec.id,
        serverName: spec.name,
        era: spec.era,
        mapId: spec.maps[this.mapIndex % spec.maps.length],
        faction: player.faction,
        ship: player.ship,
        players: peers.map((p) => ({
          id: p.id,
          name: p.name,
          faction: p.faction,
          ship: p.ship,
        })),
      });

      this._broadcast(
        {
          t: "joined",
          player: {
            id: player.id,
            name: player.name,
            faction: player.faction,
            ship: player.ship,
          },
        },
        ws
      );
      return;
    }

    if (!att.joined) return;

    if (msg.t === "ship") {
      const nextShip = sanitizeShip(msg.ship, spec.era);
      if (nextShip !== att.ship) {
        att.ship = nextShip;
        ws.serializeAttachment(att);
        this._broadcast({ t: "ship", id: att.id, ship: nextShip }, ws);
      }
      return;
    }

    if (msg.t === "s") {
      this._broadcast(
        {
          t: "s",
          id: att.id,
          p: msg.p,
          r: msg.r,
          v: msg.v,
          h: msg.h,
          sh: msg.sh,
          ship: att.ship,
        },
        ws
      );
      return;
    }

    if (msg.t === "f") {
      this._broadcast(
        {
          t: "f",
          id: att.id,
          o: msg.o,
          d: msg.d,
          k: msg.k || "laser",
          c: msg.c || [1, 0.2, 0.18],
        },
        ws
      );
      return;
    }

    if (msg.t === "hit" && msg.targetId) {
      for (const peerWs of this.ctx.getWebSockets()) {
        const pAtt = peerWs.deserializeAttachment ? peerWs.deserializeAttachment() : null;
        if (pAtt && pAtt.joined && pAtt.id === msg.targetId) {
          this._send(peerWs, {
            t: "hit",
            fromId: att.id,
            dmg: Math.min(250, Math.max(1, Number(msg.dmg) || 12)),
            k: msg.k || "laser",
          });
          break;
        }
      }
      return;
    }

    if (msg.t === "match_end") {
      const now = Date.now();
      if (now - this.lastRotateAt >= 20000) {
        this.lastRotateAt = now;
        this.mapIndex = (this.mapIndex + 1) % spec.maps.length;
        this._broadcast({ t: "map", mapId: spec.maps[this.mapIndex] });
      }
    }
  }

  async webSocketClose(ws) {
    const att = ws.deserializeAttachment ? ws.deserializeAttachment() : null;
    if (att && att.joined) {
      this._broadcast({ t: "left", id: att.id }, ws);
    }
  }

  async webSocketError(ws) {
    const att = ws.deserializeAttachment ? ws.deserializeAttachment() : null;
    if (att && att.joined) {
      this._broadcast({ t: "left", id: att.id }, ws);
    }
  }
}
