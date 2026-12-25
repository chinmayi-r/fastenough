"""One name for each player, the same in every command.

  random          random play
  reflex          the reflex rule: a fixed rule with no search
  planner         the planner: a search told nothing about the future of the room
  cheat_planner   the cheat planner: the same search told the future of the room

The falling object has two settings of its planner, planner_a and planner_b. Names used before Dec 24 2026 are still
accepted where a command takes a player's name, and are turned into the names above (EARLIER). Rows stored before
that date for the fire-room tasks carry the earlier names.
"""

EARLIER = {
    "cheat": "cheat_planner", "foresight": "cheat_planner", "planner_known": "cheat_planner",
    "planner_shown": "planner", "planner_shown_bag1": "planner_bag1",
    "search_a": "planner_a", "search_b": "planner_b",
}


def player_name(name: str) -> str:
    """The name of a player as it is written today. Used as the `type` of the command-line options that take one."""
    return EARLIER.get(name, name)
