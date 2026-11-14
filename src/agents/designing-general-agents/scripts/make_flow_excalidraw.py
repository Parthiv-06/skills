"""Draw an agent's pipeline in Excalidraw: stages left to right, each step typed (model, code, store).
Steps can carry a status; failing ones turn red with their findings under them, where the fault is."""
USAGE = """Usage:
  python3 make_flow_excalidraw.py flow.json OUT.excalidraw [--svg]

flow.json:
  title    string
  stages   ["Input", "Read", "Store", "Check", "Act"]          column headings, left to right
  nodes    [{id, label, sub?, kind, stage, status?, notes?}]
           kind:   input | model | code | store | service | person | output
           status: ok | warn | fail (omit for a plain design diagram)
           notes:  short lines shown under the box, e.g. "G2 schema per contract"
  edges    [{from, to, label?, style?: solid | dashed}]

Model steps are dashed, external services grey, stores rounded, people double-bordered. Order within each
stage is searched to keep arrows from crossing or passing through boxes. Prints the usual self-check."""
import json
import random
import re
import sys
import time

INK, GREY, FAINT, RED, AMBER, GREEN = "#1e1e1e", "#868e96", "#ced4da", "#e03131", "#e8590c", "#2f9e44"
HAND, MONO = 1, 3
W, PAD, GAP_X, GAP_Y, TOP = 230, 14, 150, 40, 230
random.seed(3)


def base(kind, x, y, w, h, **extra):
    el = {"type": kind, "id": extra.pop("id", f"{kind}-{random.getrandbits(40):x}"), "x": x, "y": y, "width": w,
          "height": h, "angle": 0, "strokeColor": INK, "backgroundColor": "transparent", "fillStyle": "solid",
          "strokeWidth": 1.5, "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [],
          "frameId": None, "roundness": None, "seed": random.getrandbits(30), "version": 1,
          "versionNonce": random.getrandbits(30), "isDeleted": False, "boundElements": [], "updated": 1,
          "link": None, "locked": False}
    el.update(extra)
    return el


def text(x, y, s, size=16, font=HAND, color=INK):
    return base("text", x, y, len(s) * size * (0.6 if font == MONO else 0.56) + 4, size * 1.25, text=s,
                originalText=s, fontSize=size, fontFamily=font, textAlign="left", verticalAlign="top",
                containerId=None, lineHeight=1.25, autoResize=True, strokeColor=color)


def wrap(s, width):
    out, cur = [], ""
    for w in s.split():
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


class Node:
    def __init__(self, d):
        self.d, self.id, self.stage = d, d["id"], d["stage"]
        self.label = wrap(d["label"], 20)
        self.sub = wrap(d.get("sub", ""), 30)
        self.notes = [ln for n in d.get("notes", []) for ln in wrap(n, 32)]
        self.h = 30 + 24 * len(self.label) + 17 * len(self.sub) + 12
        self.note_h = 17 * len(self.notes) + (10 if self.notes else 0)
        self.x = self.y = 0


def layout(nodes, edges, cols):
    for ci, col in enumerate(cols):
        y = TOP
        for nid in col:
            n = nodes[nid]
            n.x, n.y = 60 + ci * (W + GAP_X), y
            y += n.h + n.note_h + GAP_Y
    total = max((sum(nodes[i].h + nodes[i].note_h + GAP_Y for i in col) for col in cols), default=0)
    for col in cols:
        height = sum(nodes[i].h + nodes[i].note_h + GAP_Y for i in col)
        for nid in col:
            nodes[nid].y += (total - height) / 2
    routes, longs = [], []
    for e in edges:
        a, b = nodes[e["from"]], nodes[e["to"]]
        if abs(a.stage - b.stage) > 1:
            longs.append(e)
        elif a.stage < b.stage:
            routes.append((e, [(a.x + W, a.y + a.h / 2), (b.x, b.y + b.h / 2)]))
        elif a.stage > b.stage:
            routes.append((e, [(a.x, a.y + a.h / 2), (b.x + W, b.y + b.h / 2)]))
        else:
            down = a.y < b.y
            if (a.note_h if down else b.note_h):
                x = a.x + W + 14 + 8 * sum(1 for r in routes if len(r[1]) == 4)
                p, q = (a.x + W, a.y + a.h - 10), (b.x + W, b.y + b.h - 10)
                routes.append((e, [p, (x, p[1]), (x, q[1]), q]))
            else:
                routes.append((e, [(a.x + W / 2, a.y + (a.h if down else 0)),
                                   (b.x + W / 2, b.y + (0 if down else b.h))]))
    floor = max((n.y + n.h + n.note_h for n in nodes.values()), default=TOP) + 30
    ceil = min((n.y for n in nodes.values()), default=TOP) - 18
    side = {}
    for e in longs:
        a = nodes[e["from"]]
        vx = a.x + (W + 15 if a.stage < nodes[e["to"]].stage else -15)
        mid = a.y + a.h / 2
        cost = {}
        for name, end in (("down", floor), ("up", ceil)):
            cost[name] = sum(1 for _, pts in routes for u, v in segs(pts) if cross((vx, mid), (vx, end), u, v))
        side[e["from"] + ">" + e["to"]] = "up" if cost["up"] < cost["down"] and ceil >= TOP - 40 else "down"
    count = {"down": 0, "up": 0}
    for e in longs:
        count[side[e["from"] + ">" + e["to"]]] += 1
    seen = {"down": 0, "up": 0}
    for e in longs:
        a, b = nodes[e["from"]], nodes[e["to"]]
        sd = side[e["from"] + ">" + e["to"]]
        k = seen[sd]
        seen[sd] += 1
        right = a.stage < b.stage
        cy = floor + 16 * k if sd == "down" else ceil - 12 * k
        off = 10 + 9 * (count[sd] - 1 - k)
        best = None
        for d1, d2 in [(0, 0), (-16, -16), (16, 16), (-16, 16), (16, -16), (0, -16), (0, 16), (-16, 0), (16, 0)]:
            p = (a.x + W, a.y + a.h / 2 + d1) if right else (a.x, a.y + a.h / 2 + d1)
            q = (b.x, b.y + b.h / 2 + d2) if right else (b.x + W, b.y + b.h / 2 + d2)
            x1 = p[0] + (off if right else -off)
            x2 = q[0] - (off if right else -off)
            pts = [p, (x1, p[1]), (x1, cy), (x2, cy), (x2, q[1]), q]
            hits = sum(1 for _, other in routes for u, v in segs(other) for c, d in segs(pts) if cross(c, d, u, v))
            if best is None or hits < best[0]:
                best = (hits, pts)
        routes.append((e, best[1]))
    return routes


def cross(a, b, c, d):
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 1e-9) - (v < -1e-9)
    if {a, b} & {c, d}:
        return False
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def segs(pts):
    return list(zip(pts, pts[1:]))


def stats(nodes, routes):
    crossings = sum(1 for i, r in enumerate(routes) for s in routes[i + 1:]
                    for a in segs(r[1]) for b in segs(s[1]) if cross(a[0], a[1], b[0], b[1]))
    through = 0
    for e, pts in routes:
        for n in nodes.values():
            if n.id in (e["from"], e["to"]):
                continue
            hit = False
            for p, q in segs(pts):
                for k in range(1, 30):
                    x, y = p[0] + (q[0] - p[0]) * k / 30, p[1] + (q[1] - p[1]) * k / 30
                    if n.x < x < n.x + W and n.y < y < n.y + n.h + n.note_h:
                        hit = True
                        break
            through += hit
    return crossings, through


def search(nodes, edges, stages):
    cols = [[n.id for n in nodes.values() if n.stage == s] for s in range(len(stages))]

    def score(c):
        r = layout(nodes, edges, c)
        cr, th = stats(nodes, r)
        return th * 100 + cr * 10, sum(abs(b[1] - a[1]) for _, pts in r for a, b in segs(pts))

    best, stop, improved = score(cols), time.time() + 8, True
    while improved and time.time() < stop and best[0]:
        improved = False
        for ci in range(len(cols)):
            for i in range(len(cols[ci])):
                for j in range(len(cols[ci])):
                    if i != j:
                        cand = [list(c) for c in cols]
                        cand[ci].insert(j, cand[ci].pop(i))
                        s = score(cand)
                        if s < best:
                            best, cols, improved = s, cand, True
    if best[0] == 0:
        for ci in range(len(cols)):
            for i in range(len(cols[ci])):
                for j in range(len(cols[ci])):
                    if i != j:
                        cand = [list(c) for c in cols]
                        cand[ci].insert(j, cand[ci].pop(i))
                        s = score(cand)
                        if s < best:
                            best, cols = s, cand
    return cols


def draw(flow):
    nodes = {d["id"]: Node(d) for d in flow["nodes"]}
    edges = [e for e in flow["edges"] if e["from"] in nodes and e["to"] in nodes]
    cols = search(nodes, edges, flow["stages"])
    routes = layout(nodes, edges, cols)
    els = [text(60, 36, flow["title"], 28)]
    legend = [("model step", "dashed", INK), ("code step", "solid", INK), ("external service", "dashed", GREY),
              ("store", "solid", INK), ("person", "solid", INK)]
    lx = 60
    if any(n.d.get("status") for n in nodes.values()):
        legend += [("fails a gate", "solid", RED), ("needs work", "solid", AMBER)]
    for label, style, color in legend:
        els.append(base("rectangle", lx, 92, 26, 16, strokeStyle=style, strokeColor=color,
                        roundness={"type": 3} if label == "store" else None))
        els.append(text(lx + 34, 89, label, 15, HAND, GREY))
        lx += 60 + len(label) * 8.4
    for ci, name in enumerate(flow["stages"]):
        els.append(text(60 + ci * (W + GAP_X), 140, name.upper(), 14, MONO, GREY))
        els.append(base("line", 60 + ci * (W + GAP_X), 162, W, 0, points=[[0, 0], [W, 0]], strokeColor=FAINT,
                        strokeWidth=1))
    box = {}
    for n in nodes.values():
        k, st = n.d["kind"], n.d.get("status")
        color = {"fail": RED, "warn": AMBER}.get(st, GREY if k == "service" else INK)
        rect = base("rectangle", n.x, n.y, W, n.h, strokeColor=color, backgroundColor="#ffffff", roughness=1,
                    strokeWidth=2.5 if st == "fail" else 2, strokeStyle="dashed" if k in ("model", "service") else "solid",
                    roundness={"type": 3} if k in ("store", "input", "output") else None, id=f"node-{n.id}")
        box[n.id] = rect
        els.append(rect)
        if k == "person":
            els.append(base("rectangle", n.x + 5, n.y + 5, W - 10, n.h - 10, strokeColor=color, roughness=1))
        tag = {"model": "MODEL", "service": "EXTERNAL", "store": "STORE", "person": "PERSON", "code": "CODE",
               "input": "INPUT", "output": "OUTPUT"}[k]
        els.append(text(n.x + W - PAD - len(tag) * 7.2, n.y + 9, tag, 12, MONO, GREY))
        y = n.y + 28
        for ln in n.label:
            els.append(text(n.x + PAD, y, ln, 19, HAND, color if st else INK))
            y += 24
        for ln in n.sub:
            els.append(text(n.x + PAD, y, ln, 13, HAND, GREY))
            y += 17
        if st == "ok":
            els.append(text(n.x + W - 26, n.y + n.h - 26, "✓", 18, HAND, GREEN))
        y = n.y + n.h + 8
        for ln in n.notes:
            els.append(text(n.x + 4, y, ln, 13, MONO, RED if st == "fail" else AMBER))
            y += 17
    for e, pts in routes:
        p, q = pts[0], pts[-1]
        arrow = base("arrow", p[0], p[1], max(x for x, _ in pts) - min(x for x, _ in pts),
                     max(y for _, y in pts) - min(y for _, y in pts), points=[[x - p[0], y - p[1]] for x, y in pts],
                     strokeStyle=e.get("style", "solid"), strokeColor=INK, endArrowhead="arrow", startArrowhead=None,
                     lastCommittedPoint=None, elbowed=False,
                     startBinding={"elementId": box[e["from"]]["id"], "focus": 0, "gap": 1},
                     endBinding={"elementId": box[e["to"]]["id"], "focus": 0, "gap": 1})
        els.append(arrow)
        box[e["from"]]["boundElements"].append({"id": arrow["id"], "type": "arrow"})
        box[e["to"]]["boundElements"].append({"id": arrow["id"], "type": "arrow"})
        if e.get("label"):
            a, b = segs(pts)[len(pts) // 2 - 1] if len(pts) > 2 else (p, q)
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            w = len(e["label"]) * 7.2
            if abs(b[0] - a[0]) < 1:
                els.append(text(mx + 6, my - 8, e["label"], 12, MONO, GREY))
            else:
                at = lambda x: a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
                top = min(at(max(min(a[0], b[0]), mx - w / 2)), at(min(max(a[0], b[0]), mx + w / 2)))
                els.append(text(mx - w / 2, top - 20, e["label"], 12, MONO, GREY))
    cr, th = stats(nodes, routes)
    return els, {"boxes": len(nodes), "arrows": len(routes), "crossings": cr, "through": th}


def svg(els, path):
    """Quick SVG preview for a visual check."""
    w = max(e["x"] + e["width"] for e in els) + 60
    h = max(e["y"] + e["height"] for e in els) + 60
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" style="background:#fff">',
           '<defs><marker id="a" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" '
           'orient="auto"><path d="M0,0L10,5L0,10" fill="none" stroke="#1e1e1e"/></marker></defs>']
    dash = {"dashed": "8 6", "dotted": "2 5", "solid": "none"}
    for e in els:
        st = f'stroke="{e["strokeColor"]}" stroke-width="{e["strokeWidth"]}" stroke-dasharray="{dash[e["strokeStyle"]]}"'
        if e["type"] == "rectangle":
            fill = e["backgroundColor"] if e["backgroundColor"] != "transparent" else "none"
            out.append(f'<rect x="{e["x"]:.1f}" y="{e["y"]:.1f}" width="{e["width"]:.1f}" height="{e["height"]:.1f}" '
                       f'rx="{12 if e.get("roundness") else 0}" fill="{fill}" {st}/>')
        elif e["type"] in ("line", "arrow"):
            pts = " ".join(f'{e["x"] + px:.1f},{e["y"] + py:.1f}' for px, py in e["points"])
            mk = ' marker-end="url(#a)"' if e["type"] == "arrow" else ""
            out.append(f'<polyline points="{pts}" fill="none" {st}{mk}/>')
        elif e["type"] == "text":
            fam = "Menlo,monospace" if e["fontFamily"] == MONO else "'Comic Sans MS',cursive"
            out.append(f'<text x="{e["x"]:.1f}" y="{e["y"] + e["fontSize"]:.1f}" font-size="{e["fontSize"]}" '
                       f'font-family="{fam}" fill="{e["strokeColor"]}" xml:space="preserve">'
                       f'{e["text"].replace("&", "&amp;").replace("<", "&lt;")}</text>')
    out.append("</svg>")
    open(path, "w").write("\n".join(out))


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] in ("-h", "--help"):
        sys.exit(USAGE)
    flow = json.load(open(a[0]))
    ids = {n["id"] for n in flow["nodes"]}
    bad = [f"edge {e['from']} -> {e['to']}: unknown node" for e in flow["edges"] if e["from"] not in ids or e["to"] not in ids]
    bad += [f"node {n['id']}: stage {n['stage']} out of range" for n in flow["nodes"] if not 0 <= n["stage"] < len(flow["stages"])]
    bad += [f"node {n['id']}: kind {n['kind']} unknown" for n in flow["nodes"] if n["kind"] not in
            ("input", "model", "code", "store", "service", "person", "output")]
    if bad:
        sys.exit("flow.json problems:\n  " + "\n  ".join(bad))
    els, st = draw(flow)
    with open(a[1], "w") as f:
        json.dump({"type": "excalidraw", "version": 2, "source": "agent-flow", "elements": els,
                   "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}}, f, indent=1)
    if "--svg" in a:
        svg(els, re.sub(r"\.excalidraw$", "", a[1]) + ".svg")
    print(f"Wrote {a[1]}: {st['boxes']} boxes, {st['arrows']} arrows | arrows through boxes {st['through']}, "
          f"arrow crossings {st['crossings']}")


if __name__ == "__main__":
    main()
