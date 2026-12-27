"""Measures rewinds on a real board, from his Sprite. Each save is used twice.

    fly sprites exec -s sl-brain -- python3 /home/sprite/app/tests/measure_rewinds.py sl-board-2 5
"""
import os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "brain"))
from sprites import Board

board, saves = Board(sys.argv[1]), int(sys.argv[2])
run = f"measure-{int(time.time())}"
good = total = 0
save_times, back_times = [], []
for i in range(saves):
    game = f"{run}-{i}"
    board.call("/new", {"game": game})
    board.call("/move", {"game": game, "who": "you", "col": 3})
    t = time.time()
    board.save(game)
    save_times.append(time.time() - t)
    for his in (2, 4):  # the second time round he goes back to the same save
        board.call("/move", {"game": game, "who": "him", "col": his})
        board.call("/move", {"game": game, "who": "you", "col": 3})
        old, view, seconds = board.rewind(game)
        ok = old != view["boot"] and [(m["who"], m["col"]) for m in view["moves"]] == [("you", 3)]
        total, good = total + 1, good + ok
        back_times.append(seconds)
        print(f"save {i + 1}, rewind {'first' if his == 2 else 'again'}: {'ok' if ok else 'WRONG'}, back in {seconds} s", flush=True)
print(f"{good} of {total} right. Save {min(save_times):.1f} to {max(save_times):.1f} s. Back in {min(back_times):.1f} to {max(back_times):.1f} s.")
