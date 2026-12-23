// claude-crew: a deck of dark tiles, one pixel Claude critter per workspace.
//   off        no Claude running: grey, still
//   working    mid-turn or a subagent running: orange, scuttling, "···"
//   needs      blocked on you (permission or question): orange, waving, "!", lit tile
//   your_turn  turn finished under 10 min ago: orange, still
//   dozing     your turn, untouched 10+ min: orange, eyes shut, "zZ"

const P = 3;
const ORANGE = "#D97757";
// Sidebars can't read cmux's light/dark setting, so every neutral is either an adaptive token
// (primary, secondary) or mid-grey at low opacity, which darkens a light sidebar and lightens a dark
// one. Orange reads on both.
const OFF_GREY = "#8A8380";
const EYE = "#1A1210";
const TILE = "#7F7F7F14";
const TILE_HOVER = "#7F7F7F28";
const TILE_EDGE = "#7F7F7F33";
const BUTTON_GREY = "secondary";
const NEEDS_TILE = "#D977572E";
const DOZE_SECONDS = 10 * 60;

const BODY = [
  "..oooooooo..",
  "..oooooooo..",
  "..ooeooeoo..",
  "..ooeooeoo..",
  "oooooooooooo",
  "oooooooooooo",
  "..oooooooo..",
];
const LEGS_A = ["..o.o..o.o..", "..o.o..o.o.."];
const LEGS_B = [".o.o..o.o...", ".o.o..o.o..."];
const ARMS_UP = [BODY[0], BODY[1], BODY[2], "oooooooooooo", "oooooooooooo", "..oooooooo..", BODY[6]];
const WAVE = ["o.oooooooo..", "o.oooooooo..", "o.ooeooeoo..", "ooooeooeoo..", "..oooooooooo", "..oooooooooo", BODY[6]];
const EYES_SHUT = [BODY[0], BODY[1], "..oooooooo..", BODY[3], ...BODY.slice(4)];

const STILL = [[...BODY, ...LEGS_A]];
const SPRITES = {
  off: STILL,
  working: [[...BODY, ...LEGS_A], [...ARMS_UP, ...LEGS_B]],
  needs: [[...WAVE, ...LEGS_A], [...BODY, ...LEGS_A]],
  your_turn: STILL,
  dozing: [[...EYES_SHUT, ...LEGS_A]],
};
const W = BODY[0].length;
const H = SPRITES.working[0].length;

const MARK = { off: [""], working: ["·  ", "·· ", "···"], needs: ["!"], your_turn: [""], dozing: ["zZ"] };
const RANK = { needs: 5, working: 4, your_turn: 3, dozing: 2, off: 1 };
const LIT = new Set(["working", "needs"]);

// A tab keeps every agent record it ever hosted (e.g. the loader's prompt, then the
// resumed session), so only the newest record per tab is live.
function liveAgents(w) {
  const byTab = new Map();
  for (const a of Array.isArray(w.agents) ? w.agents : []) {
    const key = a.surfaceId || a.panelId || a.id;
    const prev = byTab.get(key);
    if (!prev || (a.lastActivityAt ?? 0) > (prev.lastActivityAt ?? 0)) byTab.set(key, a);
  }
  return [...byTab.values()];
}

const now = () => Date.now() / 1000;

// Claude Code sends no Stop hook when a turn is interrupted, so cmux leaves it at
// "working"; a quiet one is treated as waiting on you since its last activity.
function stateOf(a) {
  // cmux restores agent records after a relaunch with their old status but no pid; only a
  // record from a live process carries one.
  if (a.status === "ended" || !a.pid) return { state: "off", since: a.lastActivityAt };
  if (a.status === "needs_input") return { state: "needs", since: a.sinceEpoch ?? a.lastActivityAt };
  const subagentRunning = (a.children ?? []).some((c) => c.running);
  const quiet = now() - (a.lastActivityAt ?? 0);
  if (subagentRunning || (a.status === "working" && !(a.kind === "claude" && quiet >= DOZE_SECONDS))) {
    return { state: "working", since: a.sinceEpoch ?? a.lastActivityAt };
  }
  return { state: quiet >= DOZE_SECONDS ? "dozing" : "your_turn", since: a.lastActivityAt };
}

// The loader writes "last active YYYY-MM-DD HH:MM" into each workspace's description, the only
// record of a stopped session's last use the sidebar can see (restored agent records carry the
// relaunch time instead).
function described(w) {
  const m = /last active (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)/.exec(w.description ?? "");
  return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]).getTime() / 1000 : null;
}

function lead(w) {
  let best = { state: "off", since: described(w) ?? w.latestAt };
  for (const a of liveAgents(w)) {
    const s = stateOf(a);
    if (s.state !== "off" && RANK[s.state] > RANK[best.state]) best = s;
  }
  return best;
}

function recency(w) {
  const live = liveAgents(w).filter((a) => a.pid).map((a) => a.lastActivityAt ?? 0);
  return Math.max(0, described(w) ?? 0, w.latestAt ?? 0, ...live);
}

function ago(epoch) {
  const s = Math.max(0, now() - epoch);
  if (s < 60) return "now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  return `${Math.floor(s / 86400)}d`;
}

function caption({ state, since }) {
  const t = since ? ago(since) : null;
  if (state === "off") return t ? `off · last used ${t === "now" ? "just now" : `${t} ago`}` : "off";
  const label = { working: "working", needs: "needs you", your_turn: "your turn", dozing: "dozing" }[state];
  return t ? `${label} · ${t}` : label;
}

// The runtime re-sends a prop whenever anything it read notifies; this notifies only
// on a real change, so the 108 pixels per tile don't each recompute the agent state.
function memo(fn) {
  const [read, write] = signal(undefined);
  computed(() => write(fn()));
  return read;
}

const tick = () => data.clock()?.epoch ?? 0;
const frame = (frames) => (frames.length === 1 ? frames[0] : frames[Math.floor(tick()) % frames.length]);

function pixel(state, x, y) {
  const s = state();
  const ch = frame(SPRITES[s])[y][x];
  if (ch === "e") return EYE;
  if (ch !== "o") return "clear";
  return s === "off" ? OFF_GREY : ORANGE;
}

function critter(state) {
  const rows = [];
  for (let y = 0; y < H; y += 1) {
    const cells = [];
    for (let x = 0; x < W; x += 1) {
      cells.push(Rectangle({ width: P, height: P }).fill(() => pixel(state, x, y)));
    }
    rows.push(HStack({ spacing: 0 }, cells));
  }
  return VStack({ spacing: 0 }, rows).fixedSize();
}

function tile(w) {
  const info = memo(() => {
    data.clock(); // captions and dozing are time-based
    const l = lead(w());
    return `${l.state}|${caption(l)}`;
  });
  const state = memo(() => info().split("|")[0]);
  const lit = () => LIT.has(state());

  return VStack({ alignment: "leading", spacing: 0 }, [
    HStack({ spacing: 10 }, [
      critter(state),
      VStack({ alignment: "leading", spacing: 2 }, [
        Text(() => w().title).font(11).weight(() => (lit() ? "bold" : "semibold")).monospaced()
          .color(() => (state() === "off" ? "secondary" : "primary")).lineLimit(1),
        Text(() => info().split("|")[1]).font(9).monospaced().lineLimit(1)
          .color(() => (lit() ? ORANGE : "secondary")),
      ]).frame({ maxWidth: 10000, alignment: "leading" }),
      VStack({ alignment: "trailing", spacing: 4 }, [
        Rectangle({ width: 5, height: 5 }).fill(() => (w().selected ? ORANGE : "clear"))
          .stroke(() => (lit() || w().selected ? ORANGE : TILE_EDGE)).strokeWidth(1).fixedSize(),
        Text(() => frame(MARK[state()])).font(10).bold().monospaced()
          .color(() => (state() === "dozing" ? OFF_GREY : ORANGE)),
        Text(() => (w().unread > 0 ? String(w().unread) : "")).font(9).bold().monospaced()
          .color(ORANGE),
      ]).fixedSize(),
    ]).paddingHorizontal(9).paddingVertical(8),
    Rectangle({ height: 2 }).frame({ maxWidth: 10000 })
      .fill(() => (lit() ? ORANGE : w().selected ? "#D9775788" : "clear")),
  ])
    .background(() => (state() === "needs" ? NEEDS_TILE : TILE))
    .borderColor(() => (w().selected || lit() ? ORANGE : TILE_EDGE))
    .borderWidth(1)
    .cornerRadius(3)
    .hoverBackground(TILE_HOVER)
    .cursor("pointer")
    .onTap(() => cmux("workspace.select", { workspace_id: w().id }))
    // Closing the workspace leaves the transcript in ~/.claude/projects, so it can be resumed later.
    .contextMenu([
      Button(() => (state() === "off" ? "Remove from list" : "Stop session and remove from list"),
        () => cmux("workspace.close", { workspace_id: w().id, force: true })).destructive(),
    ]);
}

// New sessions start in the selected workspace's folder; with none, cmux uses its default.
function launch(command, env) {
  const here = (data.workspaces() ?? []).find((w) => w.selected)?.directory;
  cmux("workspace.create", { ...(here ? { cwd: here } : {}), initial_input: `${command}\r`, workspace_env: env, focus: true });
}

function uuid() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    return (c === "x" ? r : (r & 3) | 8).toString(16);
  });
}

// The session id is chosen here so the workspace can carry it from birth: after a cmux restart the
// zsh hook turns its shell into this session's resume prompt.
function newSession() {
  const id = uuid();
  launch(`claude --session-id ${id}`, { CLAUDE_CREW_SESSION: id });
}

// Grey at rest, orange on hover: the runtime can't bind border colour to hover, so a grey and
// an orange copy are stacked and hover shows one or the other.
function headerButton(label, onTap) {
  const face = (color) =>
    HStack({ spacing: 0 }, [
      Spacer({ minLength: 0 }),
      Text(label).font(9).weight("semibold").monospaced().color(color).lineLimit(1).layoutPriority(2),
      Spacer({ minLength: 0 }),
    ])
      .paddingVertical(6)
      .paddingHorizontal(2)
      .borderColor(color)
      .borderWidth(1)
      .cornerRadius(3);
  return ZStack({}, [face(BUTTON_GREY).hideOnHover(), face(ORANGE).showOnHover()])
    .background(TILE)
    .cornerRadius(3)
    .hoverBackground(TILE_HOVER)
    .cursor("pointer")
    .onTap(onTap);
}

sidebar(() =>
  VStack({ alignment: "leading", spacing: 6 }, [
    HStack({ spacing: 6 }, [
      Text("CLAUDE CREW").font(10).weight("bold").monospaced().color(ORANGE),
      Spacer(),
      Text(() => `${(data.workspaces() ?? []).length}`).font(10).monospaced().secondary(),
    ]).paddingHorizontal(4),
    HStack({ spacing: 6 }, [
      headerButton("+ New session", newSession),
      headerButton("Older sessions", () => launch("claude --resume")),
    ]),
    // Most recently used first; the order is automatic, so tiles aren't draggable.
    ForEach(
      {
        items: () => [...(data.workspaces() ?? [])].sort((a, b) => recency(b) - recency(a)),
        key: (w) => w.id,
      },
      (w) => tile(w)
    ),
    Spacer(),
  ]).padding(8)
);
