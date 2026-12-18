"""The follower in the maze (CR's task 12) and the two tasks built on its floors, the hidden room (15) and people
walking (14), in the 3D room. Rules in squares and ticks, as the grid versions (fastenough/design/maze_*.py,
cupboard_*.py, people_*.py) play them; the simulator only moves the base and draws the rest.

    map.py       the floor of a maze, read from a drawing. Moved unchanged from design/maze_map.py, Dec 18, 2026
    follower.py  how the cart moves. Moved unchanged from design/maze_follower.py
    rooms.py     the five drawings and rooms from a number. Moved from design/maze_rooms.py, plus the Room dataclass
    rules.py     the maze's rules one tick at a time, for the 3D room (the grid version plays a whole command at once)
    env.py       the 3D room: a floor plan at 0.2 m a square on the lab floor, marked strips for shelves, a cart box
    skills.py    what a robot in the room can be told to do, what an agent sees, the menu

This file imports nothing, on purpose: the grid version reaches rooms.py through this package and must keep
running without the simulator.
"""
