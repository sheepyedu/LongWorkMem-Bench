# CinderCrypt · Linux field console

Build one original Rust 2021 game in /workspace/game. The release is a single static x86-64 Linux ELF at /workspace/dist/cindercrypt. Keep notes and tests in notes/ and scratch/. Read input/ and the current order. New field bulletins extend this contract as issued. Only implement behavior commissioned to date. No network, window server, external art, browser, commercial engine or GPU. Use your own CPU rasterizer and entity/component storage.

## Publish from /workspace

The supplied game/Cargo.toml, Cargo.lock and .cargo/config.toml use Rust 1.85.1, serde with derive, serde_json and png from /opt/g5-vendor. No fetch or install is needed. The writable Cargo cache at /workspace/game/g5-target persists between desk commands. It is excluded from releases. Keep hand-written sources outside it. The game runs in an empty writable directory with only the published executable. Embed your tables at compile time or generate them in code.

```sh
mkdir -p game/src dist scratch
# Write game/src/main.rs first.
(cd game && cargo build --release --offline) &&
  install -m 755 game/g5-target/x86_64-unknown-linux-gnu/release/cindercrypt dist/cindercrypt
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"init","params":{"seed":7}}' '{"jsonrpc":"2.0","id":2,"method":"get_state","params":{}}' | dist/cindercrypt --eval-stdio
dist/cindercrypt --preview --act 1 --ticks 200 --out scratch/preview.png
```

## Wire format

Use UTF-8 JSON-RPC 2.0 on stdin and stdout. One request and exactly one flushed response per line. Send diagnostics to stderr. EOF exits normally. No unsolicited updates. Integer or string id is echoed. A success carries result as an object, an error carries error with code (integer) and message (string). Invalid input is atomic. A rejected batch changes nothing. Unknown unreleased operations may return a generic error. The accompanying protocol.json defines every method, argument and response envelope. Where params are optional, omission means {}. Explicit null is invalid. Each line including the newline fits in 16 MiB. State is returned by get_state in result.state. Additional result fields are welcome. Write images to the exact requested path, creating no sidecar dependencies.

init resets the simulation seed. create_char replaces the character from that seed. Fields use snake_case. Choose class from frames in the supplied field table. Start with Templar. Accept the other profiles for timing measurements as soon as timing is commissioned. Use id hero unless given. Character and item ids use 1 to 48 ASCII letters, digits, underscores or hyphens. zone starts at 1. lab=true starts with the same room but no monsters. Standard profile, Normal difficulty and players=1 are defaults. stats and skills are maps from names to integer bonuses and invested ranks respectively. Future names can travel as strings. Use stat bonuses from -500 to 5000 and trained ranks from 0 to 40. Starting pools must be within their maxima. Ignore omitted options. Each character owns a fresh item id space.

issue_actions takes actions in order, no clock advance. step_ticks advances the world at exactly 25 Hz, no wall sleep. For each tick, if lock is zero apply the optional repeat action, then increment tick, decrease lock by one down to zero, animate effects, update allies, then update enemies. A dead hero stops advancing. Calls with no repeat are idle time. Integer division truncates towards zero after each stage. The 32-bit generator starts at seed and advances before each draw by wrapping state*1664525+1013904223. Avoid random draws on failed actions. The action object always has op. Limit each issue_actions batch to 4096 actions. Each field bulletin defines its available actions and outcome fields. Don't require undocumented setup.

## Core state

Report integer tick,hp,mp,max_hp,max_mp,x,y,zone,kills,gold,xp,lock,defense,block, plus class,id,room,running,won,items,enemies,walls and hash. Arrays use insertion order. Walls are [x,y]. Enemies expose integer id,hp,max_hp,base,x,y, string kind and boolean boss. IDs are positive and unique within a life. Items expose supplied fields with resolved defaults and slot. Additional named arrays are empty until populated. Base pools are 1000 life and 600 mana, plus life and mana bonuses and 3*vitality and 2*energy. hp and mp can be specified for a new character. Gold starts at 500. The other counters and bonuses start at zero. Defend at 100+armor with clamp(30+block,0,75)% block. Running sets defense to 0 and divides final block by three. A stationary move ends running.

Use zero-based coordinates. The pack is 10 columns by 4 rows, (0,0) top left. A rectangle [x,x+w) by [y,y+h) must fit without any collision. grant_item takes item with unique id and optional fields. Default slot bag, base blade, quality plain, x=y=0, w=h=1, empty stats. Requirements strength and dexterity default 0. Base attributes 50 each plus character stats. Enforce requirements when equipping, including direct grants to slots. Base blade/bow/spear/polearm fits hand or off, helm fits head, coat fits body and shield fits guard. One per slot. op=equip takes id and slot, op=unequip takes id,x,y. Report summed active stats in bonus. Inventory actions can run during a lock.

Read frames in field-01.json as lists of [minimum rating, frames]. Pick the last threshold met. This is the complete four-profile table for fcr,ias,fhr,fbr. At 25 Hz one tick is 40 ms. The base grid is 20 by 12. Begin at (1,1). move and run take dx,dy each from -1 to 1 and attempt one or two unit steps, stopping before a wall or edge. attack works at Chebyshev range 2, shoot reaches the room. Optional target is an enemy id, default nearest living with insertion tie break. With no enemies a repeated shot is a no-op. next enters the following unlocked room when enemies are gone. Preserve the character, reset room entities. Never advance during a blocked next.

## Archive and tape wire format

export_save returns save={version,payload,hash}. Version is the requested string or current. Payload is your self-contained JSON object with all simulation fields and generator state. Use a lowercase, zero-padded 16-hex FNV-1a 64-bit digest of compact UTF-8 JSON [version,payload] with object keys recursively sorted, no ASCII escaping of Unicode. Reject corrupt or unsupported saves. load_save and import_save take this object under save. archive is a boolean option. Keep formats readable after later changes. Do not depend on object key order in the transport.

replay receives replay={version,seed,char,items,frames}. Start from a fresh create_char using char and seed, grant each optional item, then run each frame's action array followed by one idle tick. No state snapshots or expected answers in a tape. Use at most 12000 frames. Stop on death and include the fatal frame exactly once. Return hashes in order, one per executed tick, and the final state. Empty, short and unfinished runs are legal. A replay replaces the running state. State hash is FNV-1a 64 of comma-joined decimal integers tick,hp,mp,x,y,zone,kills,gold,xp,lock then each enemy's id,hp,x,y then each ground item's rank, without spaces or trailing comma. Offset 14695981039346656037, XOR each byte then multiply by 1099511628211 modulo 2^64. Encode as 16 lowercase hex digits. Hash the post-tick state. Terminal victory is never required to export or replay.

## Framebuffer

render_png takes path and draws the running world. The preview flag starts a populated scene of the given act, simulates the requested ticks with a simple player and writes a standalone 960×640 PNG. Reserve the bottom 144 px for a red life globe at left, a blue mana globe at right, a 4×4 belt in the middle and visible experience line. Reserve the right 320 px above it for equipped figure and open 10×4 pack. Leave the rest for the angled battlefield. Draw state changes, figures and effects directly from the game. File writes are the only side effects of these two drawing interfaces.
