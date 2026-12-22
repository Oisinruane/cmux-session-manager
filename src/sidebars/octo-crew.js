// octo-crew: one pixel octopus per workspace, animated by its Claude session's state.
// working = wiggles, needs_input = waves with "!", idle = blinks, no session = sleeps.

const P = 3;
const W = 8;
const H = 7;

const BODY = "#D97757";
const EYE = "#2B1A12";
const SLEEPY = "#9A8F8A";

const BASE = [
  "..oooo..",
  ".oooooo.",
  ".oeooeo.",
  ".oooooo.",
  ".oooooo.",
  ".o.oo.o.",
  "o.o..o.o",
];
const LEGS_B = [".o.oo.o.", "o.o..o.o"];
const LEGS_A = ["o.o..o.o", ".o.oo.o."];
const EYES_SHUT = ".oooooo.";

const SPRITES = {
  working: [
    BASE,
    [...BASE.slice(0, 5), ...LEGS_A],
  ],
  needs_input: [
    ["o.oooo..", "ooooooo.", ...BASE.slice(2)],
    BASE,
  ],
  idle: [BASE, BASE, BASE, [BASE[0], BASE[1], EYES_SHUT, ...BASE.slice(3)]],
  none: [[BASE[0], BASE[1], EYES_SHUT, ...BASE.slice(3, 5), ...LEGS_B]],
};

const RANK = { needs_input: 4, working: 3, idle: 2, ended: 1 };
const LABEL = {
  working: ["·  ", "·· ", "···"],
  needs_input: ["!", " "],
  idle: [""],
  none: ["z", "zZ"],
};
const LABEL_COLOR = { working: BODY, needs_input: "red", idle: "secondary", none: "tertiary" };
const WORD = { working: "working", needs_input: "needs you", idle: "ready", none: "asleep" };

const STALE_SECONDS = 10 * 60;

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

// Claude Code sends no Stop hook when a turn is interrupted, so cmux leaves it at
// "working"; a running subagent means work even after the parent's turn ends.
function statusOf(a) {
  if (a.status === "needs_input" || a.status === "ended") return a.status;
  if ((a.children ?? []).some((c) => c.running)) return "working";
  const quiet = Date.now() / 1000 - (a.lastActivityAt ?? 0) >= STALE_SECONDS;
  if (a.status === "working" && a.kind === "claude" && quiet) return "idle";
  return a.status;
}

function stateOf(w) {
  let best = null;
  for (const a of liveAgents(w)) {
    const s = statusOf(a);
    if (s === "ended") continue;
    if (!best || (RANK[s] ?? 0) > (RANK[best] ?? 0)) best = s;
  }
  return best ?? "none";
}

// The runtime re-sends a prop whenever anything it read notifies; this notifies only
// on a real change, so 56 pixels per row don't each recompute the agent state.
function memo(fn) {
  const [read, write] = signal(undefined);
  computed(() => write(fn()));
  return read;
}

const tick = () => data.clock()?.epoch ?? 0;
const pick = (arr) => arr[Math.floor(tick()) % arr.length];

function pixel(state, x, y) {
  const s = state();
  const ch = pick(SPRITES[s])[y][x];
  if (ch === "e") return EYE;
  if (ch === "o") return s === "none" ? SLEEPY : BODY;
  return "clear";
}

function octo(state) {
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

function row(w) {
  const state = memo(() => {
    data.clock(); // staleness is time-based, so re-check every tick
    return stateOf(w());
  });
  return HStack({ spacing: 8 }, [
    octo(state),
    VStack({ alignment: "leading", spacing: 1 }, [
      Text(() => w().title).font(12).weight("semibold").lineLimit(1),
      Text(() => WORD[state()]).font(10).secondary().lineLimit(1),
    ]),
    Spacer(),
    Text(() => pick(LABEL[state()])).font(12).bold().monospaced()
      .color(() => LABEL_COLOR[state()]).layoutPriority(2),
    Text(() => (w().unread > 0 ? String(w().unread) : ""))
      .font(10).bold().color("white").paddingHorizontal(5).paddingVertical(1)
      .background(() => (w().unread > 0 ? "red" : "clear")).cornerRadius(7)
      .layoutPriority(2),
  ])
    .padding(6)
    .background(() => (w().selected ? "#D9775722" : "clear"))
    .cornerRadius(8)
    .hoverBackground("#80808018")
    .cursor("pointer")
    .onTap(() => cmux("workspace.select", { workspace_id: w().id }));
}

sidebar(() =>
  VStack({ alignment: "leading", spacing: 4 }, [
    Text("crew").font(11).weight("semibold").secondary().paddingHorizontal(6),
    Reorderable(
      {
        items: () => data.workspaces() ?? [],
        key: (w) => w.id,
        onMove: (id, index) => cmux("workspace.reorder", { workspace_id: id, index }),
      },
      (w) => row(w)
    ),
    Spacer(),
  ]).padding(6)
);
