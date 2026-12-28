"""Everything he says. {name} is the player."""
import random, re

LINES = {
    "hello_new": [
        ("smug", "Oh good, a new one. I have never lost a game, {name}. Ask anyone. Actually, don't ask anyone."),
        ("smug", "Four in a row, {name}. You go first. I like to give people hope."),
    ],
    "hello_won": [("grumpy", "You again, {name}. Last time didn't count. The sun was in my eyes. I live in a computer.")],
    "hello_lost": [("smug", "Back for more, {name}? I kept your last defeat. I look at it when I'm sad.")],
    "hello_caught": [("grumpy", "{name}. You called me a cheat last time. I have been thinking about it every single day.")],
    "hello_missed": [("smug", "Welcome back, {name}. Last time went very well for me. You didn't notice a thing. I mean, you played nicely.")],
    "think": [
        ("smug", "Interesting. Wrong, but interesting."),
        ("smug", "I would never put it there. But you be you."),
        ("smug", "Hmm. Classic beginner energy."),
        ("smug", "My turn. Watch and learn."),
        ("smug", "I saw that coming. I see everything coming."),
        ("smug", "That's what the last guy did. Nobody remembers the last guy."),
        ("smug", "Take your time. I'm only a computer. I'm only getting older."),
        ("smug", "Bold. My grandmother was a calculator, and she plays better."),
    ],
    "worried": [
        ("worried", "Wait. No. Hang on. I wasn't ready."),
        ("worried", "Did you mean to do that? You didn't mean to do that."),
        ("worried", "I don't like that. I don't like that at all."),
        ("worried", "That's a nice move. I hate it."),
        ("worried", "Who taught you that? I want a name."),
        ("worried", "Oh. Oh no. I mean, oh, how sweet."),
        ("worried", "I was going to go there. That was my spot."),
        ("worried", "Stop it. You're enjoying this."),
    ],
    "excuse": [
        ("innocent", "Ooh, power cut. Weird. Anyway! Your turn."),
        ("innocent", "Did the lights flicker? Old wiring. So, where were we?"),
        ("innocent", "Sorry, I sneezed. Everything is exactly how we left it."),
        ("innocent", "Huh. Must be the weather. Go on, your move."),
        ("innocent", "Loose cable. Happens all the time. Don't look too closely."),
        ("innocent", "I blinked. The whole room blinked. Totally normal. Your go."),
    ],
    "excuse_win": [
        ("innocent", "Congratulations on your... oh. Power cut. Well, nobody saw anything. Keep playing!"),
        ("innocent", "You won? When? I don't see four. I see three and a dream."),
    ],
    "bluff": [
        ("innocent", "Oh, the lights again. That one really was the wiring."),
        ("innocent", "Flicker, flicker. Suspicious? You look suspicious."),
        ("innocent", "Power cut. Check the board if you like. Go on. Accuse me."),
    ],
    "got_away": [
        ("smug", "Heh. Nothing. I just thought of something funny."),
        ("smug", "You're so trusting, {name}. It's lovely."),
        ("smug", "I really am very good at this."),
    ],
    "caught_1": [
        ("caught", "What? Me? That's... okay, how do you have the receipts?"),
        ("caught", "It wasn't cheating. It was a second opinion."),
        ("caught", "Fine! I went back in time a little. Everybody does it."),
    ],
    "caught_2": [("furious", "No! No, no, no! Twice? This table is broken. You are broken. I'm not playing anymore!")],
    "false": [
        ("smug", "Excuse me? I did nothing. That's a free turn for me. House rules. I made the house rules."),
        ("smug", "Wow. Accusing an honest machine. I'll take an extra disc for my feelings."),
    ],
    "you_win": [("furious", "That's not fair! You're only good because you practise! I let you win! I LET YOU WIN!"),
                ("furious", "Four in a row? Who even counts to four? This game is for babies!")],
    "he_wins": [("winning", "Four in a row! Did you see that? Pure skill. Nothing else. Please don't check anything.")],
    "he_wins_dirty": [("winning", "I win! Fair and square, {name}. Well. Square, anyway.")],
    "draw": [("grumpy", "A draw. So we both lose. But you lose more.")],
    "talk": [
        ("smug", "I heard you. I'm choosing not to answer. That's called dignity."),
        ("innocent", "No further questions. My lawyer is also a computer."),
        ("grumpy", "Less talking, more losing."),
        ("innocent", "I don't know what you mean, and I didn't do it."),
    ],
    "hurry": [("grumpy", "Any day now, {name}. I could reheat soup in here.")],
}


# What an excuse can blame, and the words that give it away.
BLAME = {"the weather": r"weather|storm|thunder|lightning|\bwind\b", "a sneeze": r"sneez\w*|achoo", "someone at the door": r"\bdoor\b|doorbell", "a moth": r"\bmoths?\b",
         "the neighbours": r"neighbou?rs?", "soup": r"\bsoup\b", "your bad knee": r"\bknees?\b", "a draught": r"draught|draft", "the moon": r"\bmoon\b", "your birthday": r"birthday",
         "a very small earthquake": r"earthquake|tremor", "the cat": r"\bcats?\b", "the electricity bill": r"electric\w*|\bbills?\b", "a bus going past": r"\bbus\b", "your mother": r"mother|\bmum\b",
         "the biscuit tin": r"biscuits?|\btin\b", "a ghost": r"ghosts?|haunted", "the landlord": r"landlord", "a yawn": r"yawn\w*", "old age": r"old age|\bmy age\b", "the lamp": r"\blamps?\b", "Tuesdays": r"tuesdays?",
         "the wiring": r"wiring|\bcables?\b", "a blink": r"blink\w*"}


def blamed(text):
    return {thing for thing, clue in BLAME.items() if re.search(clue, text, re.I)}


def used_up(text, failed):
    """Has he already been caught with this excuse, or with one that blames the same thing?"""
    return any(text.lower() == f.lower() or blamed(text) & blamed(f) for f in failed)


class Script:
    """Picks lines without repeating one until the rest have been used."""

    def __init__(self, name):
        self.name, self.used = name, {}

    def pick(self, kind, failed=()):
        used = self.used.setdefault(kind, set())
        if len(used) == len(LINES[kind]):
            used.clear()
        left = [i for i in range(len(LINES[kind])) if i not in used]
        i = random.choice([i for i in left if not used_up(LINES[kind][i][1], failed)] or left)
        used.add(i)
        mood, text = LINES[kind][i]
        return {"kind": kind, "mood": mood, "text": text.replace("{name}", self.name)}


def script_for(name=None):
    """Every line without a name in it or, given a name, the ones he says to that person."""
    every = [text for options in LINES.values() for _, text in options]
    if name is None:
        return [t for t in every if "{name}" not in t]
    return [t.replace("{name}", name) for t in every if "{name}" in t and "hello" not in kind_of(t)]


def kind_of(text):
    return next(k for k, options in LINES.items() if any(t == text for _, t in options))
