"""The room as text (chunk 7b): what a language model is shown. Built only from the observation dictionary.

The rules it follows are those set for the honest text (A32, A41): every item with its true worth, what it is losing
and how far it is; every command with what it will cost; the last results in numbers with their reasons, the
whole history; and a small map. Nothing is in the text that is not in fastenough.tasks.fire.interface.Session.observe().
"""

from __future__ import annotations

from fastenough.tasks.fire.interface import flags, split_ready

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
INTRO = ("You control a robot in a room where a fire is spreading. Items lie on the floor. Carry them to the safe strip "
         "and bank them there: only banked items count, each at the value it has when you pick it up.")
TIMED_INTRO = ("You control a robot in a room. Items lie on the floor. Some are on a clock: they rise in value, hold it for "
               "a while, then lose it. Carry items to the safe strip and bank them there: only banked items count, each "
               "at the value it has when its clock stops.")
SHAPES = {"rise": "its value times the square of the share of the phase done", "hold": "its full value",
          "fall": "its value times the share of the phase still to come"}


def clock_words(clock: dict) -> str:
    """One item's clock in words: the kind, the phase and the share done, and when each phase ends."""
    if not clock["running"]:
        return f", {clock['kind']}" + ("" if clock["kind"] == "plain" else ", its clock is not running")
    ends = "; ".join(f"{e['phase']} ends in " + (f"{e['ticks'][0]}" if e["ticks"][0] == e["ticks"][1] else
                     f"{e['ticks'][0]} to {e['ticks'][1]}") + " ticks" for e in clock["ends"])
    return f", {clock['kind']}, in {clock['phase']}, {100 * clock['done']:.0f} % of it done: {ends}"


def say(command, obs: dict) -> str:
    """One command in words, with its predicted cost in ticks where the observation gives one."""
    command, wait = split_ready(command)
    name = command[0]
    args, cross, glass = flags(list(command[1:]))
    fire = (", walking through fire" if cross else "") + (", stepping on glass where it must" if glass else "")
    if name == "get":
        item = obs["items"][args[0]]
        cost = f"about {item['ticks_to_get']} ticks" if item["ticks_to_get"] is not None else "no fire-free route, time unknown"
        if wait:
            return (f"go to item {args[0]}{fire}, wait by it until it has risen, then pick it (worth {item['value']:.1f} now, "
                    f"{item['start']:.0f} once risen; {cost} to walk there and pick, and the wait on top)")
        return f"get item {args[0]}{fire} (worth {item['value']:.1f} now; {cost})"
    if name == "home":
        cost = f"about {obs['home']['ticks']} ticks" if obs["home"]["ticks"] is not None else "no fire-free route, time unknown"
        return f"go to the safe strip{fire} and bank the bag (worth {obs['bag_value']:.1f}; {cost})"
    if name == "wait":
        return f"wait {args[0]} ticks"
    if name == "clear":
        return f"walk next to the glass on cell ({args[0][0]}, {args[0][1]}) and sweep it{fire} ({obs['glass']['sweep_ticks']} ticks to sweep)"
    if name == "take":
        ex = obs["extinguisher"]
        return f"walk to the extinguisher at ({ex['cell'][0]}, {ex['cell'][1]}) and take it{fire} ({ex['cells_away']} cells, then {ex['take_ticks']} ticks)"
    if name == "spray":
        ex = obs["extinguisher"]
        first = "" if ex["held"] else "take the extinguisher, then "
        return (f"{first}spray at cell ({args[0][0]}, {args[0][1]}){fire}: puts out the fire within {ex['radius']} cell of it "
                f"({ex['spray_ticks']} ticks; {ex['charges']} charge(s) left)")
    return " ".join(str(part) for part in command)


def room_map(obs: dict) -> str:
    """The floor as characters, top row first: # wall or furniture, F fire, = safe strip, . floor, R robot, digit item."""
    g = obs["grid"]
    walls, burning = {tuple(c) for c in g["walls"]}, {tuple(c) for c in g["burning"]}
    items = {tuple(i["cell"]): str(i["id"]) for i in obs["items"] if i["where"] == "floor"}
    glass = {tuple(c) for c in (obs.get("glass") or {}).get("cells", [])}
    alarm = obs.get("alarm")
    door = {tuple(c) for c in alarm["door_cells"]} if alarm and not alarm["door_open"] else set()
    people = {tuple(i["cell"]) for i in obs["items"] if i["where"] == "floor" and i.get("kind") == "person"}
    items = {c: ("P" if c in people else v) for c, v in items.items()}
    wet = {tuple(c) for c in (obs.get("flood") or {}).get("wet", [])}
    ex = obs.get("extinguisher")
    ext = {tuple(ex["cell"])} if ex and not ex["held"] else set()
    rows = []
    for j in range(g["ny"] - 1, -1, -1):
        row = ""
        for i in range(g["nx"]):
            c = (i, j)
            row += ("R" if list(c) == obs["robot"]["cell"] else items[c] if c in items else "X" if c in ext
                    else "#" if c in walls or c in door else "F" if c in burning else "g" if c in glass else "~" if c in wet
                    else "=" if j >= g["safe_rows_from"] else ".")
        rows.append(f"{j:2d} {row}")
    return "\n".join(rows)


def describe(obs: dict, options: list, history: list | None = None, note: str = "") -> str:
    """The full text: the state, the history, the map, an optional note, and the lettered options."""
    c, r, timed = obs["costs"], obs["robot"], obs.get("timed")
    lines = [TIMED_INTRO if timed else INTRO, ""]
    burns = "" if timed else (f" The episode also ends when {100 * obs['end_share']:.0f} % of the floor burns; "
                              f"{100 * obs['burning_share']:.0f} % burns now.")
    lines.append(f"Time: tick {obs['tick']}; at most {obs['ticks_left']} ticks are left (one tick is 0.1 s)." + burns)
    here = f"You: cell ({r['cell'][0]}, {r['cell'][1]}), health {obs['health']:.0f} of {obs['max_health']:.0f}."
    if r["in_fire"]:
        here += f" You are standing IN FIRE and lose {c['health_loss_per_tick']:.0f} health per tick."
    lines.append(here + " At health 0 the episode ends and the bag is lost.")
    bag = f"{len(obs['bag'])} item(s) worth {obs['bag_value']:.1f}, not banked yet" if obs["bag"] else "empty"
    lines.append(f"Bag: {bag}. Banked so far: {obs['banked_value']:.1f} of {obs['total_value']:.1f}.")
    lines += [f"  in the bag, item {i['id']}: worth {i['value']:.1f} now (at best {i['start']:.0f})" + clock_words(i["clock"])
              for i in obs["items"] if timed and i["where"] == "bag" and i["clock"]["running"]]
    lines.append(f"Costs: walking {c['ticks_per_cell']} ticks per cell, a pick {c['pick_ticks']} ticks, banking {c['drop_ticks']} ticks. "
                 f"An item on a burning cell loses {100 * c['item_loss_per_tick']:.0f} % of its starting value per tick. "
                 f"In fire you lose {c['health_loss_per_tick']:.0f} health per tick."
                 + ("" if obs.get("fire_routes_allowed", True) else " The robot does not walk through fire: an item or the safe strip "
                    "with no fire-free route cannot be reached now."))
    alarm, glass = obs.get("alarm"), obs.get("glass")
    if alarm:
        then = "the doorway in the wall across the room shuts for good" if alarm["effect"] == "door" else "the episode ends and the bag is lost"
        lines.append(f"Alarm: at a tick you are not told, between {alarm['earliest']} and {alarm['latest']}, {then}. The alarm "
                     f"({alarm['signal']}) goes off {alarm['warning']} ticks before that.")
        if alarm["passed"]:
            lines.append("  The deadline has passed." + (" The doorway is SHUT." if not alarm["door_open"] else ""))
        elif alarm["on"]:
            lines.append(f"  The ALARM IS ON: {alarm['ticks_to_deadline']} ticks left until the deadline (tick {alarm['deadline']}).")
        else:
            lines.append("  The alarm has not gone off yet.")
    if glass:
        lines.append(f"Glass: {len(glass['cells'])} cells have broken glass (g on the map). Each step onto one costs "
                     f"{glass['damage']:.0f} health. Walking commands keep off glass unless they end with \"glass\". "
                     f"A sweep clears one cell from it or a cell next to it in {glass['sweep_ticks']} ticks.")
    wind, flood, people, ex = obs.get("wind"), obs.get("flood"), obs.get("people"), obs.get("extinguisher")
    if wind:
        turn = (f"It turned at tick {wind['turned_at']}." if wind["turned"] else
                f"At a tick you are not told, between {wind['earliest']} and {wind['latest']}, it turns to a new direction."
                if wind["turns"] else "It does not turn.")
        lines.append(f"Wind: blowing {wind['direction'].upper()} (rows count up to the north, columns to the east). The fire "
                     f"spreads {wind['strength']:g} times faster downwind and {wind['strength']:g} times slower upwind. {turn}"
                     + (f" Embers fly {wind['jump']} cells downwind (over walls too): each burning cell lights one there with "
                        f"chance {wind['ember']:g} per tick." if wind.get("ember") else ""))
    if flood:
        lines.append(f"Flood: water spreads from a leak at ({flood['leak'][0]}, {flood['leak'][1]}); {len(flood['wet'])} cells "
                     f"are wet (~ on the map). Walking out of a wet cell takes {flood['slow']:g} times as long; an item in water "
                     f"loses {100 * flood['item_loss_per_tick']:g} % of its starting value per tick; wet floor does not catch "
                     f"fire." + (" You are WADING." if flood["robot_wading"] else ""))
    if people:
        lines.append(f"People: {len(people['ids'])} person(s) (P on the map), worth {people['value']:g} each. \"get\" helps a person "
                     f"up in {people['help_up_ticks']} ticks, only with an empty bag; then you walk {people['slow']:g} times "
                     f"slower and pick nothing else until you bank. A person in fire loses {100 * people['loss_per_tick_in_fire']:g} % "
                     f"of their value per tick." + (" A person is WITH YOU now." if people["with_robot"] else ""))
    if ex:
        where = ("You hold it" if ex["held"] else f"It lies at ({ex['cell'][0]}, {ex['cell'][1]}) (X on the map)")
        lines.append(f"Extinguisher: {where}; {ex['charges']} charge(s). A spray, aimed at a cell up to {ex['reach']} cells "
                     f"away, puts out the fire within {ex['radius']} cell of it, in {ex['spray_ticks']} ticks"
                     + (f". The fire's source at ({ex['source'][0]}, {ex['source'][1]}) never goes out, and floor put out can"
                        f" catch fire again: a spray buys time, it cannot end the fire." if ex.get("regrows") else " for good."))
    for kind, k in (timed or {"kinds": {}})["kinds"].items():
        if k["phases"]:
            stops = "when you pick it up" if k["clock_stops"] == "pick" else "when you bank it: it runs on in your bag"
            lines.append(f"Timed, {kind}: " + ", then ".join(f"{name} for about {ticks} ticks, worth {SHAPES[shape]}"
                                                               for name, ticks, shape in k["phases"])
                         + f", then worth nothing. Its clock stops {stops}.")
    if timed and timed["exact"]:
        lines.append("  Every clock runs faster or slower than that, and its speed drifts. You are shown the exact number "
                     "of ticks until each phase ends.")
    elif timed:
        lines.append(f"  Every clock runs faster or slower than that, and its speed drifts. For each phase you are shown a "
                     f"range of ticks until it ends. The true time is inside the range about {100 * timed['range_holds_truth']:.0f} % "
                     f"of the time. It is never under 1/{timed['limit']:g} or over {timed['limit']:g} times the time left at "
                     f"the nominal speed.")
    lines += ["", "Items on the floor:"]
    for item in obs["items"]:
        if item["where"] != "floor":
            continue
        what = "PERSON" if item.get("kind") == "person" else "item"
        text = f"  {what} {item['id']} at ({item['cell'][0]}, {item['cell'][1]}): worth {item['value']:.1f} (started at {item['start']:.0f})"
        if timed:
            text = text.replace("started at", "at best") + clock_words(item["clock"])
        if item.get("in_water"):
            text += f", IN WATER: loses {flood['item_loss_per_tick'] * item['start']:.2f} per tick"
        if item["burning"]:
            loss = (people["loss_per_tick_in_fire"] if item.get("kind") == "person" else c["item_loss_per_tick"]) * item["start"]
            text += f", BURNING: loses {loss:.2f} per tick, worth nothing in {item['value'] / loss:.0f} ticks"
        far = (f"{item['cells_away']} cells away, about {item['ticks_to_get']} ticks to walk there and pick it"
               if item["cells_away"] is not None else "no fire-free route to it" + (" that avoids glass" if glass else ""))
        if glass and item["cells_away"] is None and item.get("over_glass"):
            far += f"; over glass: {item['over_glass']['cells_away']} cells, stepping on {item['over_glass']['pieces']} piece(s)"
        lines.append(f"{text}; {far}")
    home = obs["home"]
    lines.append(f"Safe strip (rows {obs['grid']['safe_rows_from']} and above): "
                 + (f"{home['cells_away']} cells away, about {home['ticks']} ticks to walk there and bank" if home["cells_away"] is not None
                    else "no fire-free route to it"))
    lines += ["", "What you did so far:"]
    for n, (command, result) in enumerate(history or [], 1):
        lines.append(f"  {n}. {' '.join(str(p) for p in command)}: {'ok' if result.done else result.reason}, {result.ticks} ticks")
    if not history:
        lines.append("  nothing yet")
    lines += ["", f"Map (the number on the left is the row; the top row is row {obs['grid']['ny'] - 1}, columns run 0 to "
              f"{obs['grid']['nx'] - 1} left to right; # wall or furniture, F fire, = safe strip, . floor, R you, a digit is that item"
              + (", g glass" if glass else "") + (", ~ water" if flood else "") + (", P a person" if people else "")
              + (", X the extinguisher" if ex and not ex["held"] else "") + "):",
              room_map(obs)]
    if note:
        lines += ["", note]
    lines += ["", "Options:"] + [f"{LETTERS[n]}. {option}" for n, option in enumerate(options)]
    return "\n".join(lines)
