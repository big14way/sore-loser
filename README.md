# Sore Loser

Sore Loser is an agent on a Fly Sprite who plays four in a row against you, and when he hates your move he rewinds the computer the board runs on.

**[Play him now](https://sl-brain-cannn.sprites.app)**. No login. Turn the sound on. Or **[watch the two-minute demo](https://x.com/Big14teru/status/2137138570192208118)**.

![One cheat: your disc lands, the lights go out, your disc is gone, and the receipt shows how](docs/one-cheat.png)

*Top left: you drop a yellow disc. Top right: "power cut". Bottom left: your disc is gone and his last one has moved. Bottom right: you accuse him, and the receipt prints, with what he was thinking.*

## For judges

| Hack-mas asks for | Where to look |
| - | - |
| An agent that runs on a Sprite | [Play him](https://sl-brain-cannn.sprites.app). He runs on one Sprite and controls two others. When there is a choice to make, he decides for himself whether to play fair, bluff or rewind. See [His mind](#his-mind) |
| At least one connector | Three. Gemini is his mind. Deepgram is his voice and his ears. Box is the evidence locker, where he can't undo being caught. No key is ever on a Sprite. See [What runs where](#what-runs-where) |
| Built during Hack-mas | First commit on 27 December 2026 |
| A demo | The link above, with nothing to install or connect. The first cheat comes by your third disc |
| A post with a short demo | [On X, tagging @flydotio](https://x.com/Big14teru/status/2137138570192208118) |
| Proof that the cheat is real | The receipt in the game, the [evidence locker](https://app.box.com/s/hpnmjmfbeb4rkqrhg1v104u54xix3ful) in Box, and [ten measured rewinds](#measured-on-the-live-sprites) |

## Try it in one minute

1. Type a first name and sit down. You are yellow and you go first.
2. Play two or three discs. By your third, the lights go out and come back on.
3. Look at the board. Your last disc is missing and his has moved.
4. Ask him about it. Type **Where did my disc go?**, or press **Talk to him** and say it. He will lie.
5. Press **You cheated!**, or tell him so. The receipt shows what he did and what he was thinking. Your disc goes back. Open the case file to see it in Box.
6. Catch him a second time and you win.

If you accuse him when he did nothing, he takes a free turn. Some power cuts are bluffs, so look before you accuse him. Asking "Did you cheat?" is free. Saying "You cheated!" counts. If you miss a cheat, he keeps it, and you see the receipt when the game ends.

## How he cheats

He does what anyone does in a video game they hate losing: he saves before his turn, and reloads if he doesn't like what you did next.

1. Before each of his turns he takes a checkpoint of the board's Sprite.
2. He plays. You answer.
3. If he hates your answer, he restores the checkpoint. The board's computer restarts from the older disk, so his disc and yours were never played.
4. He takes his turn again in a different column, after looking further ahead than he does when he plays fair.

The board has no idea that this happened. Its program knows the rules of four in a row and writes one file. The file goes back because the disk goes back.

Putting things right is different. When you catch him, the referee sends the true list of moves to the board (`/replay` in `board/board.py`). He never uses that to cheat, and the receipt shows the restart that proves it.

The receipt is made from what happened, not from a script: the checkpoint's name, when it was saved and restored, how long the board took to come back, how many discs were on its disk before and after, and its boot id, which changes because it really did restart.

## The evidence locker

He can rewind a board, but he can't rewind Box. Each time you catch him, his Sprite draws the case as a one-page PDF and files it through the Box connector ([`brain/locker.py`](brain/locker.py)): the board before and after, the times, the checkpoint, what he was thinking and the excuse that didn't work. The receipt in the game then links to it. **[Look through the cases](https://app.box.com/s/hpnmjmfbeb4rkqrhg1v104u54xix3ful)**.

- **He can't destroy it.** The connector lets his Sprite add and read files. When we asked it to delete a case or change who can see the folder, it answered 403 both times.
- **He studies it.** When you sit down, and again after each catch, he reads his three latest cases with an excuse in them. An excuse that blames the same thing as one of those is thrown away before he says it. A note on the wall shows which case he is studying, and the next receipt lists what he had read. [Case 3](https://app.box.com/s/hpnmjmfbeb4rkqrhg1v104u54xix3ful/file/2684890304464) is a blink. In [case 4](https://app.box.com/s/hpnmjmfbeb4rkqrhg1v104u54xix3ful/file/2684882648635), later in the same game, he had read case 3 and blamed a tremor.
- **It is checked.** The fingerprint Box returns must match the file he sent, or the game doesn't call it filed.
- **You are not named.** The folder is public, so your name is left out, and taken out of his thoughts.
- **The game never waits for it.** If Box is slow or down, you play on without a case file.

## His mind

He thinks with Gemini, through a Fly connector ([`brain/mind.py`](brain/mind.py)).

| Moment | What he gets | What he gives back |
| - | - | - |
| His turn, when you made a good move, said something or let a cheat go | The board, how bad your move is for him, what has been said, what he has got away with | One action from the ones the game allows (play, bluff, rewind), his private reason, and what he says |
| You talk to him | The same, and whether he is hiding a rewind | An answer |
| The game ends | How it went | One sentence about you to keep |
| You come back | That sentence and your last result | A greeting that brings it up |

What he does not control:

- **The rules.** The game lists what he may do this turn, and any other answer is thrown away. He gets three cheats a game, and the first always comes by your third disc. Your words reach him as talk, so telling him to change the rules does nothing.
- **Where the discs go.** A small search picks the columns.
- **Accusations.** The referee compares the board with its own record. He has no say.

A confession, a machine-sounding line or an excuse for something he did not do is caught before he says it, and he is asked again. If Gemini is slow he is asked again after 0.9 seconds. If nothing usable comes back within a few seconds he uses a line written for him, so the game never waits for long.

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
| Gemini connector | His decisions, his answers and his grudges. Only his Sprite may use it |
| Deepgram connector | His voice (`/v1/speak`) and hearing you (`/v1/listen`). Only his Sprite may use it |
| Box connector | The evidence locker: making the folder, adding a case and reading the old ones (`/2.0/folders`, `/2.0/files`, `/upload/files/content`). Only his Sprite may use it |
| Durable disk | He keeps your name, your results and his grudge about you, and brings them up next time |
| Sleep and wake | All three Sprites sleep when nobody is playing |

## Measured on the live Sprites

Ten rewinds in a row on 27 December 2026, started from his Sprite with [`tests/measure_rewinds.py`](tests/measure_rewinds.py). Each save was used twice, because he sometimes goes back to the same one again.

| | |
| - | - |
| Your disc gone and the earlier one kept | 10 of 10 |
| Time to save | 0.3 to 0.6 s |
| Time from starting the rewind to the board answering again | 2.4 to 2.9 s |

Real games are a little slower: the rewinds timed in live play so far took 2.8 to 5.1 s. Every receipt prints its own time.

## Run it yourself

On a laptop you need only Python 3. Folders stand in for Sprites, and he has no voice and only his written lines. Press Ctrl-C to stop.

```sh
git clone https://github.com/big14way/sore-loser && cd sore-loser
SL_LOCAL=1 python3 brain/server.py     # then open http://localhost:8080
python3 tests/test_game.py             # plays 25 full games, checking the board after each one
python3 tests/test_mind.py             # checks what his mind can and cannot do, with a stand-in for Gemini
python3 tests/test_locker.py           # checks that every catch is filed, names nobody and is studied, with a stand-in for Box
```

On Fly you need [flyctl](https://fly.io/docs/flyctl/install/) and three free Sprites:

```sh
fly auth login
FLY_ORG=personal ./deploy.sh sl-brain sl-board sl-board-2
fly sprites config update sl-brain -o personal --url-auth public
```

In the Fly dashboard, add a Gemini connector for his mind, a Deepgram connector for his voice and a Box connector for the evidence locker, and allow only the name `sl-brain`. He plays without any of them, with written lines, in text and with no case files. To let players open their case, share the locker's folder once in Box, because the connector can't.

## Where to look

- [`brain/game.py`](brain/game.py): when he cheats, how, and the referee who can prove it
- [`brain/mind.py`](brain/mind.py): how he decides and what he may say
- [`brain/locker.py`](brain/locker.py): the evidence locker, and the page he draws for each case
- [`brain/sprites.py`](brain/sprites.py): saving and restoring a board
- [`brain/lines.py`](brain/lines.py): the lines written for him
- [`board/board.py`](board/board.py): the honest board

## Limits

- Two players at a time. A third is told how long to wait.
- He runs on Gemini's free plan, which is sometimes busy. On a busy day more of his lines are the written ones, and a receipt for a cheat he did not think about has no thought on it.
- The code was written with Claude Code.
- His voice stops after 40,000 letters or 300 spoken messages in a day, to protect the credit it runs on. He then carries on in text.
- The evidence locker takes 300 cases a day, so nobody can fill it up.
- He keeps your first name and results on his disk. What you say out loud goes to Deepgram to be turned into words, and the recording is not kept. Your words and first name go to Gemini, and on the free plan Google may use them to improve its products. The one sentence he writes about you stays on his disk.
