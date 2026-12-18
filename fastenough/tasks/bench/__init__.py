"""The falling object (CR's task doc, idea 6): its rooms, its rules one tick at a time, and its 3D room.

    rooms.py   what a room is made of and rooms from a number. Moved here unchanged from fastenough/design/bench_rooms.py
               on Dec 18, 2026, because the 3D room must make its rooms itself and tasks may not import design.
               fastenough/design/bench_rooms.py still gives every name, so the grid version reads the same rooms.
    rules.py   the rules one tick at a time (Bench), read from the room. No simulator.
    env3d.py   the 3D room: kinder's lab with the board on its floor, the bench, the flasks, the fence (Dec 18).

This file imports nothing, on purpose: the grid version (fastenough/design/bench_*.py) reaches rooms.py through this
package and must keep running without the simulator. The 3D room's gymnasium id is registered by env3d.py.
"""
