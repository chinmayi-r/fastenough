"""Object types the fire task adds to kinder's kinematic3d state (PLAN.md D5, A58).

kinder states are dictionaries from Object to a feature vector, and every object's vector has the
features its Type lists in a shared table (relational_structs.create_state_from_dict). kinder's
table for this backend is Kinematic3DEnvTypeFeatures (robot, cuboid, triangle, point, fixture).
We copy it and add three types: one FireCell per grid cell, one Item per item to rescue (level 2) and
one FireLabStatus for the episode.
"""

from relational_structs import Type

from kinder.envs.kinematic3d.object_types import Kinematic3DEnvTypeFeatures

FireCellType = Type("FireCell")
ItemType = Type("Item")
StatusType = Type("FireLabStatus")
AlarmType = Type("Alarm")  # the alarm task only (firelab/alarm.py)
GlassType = Type("Glass")  # the glass task only (firelab/glass.py)
WindType = Type("Wind")  # the wind task only (wind.py)
WaterType = Type("WaterCell")  # the flood task only (flood.py): one per grid cell
PersonType = Type("Person")  # the people task only (people.py)
ExtinguisherType = Type("Extinguisher")  # the extinguisher task only (extinguisher.py)
LockType = Type("Lock")  # the lock tasks only (lock.py)
JOBS = (None, "pick", "drop", "sweep", "take", "spray", "code", "lockout")  # the status feature "job" is an index into this

FIRELAB_TYPE_FEATURES: dict[Type, list[str]] = dict(Kinematic3DEnvTypeFeatures)
# x, y: the cell centre in metres; state: fastenough.tasks.fire.fire NORMAL / BURNING / BURNT / BLOCKED as a float.
FIRELAB_TYPE_FEATURES[FireCellType] = ["x", "y", "state"]
# tick: env steps since reset; health: robot health (A59); coverage: FireGrid.coverage(); level: 1 or 2.
# job: 0 none, 1 pick, 2 drop (JOBS); job_item: the item being picked, else -1; job_left: ticks until it is done.
FIRELAB_TYPE_FEATURES[StatusType] = ["tick", "health", "coverage", "level", "job", "job_item", "job_left"]
# x, y: centre of the cell the item lay in at reset; value: worth now; start: worth at reset;
# where: fastenough.tasks.fire.items FLOOR / BAG / SAVED / LOST as a float.
FIRELAB_TYPE_FEATURES[ItemType] = ["x", "y", "value", "start", "where"]
# deadline: the hidden tick (full state, for set_state; agents read fastenough.tasks.fire.interface, which hides it until the alarm
# sounds); door_closed: 1 once the doorway has shut.
FIRELAB_TYPE_FEATURES[AlarmType] = ["deadline", "door_closed"]
# x, y: centre of a cell that had pieces at reset; present: 1 until it is swept, then 0 (-1: an unused object). job_item of a sweep is i * ny + j.
FIRELAB_TYPE_FEATURES[GlassType] = ["x", "y", "present"]
# first, then: the wind's two directions as indices into wind.DIRECTIONS; turn_at: the hidden tick it turns (full
# state only; agents read the interface, which shows it after the turn).
FIRELAB_TYPE_FEATURES[WindType] = ["first", "then", "turn_at"]
# x, y: the cell centre; wet: 1 once water has reached it.
FIRELAB_TYPE_FEATURES[WaterType] = ["x", "y", "wet"]
# as an item: the person is item rules.count + k of fastenough.tasks.fire.items.Items.
FIRELAB_TYPE_FEATURES[PersonType] = ["x", "y", "value", "start", "where"]
# x, y: where it lay at reset; held: 1 once the robot has it; charges: sprays left; put_out: cells put out so far.
FIRELAB_TYPE_FEATURES[ExtinguisherType] = ["x", "y", "held", "charges", "put_out"]
# kind: the rule (index into lock.KINDS); code: the digit (full state only); shown: the keypad's number; keypad_x, keypad_y: its cell centre;
# locked: 1 until the right digit is entered; attempts: digits left to try; digit: the one being entered (-1: none).
FIRELAB_TYPE_FEATURES[LockType] = ["kind", "code", "shown", "keypad_x", "keypad_y", "locked", "attempts", "digit"]


def cell_name(i: int, j: int) -> str:
    """Zero-padded so that sorting the names gives FireGrid's row-major (i, j) order."""
    return f"cell_{i:02d}_{j:02d}"


def item_name(k: int) -> str:
    return f"item_{k:02d}"


def glass_name(k: int) -> str:
    return f"glass_{k:02d}"


def water_name(i: int, j: int) -> str:
    return f"water_{i:02d}_{j:02d}"


def person_name(k: int) -> str:
    return f"person_{k:02d}"
