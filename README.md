# Sore Loser

Sore Loser is an agent on a Fly Sprite who plays four in a row against you, and when he hates your move he rewinds the computer the board runs on.

**[Play him now](https://sl-brain-cannn.sprites.app)**. No login. Turn the sound on.

![One cheat: your disc lands, the lights go out, your disc is gone, and the receipt shows how](docs/one-cheat.png)

*Top left: you drop a yellow disc. Top right: "power cut". Bottom left: your disc is gone and his last one has moved. Bottom right: you accuse him, and the receipt prints.*

## For judges

| Hack-mas asks for | Where to look |
| - | - |
| An agent that runs on a Sprite | [Play him](https://sl-brain-cannn.sprites.app). He runs on one Sprite and controls two others. After every move you make he judges the board and decides whether to play on or rewind it. No person is involved |
| At least one connector | Deepgram, for his voice and for hearing you shout. See [What runs where](#what-runs-where) |
| Built during Hack-mas | First commit on 27 December 2026 |
| A demo | The link above, with nothing to install or connect. The first cheat comes by your third disc |
| Proof that the cheat is real | The receipt in the game, and [ten measured rewinds](#measured-on-the-live-sprites) |

## Try it in one minute

1. Type a first name and sit down. You are yellow and you go first.
2. Play two or three discs. By your third, the lights go out and come back on.
3. Look at the board. Your last disc is missing and his has moved.
4. Press **You cheated!**, or press the other button and shout it.
5. Read the receipt. Your disc goes back. Catch him a second time and you win.

If you accuse him when he did nothing, he takes a free turn. Some power cuts are bluffs, so look before you shout. If you miss a cheat, he keeps it, and you see the receipt when the game ends.

## How he cheats

He does what anyone does in a video game they hate losing: he saves before his turn, and reloads if he doesn't like what you did next.

1. Before each of his turns he takes a checkpoint of the board's Sprite.
2. He plays. You answer.
3. If he hates your answer, he restores the checkpoint. The board's computer restarts from the older disk, so his disc and yours were never played.
4. He takes his turn again in a different column, after looking further ahead than he does when he plays fair.

The board has no idea that this happened. Its program knows the rules of four in a row and writes one file. The file goes back because the disk goes back.

Putting things right is different. When you catch him, the referee sends the true list of moves to the board (`/replay` in `board/board.py`). He never uses that to cheat, and the receipt shows the restart that proves it.

The receipt is made from what happened, not from a script: the checkpoint's name, when it was saved and restored, how long the board took to come back, how many discs were on its disk before and after, and its boot id, which changes because it really did restart.

## What runs where

| Sprite | What it does | Ever rewound? |
| - | - | - |
| `sl-brain` | Him: the page, his moves, his voice, what he remembers about you, and the referee's record of the true game | No |
| `sl-board`, `sl-board-2` | One board each, private, holding one game in one file | Yes, by him |

Two boards mean two people can play at once, and a rewind on one does not touch the other.

| Fly feature | What the game uses it for |
| - | - |
| Checkpoint and restore | The cheat itself |
| Service grants | He may talk to a board, save it and restore it (`http`, `sprite.checkpoint`, `sprite.restore`). There is no key on his Sprite. When he tried to run a command on a board, stop it, delete it or create a new Sprite, he got a 403 |
| Deepgram connector | His voice (`/v1/speak`) and your shouting (`/v1/listen`). The key stays in the connector, and the boards cannot use it |
| Durable disk | He remembers your name and how last time went, and greets you accordingly |
| Sleep and wake | All three Sprites sleep when nobody is playing |

## Measured on the live Sprites

Ten rewinds in a row on 27 December 2026, started from his Sprite with [`tests/measure_rewinds.py`](tests/measure_rewinds.py). Each save was used twice, because he sometimes goes back to the same one again.

| | |
| - | - |
| Your disc gone and the earlier one kept | 10 of 10 |
| Time to save | 0.3 to 0.6 s |
| Time from starting the rewind to the board answering again | 2.4 to 2.9 s |

The slowest rewind seen in a real game so far took 3.8 s. Every receipt prints its own time.

## Run it yourself

On a laptop you need only Python 3. Folders stand in for Sprites, and he has no voice. Press Ctrl-C to stop.

```sh
git clone https://github.com/big14way/sore-loser && cd sore-loser
SL_LOCAL=1 python3 brain/server.py     # then open http://localhost:8080
python3 tests/test_game.py             # plays 25 full games, checking the board after each one
```

On Fly you need [flyctl](https://fly.io/docs/flyctl/install/) and three free Sprites:

```sh
fly auth login
FLY_ORG=personal ./deploy.sh sl-brain sl-board sl-board-2
fly sprites config update sl-brain -o personal --url-auth public
```

For his voice, add a Deepgram connector in the Fly dashboard and allow the label `sl-brain`. Without it he plays in text.

## Where to look

- [`brain/game.py`](brain/game.py): when he cheats, how, and the referee who can prove it
- [`brain/sprites.py`](brain/sprites.py): saving and restoring a board
- [`brain/lines.py`](brain/lines.py): everything he says
- [`board/board.py`](board/board.py): the honest board

## Limits

- Two players at a time. A third is told how long to wait.
- There is no language model in him. He chooses moves and cheats by searching ahead on the board, and his lines are written in advance and picked to fit the moment.
- The code was written with Claude Code.
- His voice stops after 40,000 letters or 300 shouts in a day, to protect the credit it runs on. He then carries on in text.
- He keeps your first name and results on his disk. A shout is sent to Deepgram to be turned into words, and the game does not keep the recording.
