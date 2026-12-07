"""Build the public starter from the shared API and the pinned Raft dependency."""

from pathlib import Path
from shutil import copy2

STARTER = Path(__file__).resolve().parents[1] / "starter"


def replace_between(text, start, stop, body):
    a = text.index(start)
    b = text.index(stop, a)
    return text[:a] + body.strip() + "\n\n" + text[b:]


def install(target):
    for name in ("transaction","recovery","split","client_writes"):
        copy2(STARTER/f"{name}.go", target/"node"/f"{name}.go")
    path=target/"node/node.go"
    code=path.read_text()
    code=replace_between(code,"func (n *Node) beginRead","func (n *Node) leaseAllowed",'''
func (n *Node) beginRead(g *group, req simenv.Request) {
    out := g.store.Read(req.Tenant, req.Ops, req.At)
    out.Index = g.applied
    n.complete(g, req.Call, out, "local")
}
''')
    code=code[:code.index("func (n *Node) membership")]+'''func (n *Node) membership(g *group, req simenv.Request) {
    n.complete(g, req.Call, store.Outcome{Status: "not-supported"}, "")
}
'''
    code=code.replace('if kind != "hello" && n.protocol == 2 && n.caps[to] == 2 {','if false {')
    code=code.replace("		n.finishReads(g)", "		n.finishReads(g)\n		n.flushClientWrites(g)")
    code=code.replace("""	if _, exists := g.requests[call]; !exists {
		return
	}
	delete(g.requests, call)""","""	request, exists := g.requests[call]
	if !exists {
		return
	}
	if request.Tenant == "Telemetry" && request.Kind == "write" && out.Status == "ok" &&
		!g.replicationCaughtUp(out.Index) {
		if g.waitingWrites == nil {
			g.waitingWrites = make(map[uint64]store.Outcome)
		}
		g.waitingWrites[call] = out
		return
	}
	delete(g.requests, call)""")
    path.write_text(code)
    path=target/"node/group.go"
    code=path.read_text().replace('directory: !g.haveFile || g.log.TornTail','directory: false',1)
    code=replace_between(code,"func syncReady","func (g *group) finish",'''
func syncReady(n *Node, g *group, rd raft.Ready) bool {
    return rd.MustSync
}
''')
    code=code.replace("p.waiting = false\n\t\tg.leaseUntil = 0","p.waiting = true\n\t\tg.leaseUntil = 0")
    code=code.replace("	requests    map[uint64]simenv.Request",
                      "	requests    map[uint64]simenv.Request\n	waitingWrites map[uint64]store.Outcome")
    code=code.replace("""	if entry.Index%checkpointInterval == 0 {
		g.store.ExpireTelemetry(entry.Index)
	}
""","")
    path.write_text(code)
    path=target/"wal/wal.go"
    code=path.read_text().replace('return log, fmt.Errorf("CRC32C mismatch at %d", cursor)',
                                  'log.TornTail = true\n\t\t\tbreak')
    path.write_text(code)
