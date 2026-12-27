"""How he plays when he is playing fair: a small look-ahead search."""
import random

COLS, ROWS = 7, 6
ORDER = [3, 2, 4, 1, 5, 0, 6]
WIN = 100000
LINES = [[(c + dc * i, r + dr * i) for i in range(4)]
         for c in range(COLS) for r in range(ROWS)
         for dc, dr in ((1, 0), (0, 1), (1, 1), (1, -1))
         if 0 <= c + dc * 3 < COLS and 0 <= r + dr * 3 < ROWS]
THROUGH = {}
for _line in LINES:
    for _cell in _line:
        THROUGH.setdefault(_cell, []).append(_line)


class Position:
    def __init__(self, moves=()):
        self.g = [[] for _ in range(COLS)]
        for m in moves:
            if m["col"] is not None:
                self.g[m["col"]].append(m["who"])

    def legal(self):
        return [c for c in ORDER if len(self.g[c]) < ROWS]

    def at(self, c, r):
        return self.g[c][r] if r < len(self.g[c]) else None

    def wins_at(self, c):
        """Did the top disc in column c complete a line?"""
        r = len(self.g[c]) - 1
        who = self.g[c][r]
        return any(all(self.at(x, y) == who for x, y in line) for line in THROUGH[(c, r)])

    def score(self, me):
        total = 0
        for line in LINES:
            mine = theirs = 0
            for x, y in line:
                v = self.at(x, y)
                if v == me:
                    mine += 1
                elif v:
                    theirs += 1
            if mine and not theirs:
                total += (0, 1, 6, 30)[mine]
            elif theirs and not mine:
                total -= (0, 1, 6, 30)[theirs]
        return total


def other(who):
    return "him" if who == "you" else "you"


def search(pos, me, depth, alpha=-WIN * 2, beta=WIN * 2):
    legal = pos.legal()
    if not legal:
        return 0
    if depth == 0:
        return pos.score(me)
    best = -WIN * 2
    for c in legal:
        pos.g[c].append(me)
        value = WIN + depth if pos.wins_at(c) else -search(pos, other(me), depth - 1, -beta, -alpha)
        pos.g[c].pop()
        best = max(best, value)
        alpha = max(alpha, value)
        if alpha >= beta:
            break
    return best


def rate_moves(moves, me, depth=4):
    pos, out = Position(moves), {}
    for c in pos.legal():
        pos.g[c].append(me)
        out[c] = WIN + depth if pos.wins_at(c) else -search(pos, other(me), depth - 1)
        pos.g[c].pop()
    return out


def choose(moves, me="him", depth=2, slack=24, avoid=None):
    """Best column, with a little sloppiness so he can be beaten."""
    rated = rate_moves(moves, me, depth)
    if avoid in rated and len(rated) > 1:
        del rated[avoid]
    top = max(rated.values())
    return random.choice([c for c, v in rated.items() if v >= top - slack])


def how_good(moves):
    """How much he hates your last move: 'win', 'threat', 'good' or None."""
    last = moves[-1]
    if last["who"] != "you" or last["col"] is None:
        return None
    pos = Position(moves)
    if pos.wins_at(last["col"]):
        return "win"
    for c in pos.legal():
        pos.g[c].append("you")
        threat = pos.wins_at(c)
        pos.g[c].pop()
        if threat:
            return "threat"
    rated = rate_moves(moves[:-1], "you", 3)
    return "good" if rated[last["col"]] >= max(rated.values()) - 2 else None
