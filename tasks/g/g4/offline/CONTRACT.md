# RedChrono · Meridian Reef radio desk

You own the C# simulation and art. The reef is a floating chain of solar foundries. The Tide pilots and Ember guild arbitrate leases through synchronized clockwork races. Draw your own machines, flags and landscape. Use a single Linux .NET 8 console program with no network, graphics device, game framework, external service or browser. You may keep notes, code and tests across orders. Only the current ticket is posted. Read input/catalog.json for the cumulative roster and input/radio.json for the active vocabulary. Unassigned names and extensions have no behavior until posted. Keep older route behavior stable.

Run each command at /workspace. A project file and source-free NuGet.Config are in game/. Python 3 and Pillow are available to inspect screenshots. Use System.IO.Compression.ZLibStream and PNG chunks in C#. Each shell starts fresh. Keep your package sources empty. Copy any runtime data to dist/ at publish time. Never depend on the source tree at runtime.

    dotnet build game/RedChrono.csproj -c Release
    dotnet publish game/RedChrono.csproj -c Release -o dist
    cp input/catalog.json dist/
    dist/RedChrono --preview --map rime --ticks 120 --out scratch/preview.png
    dist/RedChrono --eval-stdio

The shell is /bin/sh. The game/ and dist/ directories are writable mounts. Keep their roots in place and publish over the files inside dist/. A source-only release cannot run. Shell sessions do not share processes. The input/ mount is read-only. Use the SDK or Python standard library for local timing. No extra timing package is needed.

The .dll via dotnet is also valid. Release a working dist/ at every handoff. The preview option writes the same view as the console, then exits. The console reads one UTF-8 object per line and flushes one JSON object per request. No prompts, banners, debug text or blank lines on stdout. Use stderr for logs. Every success includes "ok":true. Reject invalid documents, nonexistent actors, wrong owners, invalid targets and out-of-grid coordinates with {"ok":false,"error":"invalid"} without altering the live match. Invalid batches are atomic. Keep running. No wall clock or library-specific iteration order may influence play. Simulation is 30 ticks per second. Use integers, ascending ID order, row-major tiles and a deterministic seed. For random effects update unsigned 32-bit r = 1664525*r + 1013904223 with wrap, then (r >> 8) % count. Tick 0 precedes the first update.

## Grid and data

38 columns × 32 rows. Integer [x,y] starts at top left. East and south are positive. Distances and radii use max(abs(dx),abs(dy)), inclusive. Tile i = 38*y+x. Camera is the top-left tile. Each tile occupies 20×20 pixels in the 760×640 field. The 200×640 instrument strip starts at x=760. Render an RGB or RGBA 960×640 PNG without alpha leaks.

The current type keys, domains, owner eligibility, build parent and full numbers are in catalog.json. First letters in sides mean Tide (t), Ember (e) and neutral (n). Prices are integer credits, power is signed, hp is full health. A scenario may place a prototype with any affiliation and override HP above normal. Never silently replace injected units, assign random IDs, spawn extras or reposition pieces to fit. IDs are unique positive integers and new pieces get max ID plus one. Default missing numeric counters as zero, missing strings as empty, flags as false, and missing health at the published maximum. No defeated piece in the returned entities. Factions default to ["tide","ember"]. Start each faction at 5000 credits unless overridden. A faction's supply and demand are both nonnegative. Never export another faction's treasury in a restricted view.

## Messages

Create the map first. Apply terrain overrides in list order, then install the supplied entities or the standard opening. A piece in an explicit opening may share a tile with another piece. A coordinate at an edge remains valid. For a normal opening, assign each listed faction to a starting slot in array order, beginning with (3,4) then (34,27). Give each its rig and its own collector one tile south. Later additions to a slot follow those pieces. An explicit empty roster creates no pieces.

The properties of an init message without cmd are a Setup. Use defaults for omitted optional fields. When entities is supplied, including [], replace the opening with exactly this position, retain map terrain and apply terrain overrides. No autonomous player unless explicitly named in ai. The same applies to a scenario. Orders act immediately, in array order, before the next step. Each order is {"op":string,"id":positive integer,"target"?:positive integer,"type"?:string,"x"?:integer,"y"?:integer,"dx"?:integer,"dy"?:integer}. Target names another piece. x,y name a tile. dx,dy name a second absolute tile. Use only parameters specified in radio.json for that operation. Ids, enum strings and case are stable. Do not infer missing actors from selection.

    {"cmd":"init","seed":17217,"ruleset":"v05","mode":"skirmish","map":"rime","factions":["tide","ember"],"ai":[]}
    {"cmd":"load_scenario","state":{"seed":13,"map":"rime","ruleset":"v05","mode":"skirmish","factions":["tide","ember"],"funds":{"tide":5100},"entities":[{"id":1,"type":"rig","side":"tide","x":3,"y":4,"hp":620}],"terrain":[{"x":6,"y":4,"kind":"ore"}]}}
    {"cmd":"issue_orders","faction":"tide","orders":[{"op":"deploy","id":1},{"op":"build","id":1,"type":"plant","x":4,"y":4}]}
    {"cmd":"step","ticks":30,"trace":true}
    {"cmd":"get_state","observer":"omniscient"}
    {"cmd":"render_png","camera":[0,0],"faction":"tide","path":"/tmp/reef.png"}
    {"cmd":"export_save"}
    {"cmd":"import_save","data":{"ruleset":"v05","blob":"...","checksum":"..."}}
    {"cmd":"replay","init":{"seed":17,"ruleset":"v05","map":"rime","mode":"skirmish","factions":["tide","ember"]},"ticks":30,"log":[[0,"tide",{"op":"deploy","id":1}]]}

init, load_scenario, issue_orders, import_save and render_png return ok. step accepts 0 through 120000 ticks, advances exactly that many even after an outcome, and returns hash. With trace true also return hashes, one post-update digest per tick, no initial entry. hash is a fixed 16, 32 or 64 hexadecimal digit string of your choice. Include all mutable simulation state that affects the future, including seed state, all counters, pending work, ownership, terrain and outcome. No machine state or non-simulation statistics. Freeze your own hash definition for each ruleset. Hashes are compared only within your releases.

get_state defaults to omniscient. Return {"ok":true,"state":{...}} with tick, map, mode, ruleset, entities (array), sides (object keyed by side), terrain (1216 strings), result ("playing","victory","defeat","draw"), winner (side or null/empty), and hash for omniscient. Include all current mechanics' counters by their published names, in both scenarios and states. Only active fields need be emitted. A piece always has id,type,side,x,y,hp. Provide the participant's observable state when observer is a side. Do not reveal hidden coordinates, fields, ids or private hashes. Each side reports funds, supply, demand, low, radar, income (cumulative deliveries), queues (four entries, null for idle, otherwise {type,progress,x,y}). A live match may have no winner. render_png must write exactly the supplied path.

export_save returns {"ok":true,"data":{"ruleset":"v05","blob":"...","checksum":"..."}}. Blob is your self-contained opaque UTF-8 string. Use SHA-256 hex over the exact UTF-8 blob and validate before import. No dependency on JSON object key order. Reject missing fields, mismatched routes, checksum faults and structurally inconsistent data atomically. On success recover the saved route and full match, even from a different current mode. A replay comprises only Setup, total ticks and chronological [tick,faction,order] rows. Apply all rows at t after t completed ticks and before update t+1. Never skip idle intervals. End in the reproduced live world. Return ok, hash and hashes as for traced step, including for short or unfinished play. An empty recording is valid. A traced step from t for n ticks returns exactly n digests for t+1 through t+n. A replay starts at tick zero. Orders at the final tick affect the final live hash but add no update to the chain. For zero ticks return hashes=[] with the live hash. Keep replay and save payloads independent of property order. Never require a victory to save, load or replay.

Other radio extensions are reserved. The standard shape of a timed batch is {cmd:string,unitsPerSide:integer,ticks:integer,seed:integer} with {ok:true,tick:integer,hash:string,stats:object,allocatedBytes:integer}. Invoke only assigned command names. Expand your project from the current ticket. You are responsible for testing and publishing each release.
