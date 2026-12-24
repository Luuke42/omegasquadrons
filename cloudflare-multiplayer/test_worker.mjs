import assert from "node:assert/strict";
import worker, { AssaultServerRoom, MAX_PER_FACTION, MAX_PLAYERS_PER_SERVER, SERVER_SPECS } from "./src/worker.js";

class MockWebSocket {
  constructor() {
    this.sent = [];
    this.closed = false;
    this.closeReason = "";
    this._att = null;
  }
  send(data) {
    if (!this.closed) this.sent.push(JSON.parse(data));
  }
  close(_code, reason = "") {
    this.closed = true;
    this.closeReason = reason;
  }
  serializeAttachment(obj) {
    this._att = structuredClone(obj);
  }
  deserializeAttachment() {
    return this._att ? structuredClone(this._att) : null;
  }
  last() {
    return this.sent[this.sent.length - 1];
  }
}

globalThis.WebSocketPair = class {
  constructor() {
    this[0] = new MockWebSocket();
    this[1] = new MockWebSocket();
  }
};

function makeRoomEnv() {
  const rooms = new Map();
  const makeCtx = () => {
    const sockets = [];
    return {
      acceptWebSocket(ws) {
        sockets.push(ws);
      },
      getWebSockets() {
        return sockets.filter((s) => !s.closed);
      },
    };
  };
  const ns = {
    jurisdiction(_j) {
      return ns;
    },
    idFromName(name) {
      return name;
    },
    get(name) {
      if (!rooms.has(name)) {
        const room = new AssaultServerRoom(makeCtx(), {});
        rooms.set(name, room);
      }
      return rooms.get(name);
    },
  };
  return { ASSAULT_ROOMS: ns, _rooms: rooms };
}

async function run() {
  const env = makeRoomEnv();

  // 1. Health endpoint
  const hResp = await worker.fetch(new Request("https://omega-squadrons-mp.omegasim.workers.dev/api/health"), env);
  const hJson = await hResp.json();
  assert.equal(hJson.ok, true);
  assert.equal(hJson.game, "Omega Squadrons");
  assert.equal(hJson.servers, 2);
  console.log("[PASS] Health endpoint returns Omega Squadrons with 2 servers");

  // 2. Server list returns strictly cw-main and gcw-main with canonical map IDs
  const sResp = await worker.fetch(new Request("https://omega-squadrons-mp.omegasim.workers.dev/api/servers"), env);
  const sJson = await sResp.json();
  assert.equal(sJson.servers.length, 2);
  assert.deepEqual(
    sJson.servers.map((s) => s.id).sort(),
    ["cw-main", "gcw-main"]
  );
  assert.ok(SERVER_SPECS["gcw-main"].maps.includes("bespin_sunset"));
  assert.ok(SERVER_SPECS["gcw-main"].maps.includes("hoth_asteroids"));
  assert.ok(!SERVER_SPECS["gcw-main"].maps.includes("cloud_city"));
  console.log("[PASS] /api/servers returns strictly cw-main and gcw-main with canonical maps");

  // 3. Reject unknown room
  const badResp = await worker.fetch(
    new Request("https://omega-squadrons-mp.omegasim.workers.dev/ws/old-rep", {
      headers: { Upgrade: "websocket" },
    }),
    env
  );
  assert.equal(badResp.status, 404);
  console.log("[PASS] Unknown room rejected with 404");

  // 4. Fill cw-main with 6 alliance + 6 empire = 12 players
  const room = env.ASSAULT_ROOMS.get("cw-main");
  const serverSockets = [];
  for (let i = 0; i < MAX_PER_FACTION; i++) {
    const pair = new WebSocketPair();
    const srv = pair[1];
    room.ctx.acceptWebSocket(srv);
    srv.serializeAttachment({ id: `a${i}`, roomId: "cw-main", joined: false });
    await room.webSocketMessage(srv, JSON.stringify({ t: "join", name: `Rep-${i}`, faction: "alliance", ship: "arc170" }));
    assert.equal(srv.last().t, "welcome");
    assert.equal(srv.last().faction, "alliance");
    serverSockets.push(srv);
  }
  for (let i = 0; i < MAX_PER_FACTION; i++) {
    const pair = new WebSocketPair();
    const srv = pair[1];
    room.ctx.acceptWebSocket(srv);
    srv.serializeAttachment({ id: `e${i}`, roomId: "cw-main", joined: false });
    await room.webSocketMessage(srv, JSON.stringify({ t: "join", name: `CIS-${i}`, faction: "empire", ship: "vulture" }));
    assert.equal(srv.last().t, "welcome");
    assert.equal(srv.last().faction, "empire");
    serverSockets.push(srv);
  }
  assert.equal(room._getAllPlayers().length, MAX_PLAYERS_PER_SERVER);
  console.log("[PASS] cw-main accepted exactly 6 Republic + 6 CIS = 12 players");

  // 5. Reject 13th player with server_full
  const extra = new MockWebSocket();
  room.ctx.acceptWebSocket(extra);
  extra.serializeAttachment({ id: "x13", roomId: "cw-main", joined: false });
  await room.webSocketMessage(extra, JSON.stringify({ t: "join", name: "Extra", faction: "auto", ship: "vwing" }));
  assert.equal(extra.last().t, "error");
  assert.equal(extra.last().code, "server_full");
  assert.equal(extra.closed, true);
  console.log("[PASS] 13th player rejected with server_full");

  // 6. Close one alliance player -> reject 7th empire with faction_full
  const dropped = serverSockets[0];
  await room.webSocketClose(dropped);
  dropped.close();
  const extraEmp = new MockWebSocket();
  room.ctx.acceptWebSocket(extraEmp);
  extraEmp.serializeAttachment({ id: "e7", roomId: "cw-main", joined: false });
  await room.webSocketMessage(extraEmp, JSON.stringify({ t: "join", name: "CIS-7", faction: "empire", ship: "tridroid" }));
  assert.equal(extraEmp.last().t, "error");
  assert.equal(extraEmp.last().code, "faction_full");
  console.log("[PASS] 7th empire player rejected with faction_full");

  // 7. State, fire, ship-change, and hit forwarding
  const sender = serverSockets[1];
  const receiver = serverSockets[6];
  sender.sent = [];
  receiver.sent = [];
  await room.webSocketMessage(sender, JSON.stringify({ t: "s", p: [1, 2, 3], r: [0, 0, 0], v: [0, 0, -90], h: 100, sh: 80 }));
  assert.equal(receiver.last().t, "s");
  assert.equal(receiver.last().id, "a1");
  await room.webSocketMessage(sender, JSON.stringify({ t: "ship", ship: "eta2_anakin" }));
  assert.equal(receiver.last().t, "ship");
  assert.equal(receiver.last().ship, "eta2_anakin");
  await room.webSocketMessage(sender, JSON.stringify({ t: "f", o: [1, 2, 3], d: [0, 0, -1], k: "torpedo", c: [1, 0.3, 0.8] }));
  assert.equal(receiver.last().t, "f");
  assert.equal(receiver.last().k, "torpedo");
  await room.webSocketMessage(sender, JSON.stringify({ t: "hit", targetId: "e0", dmg: 45, k: "laser" }));
  assert.equal(receiver.last().t, "hit");
  assert.equal(receiver.last().dmg, 45);
  console.log("[PASS] State, ship-change, fire packets, and hit forwarding verified");

  // 8. Check GCW server stays completely independent
  const gcwResp = await worker.fetch(new Request("https://omega-squadrons-mp.omegasim.workers.dev/api/servers"), env);
  const gcwData = await gcwResp.json();
  const cw = gcwData.servers.find((s) => s.id === "cw-main");
  const gcw = gcwData.servers.find((s) => s.id === "gcw-main");
  assert.equal(cw.players, 11);
  assert.equal(gcw.players, 0);
  console.log("[PASS] cw-main (11/12) and gcw-main (0/12) rooms isolated cleanly");

  console.log("\nCloudflare Worker Test Summary: 8 passed, 0 failed.");
}

run().catch((err) => {
  console.error("[FAIL]", err);
  process.exit(1);
});
