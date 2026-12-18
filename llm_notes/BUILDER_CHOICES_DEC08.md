# Choices the two builders made on Dec 8, 2026, that no paper settled

For CR. All of these are "decided without CR, to review" (`ASSUMPTIONS.md`, entry A133). They are copied from the two builders' reports, shortened only in wording. A builder is a helper copy of Claude that wrote one task's grid version.

Words: **grid version** is the small copy of a task on a board of squares. **Tick** is a tenth of a second. **Tie** is when two ways are equally short. **Strip** is the safe area where carried items count. **Bay** is a dead-end aisle. **Search program** is the player that tries many orders of actions. **Foresight** means being told what is hidden; it is unfair and used only as a reference.

## The maze task (the doc's task 11 with Tom's slow cart). Files `fastenough/design/maze_*.py`

The cart is called "the follower" in the code.

**Rules**
1. Random ties: one draw per tick for a turn of the follower, one draw per run for which door it waits at. A planner cannot read the room's draws; its own copy of the rules uses a stream of its own. Foresight is told the calls only, not the draws.
2. A fixed tie order such as "NESW" also settles the door: the follower takes the door further in the direction of the first letter that tells the two doors apart.
3. Two settings beyond the four asked for: which of two equally short ways the robot itself walks (fixed, never by chance), and when the follower takes its first step.
4. With "the cart only blocks": a robot step onto the cart's cell is not made, its 4 ticks pass, and the command ends there.
5. An arrival or a pick that ends exactly on the last tick counts. One that would end after it is not made.
6. Not allowed: fetching an item that is not on the floor, fetching with a full bag, "go" to the cell the robot is on.
7. "Go" takes junctions (cells with three or more aisle neighbours) and the two door cells only.
8. A caught robot's bag is emptied.

**What a player sees**
9. How many calls are still to come (a count), every shelf place, and item numbers. Not the seed and not the total value.
10. The observation is made from the state alone.

**Rooms**
11. Five maze layouts, one of them the paper example's. The doors are 2, 4, 6, 6 and 10 strip steps apart. No layout has doors on two different walls.
12. Eight items on 8 of the layout's 8 to 11 shelf places, with the example's values (3, 2, 2, 2, 1, 1, 1, 1) shuffled.
13. Call number n comes at tick 50n, moved by up to 10 ticks either way. Four items are called by default.
14. The robot starts on a random strip cell, the follower on one of the 3 junctions farthest from the doors.
15. The layout is the room number modulo 5.
16. The time dial (all durations scaled together) and "no follower" are arguments when a room is made.

**Players that never search**
17. The fair simple rule: its clock check accepts a way home that is direct or goes by one junction. **The builder chose this after seeing the example room;** the stricter check (direct only) gave 6 of 13 points there and this one gives 11. Both are kept as players. It has no clock allowances; with nothing safe it goes home even with an empty bag; it inherits the paper author's flee limit of 6 cells and waits of 10, 4 and 2 ticks.
18. "Safe now" requires the retreat walk to arrive; a way home arriving exactly on the last tick counts.
19. The paper author's simple rule is kept as a named player, because the lure rule falls back on it.
20. The dataset's old simple rule here: with anything in the bag, go to the nearest door; otherwise fetch the most valuable item.
21. Players with memory are made fresh for each run.

**Search**
22. The search keeps 40 lines of play at a time, chosen for laptop speed. Its ranking: value on the strip, plus 0.75 times the bag's value, plus 0.02 times the follower's distance up to 8 (the attacker's numbers).
23. With no plan it waits 2 ticks on the strip, or goes home from elsewhere.
24. It returns no plan when a straight count shows no item can be home in time.
25. Foresight has to be handed the coming calls by the runner.

**Thinking time**
26. The thinking wrapper takes a planner that returns a whole plan.
27. A thinker that stands decides for the world as it is when the thought ends.
28. A thinker that thinks only on the strip thinks when its plan is used up or when an item lies on the floor that its plan did not know.
29. A thinker that keeps walking asks only on such news, skips answer commands its old plan already did, and stands on the strip to think when it has no plan. **The reviewer found this player was built wrongly** (it acts on an answer worked out for another place). It is being fixed.

**Coordinator's choice, added Dec 8, 10:30:** rooms 0 to 2 and the example room have been seen during building. Measured rooms are to be numbers 100 to 149; rooms 150 to 199 are kept back until CR says so.

## The falling-object task (the doc's task 6). Files `fastenough/design/bench_*.py`

**Rules**
1. A wait is a plain wait of n ticks. Players under the bench wait 1 tick at a time. (The paper's script stood "until the next thing shows, at most 2 s".)
2. A fifth command, "grab": walk under a flask and grab at once. Without it an early grab could not happen.
3. In the version where a flask can only be caught as it tips, a flask grabbed early is ruined: worth nothing, and it fills a bag place until the next trip home.
4. Only the command "home" saves the bag. Walking onto the strip with "go" saves nothing.
5. Ties: the nearest strip cell is the topmost; equally short ways go up, right, down, left; equally good items go to the lower number.
6. A grab must start no later than wobble start plus wobble length minus grab length. The flask is gone at wobble start plus wobble length. Hidden moments are whole ticks; both ends of the shown range are possible.
7. A pick or grab that cannot end by tick 500 does not happen. A trip home arriving exactly at tick 500 counts.
8. A flask reached too late: the command ends on arrival with nothing. A command that changes nothing costs one tick.
9. "Reach" as a setting is how many cells to the side of the cell under a flask the robot may stand (default 0). The paper's "one cell of reach" is not a setting; it follows from wobble 10, grab 5, step 4.
10. With "a walk can be cut short" switched on: only walks are cut, by any flask starting to wobble, at the first cell reached after the wobble starts.
11. Fetch and grab need the item still there and a free bag place. A player that returns nothing has finished; the run goes on without it.
12. The observation shows each range as written. "Caught" means grabbed while wobbling; "tipped" means caught or gone by the end.

**The room generator (all of it is the builder's)**
13. A 14 by 8 room; one or two inner walls of 2 to 4 cells, never in the row under the bench; the start on a random strip cell.
14. An even chance of a "close" room: two flasks on neighbouring bench cells with overlapping ranges. 11 of rooms 0 to 19 are close.
15. Flask values 2 to 5, plain items 1 or 2; a range starts at tick 50 to 260 and is 80 to 140 ticks wide; plain items lie off the strip.
16. Two random streams, one for the layout and one for the hidden moments. Timing settings never move a layout.

**Players**
17. Random play: the dataset's kind (go to an item, go home, pick, drop, wait, equally likely).
18. The dataset's old simple rule: when only quiet flasks are left it still goes and grabs one, which ruins it. It does not check whether it can arrive in time.
19. The fair simple rule and the short rule: where the paper's text is silent, the builder followed the paper's script. The short rule's 20 ticks per point of value and 80 ticks ahead are the paper's.
20. One addition to both rules, decided before any score: with nothing else to do they go and stand under a flask whose range has begun, in place of stopping.
21. Both rules also exist for the doc's own wording (a flask may be taken early).
22. The search program without foresight looks one command ahead. It tries the short rule's command, every fetch and "home" on 4 futures drawn fresh at each question, lets the short rule play on, and keeps the rule's command on a tie.
23. The search with foresight is a different program: it follows the best line found on the true moments, keeping the 200 most promising lines.
24. Plan once: the best line with every flask at the middle of its range; commands no longer possible are skipped; then the fair simple rule.
25. A thinker that stands: the answer is worked out from what was seen when the thought began; if it can no longer be given, a new thought starts.
26. A thinker that keeps going: a thought starts only at a question, and its answer is a whole line. At tick 0 there is no old line, so the robot stands through the first thought.
27. The report: 20 random plays a room, a thought is 30 ticks, real milliseconds per question printed beside each player.

**Open, said by the builder:** how many futures the search draws (4 today; 32 scored better on 3 rooms), and whether the futures are fixed once per game. To be settled before any 50-room run.

## The falling-object task: choices of the helper that repaired it (Dec 8)

1. "Two flasks tip together" means their wobbles start within 3 ticks of each other, not 10 as the brief said. From 4 ticks apart both can still be caught. With 10 ticks only 37 of 104 neighbouring pairs would force a choice.
2. Only the first neighbouring pair of a room is redrawn to tip together, from a random stream of its own.
3. With "the player must give the grab": the command "fetch" on a flask never grabs. Standing under it is the fetch given again, which costs one tick.
4. With that switch, a plan written in advance cannot time a grab, so plan-once lists hold no flask.
5. The row "one thought, then its list": the list is planned for the moment the thought ends; following it is free.
6. "Fixed futures": each guessed future keeps one draw per flask for the whole run.
7. The slow-thinker rows use the first search setting (4 new futures at every question).
8. A slow thinker that "knows it is slow" uses the short rule as its picture of itself. For the kind that keeps going, this picture is only approximate.
9. Rooms 150 to 199 give a printed warning, not a refusal.
10. The report prints both "fair simple rule" and "short rule" and says that which one is THE simple rule is CR's choice.
11. Some combinations of switches are tested with fewer players, to keep the tests short.

## The hidden-room task (the doc's task 12). Files `fastenough/design/cupboard_*.py`

**Rooms**
1. In generated rooms a cupboard's zone is the straight aisle its bay opens onto. This gives 3 to 5 zones, and a zone can hold one cupboard, which then tells nothing about any other. The example room keeps the paper's three zones.
2. Hidden room number n is maze room number n: same shelves, values and start cells, with every item there from the start. What the cupboards hold comes from a random stream of its own.
3. In the example room with the cart, the cart starts where it does in the maze example.

**Rules of the game**
4. "Take k" walks to cupboard k if the robot is not there. A full bag does not stop an opening. Opening a cupboard twice is refused. An opening cut short shows nothing.
5. "Go" takes junctions only, "home" takes doors only.
6. Ties, who moves first and what contact does are the maze task's defaults.
7. The player sees the points on the strip and which opened cupboards still hold their item. It does not see the value really in the room.

**Players that never search**
8. "Time is short" counts the full pick. The paper's script counted it at its expected length, which can strand a full bag. This makes both rules stronger. Chosen before any generated room.
9. With the cart, the short rule gets the same "safe now" check as the simple rule, and both behave on the strip as the maze's simple rule does.
10. Between cupboards that count the same: fewer ticks first, then the lower number.
11. The dataset's old simple rule goes home after every single item.
12. Random play picks among open, take, both doors, every junction, and a wait of 1 second.

**Search**
13. It is not the paper's search. It follows one fixed order of visits over 8 guessed fillings; only the taking depends on what is found. It does not weigh both outcomes of the next opening.
14. **Two changes to the search were made after the builder saw the example room with the cart,** before any generated room: it keeps its line and plans again only after an opening, when the line is used up, or when a command fails its check; and it compares lines by time reached.
15. 8 guesses, 20 lines, steps of 2 seconds: set for speed.
16. The guesses come from a stream named by what has been opened, not by the room number.
17. With the contents known and random ties, it plans over 8 guesses of how the cart's ties fall.

**Thinking and the report**
18. "News" is any opening. A thinker that keeps walking supposes each cupboard it will open meanwhile is full if its chance is one half or more.
19. The report has one thought length at a time, 3 seconds by default.
20. The refusal of kept-back rooms has no override.


## The people-walking task (the doc's task 5). Files `fastenough/design/people_*.py`

Four things the builder found that CR should see before any measured run:
- The paper helper's script did not do what the paper's own sentence says for "clear now". The builder's simple rule follows the sentence; the script's version is kept as two comparison players.
- The paper's "fast moment" rested on a tie in time counting as clear. With the default here, a tie is a contact, so that moment is gone for the rule.
- With everything known, a contact is sometimes a toll worth paying: on the example room the best play found brings all 13 points home and pays one contact.
- Scores on one room move by 1 to 3 points with the conventions.

**Rules**
1. A person stands on a cell for 6 ticks and is then on the next.
2. The robot counts as on the cell it is leaving for all 4 ticks of a step.
3. The robot's built-in wait looks at the next cell now and on the arrival tick. The script's 0.2 s look-ahead is a setting, off by default.
4. "Who moves first" only decides whether a cell a person leaves on the same tick still counts as taken. Default: people.
5. A tie in time is a contact (the coordinator's default).
6. Pick lengths are whole ticks from 20 to 60.
7. Ties in the way, for robot and people, go in the fixed order north, east, south, west. People's ties are shown.
8. A wait of any length is legal; players wait 1 second. "Go" and "home" are legal from the strip.
9. A step or pick that would end after the last tick is not made.
10. Items count on any strip cell.
11. Finished pick lengths are shown. With the roster hidden, the number of people still to come is not shown.
12. A person coming in by a staff door on which the robot stands is a contact.
13. The built-in wait belongs to the room: it knows of a person who has not been shown yet.
14. Two people stepping in on one tick are two contacts.

**Rooms**
15. Staff doors: the aisle column farthest from the strip, its top and bottom cell.
16. Ring corners: the corners of the box round all aisle cells.
17. Items, values and the robot's start in room n are the maze task's room n.
18. Five mazes; the paper's maze is one of them.
19. The four aisle stops are drawn per room from ring cells.
20. Each person has a random stream of their own, so a person keeps doors, list and pick lengths at every level of crowding.
21. Entry times: 12 to 22 s, 24 to 34 s, otherwise 6 to 34 s.
22. "Nobody in the room" is allowed as a control.
23. Rooms 0 to 2 for trials, 100 to 149 to measure, 150 to 199 kept back.

**Players that never search**
24. The simple rule counts each of three guesses of the pick lengths by its own clock.
25. What the paper leaves open follows the script: the shorter fetch among equal values, the nearer door first.
26. A pick under way lasts at least one tick more than it has run.
27. The dataset's old simple rule here: one item, then home.
28. Random play also chooses "go" from the strip.
29. Short rule ties: the lower item number, the upper door.

**Search**
30. Four guessed futures, drawn evenly, the same for a whole run; the average of points counts. (The script used three fixed counts and charged the worst.)
31. 40 lines of play, 40 commands deep.
32. A stored command passes its check if it meets a person in no more of the guessed futures than the plan counted on. The builder is unsure about this one.
33. With no plan worth following: wait on the strip, or go home.
34. With the roster hidden, fair players count nobody who has not come in.
35. The report names the search's random stream by the room number.

**Thinking time**
36. A thinker that stands is charged for every command (the maze charges per plan).
37. A plan is made from what is seen when the thought begins (the maze uses what is seen when it ends).
38. "News" is a pick that has ended, or a person who has come in under a hidden roster.
39. After a thought, the first command is always given before another thought can begin.
40. A thinker that keeps walking does the old plan's commands until the answer arrives; the rest of the old plan is dropped.
41. An added row: one thought of 3 seconds at the start, then its plan, then the simple rule.
42. The report shows thinkers at 3 seconds only.
43. The report has two comparison rows for the script's version of the rules.

## The people-walking task: choices of the helper that repaired it (Dec 8)

1. When people are shown only as they come in, a person's number is their place in the order of entry.
2. A stored command is kept when it leaves more points than doing nothing would, on average over the guessed futures. A "home" that would meet two people can still be dropped.
3. The search program is played under three seeds; the report prints the lowest and highest sum.
4. The report refuses rooms 100 to 149 without the sweep flag and rooms 150 to 199 without a second flag.
5. "Stands still" is one wait to the last tick.
6. A person must be slower than the robot; the room refuses otherwise.
7. The doc's "LLM alone" thinker thinks before every command, and its commands are checked only for being legal, not against where people are now.
8. The side step: the robot's body moves to the first free aisle cell beside it that is not on the person's way, the time is charged, and it steps back afterwards. It does not step aside twice in a row. In a dead end there is no side cell, so it is a contact as before.
9. Under "steps aside", the report names the dataset's old simple rule as the row nearest the doc's "Reflex alone". That is the helper's reading.

Rules the review found that no one had listed:
- Nobody steps aside by default, so a head-on meeting is always a contact.
- Plan once is not the paper's player: it plans at the same width as the search and then plays the simple rule.
- The search's own numbers: ranking weights 0.9 and 0.003, one line kept per 2 seconds, never three waits in a row.
- A dropped plan can leave the robot standing in an aisle with a full bag until the run ends.
- A pick's length is shown at the tick the pick ends.
- Players are handed the room number as their seed.

## Maze and falling object: choices of the helper that applied the second review's code fixes (Dec 8)

1. The short rule for the fast cart: eleven versions were tried on rooms 0 to 2 and the example room. The one kept scores one point less than the best tried, which counts two commands deep. It also lures the cart while carrying. It reuses the simple rule's margin of 2 cells. It is worse than the simple rule in room 1.
2. The slow planner with a free grab: the planner is shown the room as if the grab happened by itself; the body repeats the fetch each tick and grabs when the wobble shows. The reflex does not fire during a thought.
3. A second such row that nobody asked for: one thought, then its list, with the free grab.
4. The list with a blind grab has nothing after it, weighs a flask by its chance, waits by the clock, and does not react if it sees the wobble.
5. On the falling object, "pays once per list" thinks again when the list is used up or a new wobble shows.
6. One difference between the two tasks was left: the falling object's thinker answers from what it saw when the thought began, the maze's from when it ended.
7. In the maze the other way of charging a standing thinker is added for 3 seconds and for 10 seconds.
8. Counters: a thought is a question put to the planner. Time on the safe strip counts a step for the cell it leaves, so it runs 4 to 20 ticks above the reviewer's count.
9. The printed gaps are mean differences with rooms better and worse, no intervals.
10. The thinking time stays one number per run of the report.

Three numbers pinned in an existing test changed because rows were added (14 rows to 18). One run by this helper took 184 seconds, over the 2-minute limit it was given.

