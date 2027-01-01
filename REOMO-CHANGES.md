# What the Reomo edition changes

Based on [Open Ultron](https://github.com/codeWithNitish01/OpenUltron) by Nitish, commit `881ddba` (30 December 2026). Everything not listed here is the original's work.

## Faster answers from the AI on your PC

| Change | Why |
|---|---|
| The local model loads when Ultron starts and stays loaded for 30 minutes (`ULTRON_KEEP_ALIVE`) | It was dropped after 5 minutes |
| Ultron waits for a slow first load | It gave up after about 20 seconds, which cancelled the load, so the next try started again |
| Plain questions are sent without the tool list; other requests get only the tools they need | About 50 tools went along with every question |
| Sums are worked out exactly, with no AI | Instant, and small models get them wrong |
| Speech recognition runs on an NVIDIA card, using files Ollama already installed (`src/ultron/gpu_speech.py`), and unclear sound is tried once, not up to six times | About 1 s on the processor, 0.2 s on the card |
| PyTorch and Transformers aren't loaded, and the ears load alongside the server | They were loaded at every start and not used |
| Ultron starts speaking at the first comma | It waited for the whole first sentence |
| The pause that ends your sentence is 0.7 s on the desktop (was 1.1) and 0.9 s in the window (was 1.6) | It was added to every reply |

**Measured** on one laptop (Ryzen 7 5800H, RTX 3060 6 GB, 16 GB memory) plugged in, with a 2B model already loaded: time to the first words of a plain question, middle value of six, went from **1.32 s to 0.11 s**. On battery it was about 0.35 s, and whole answers took 2 to 5 s. That is the AI step only. Hearing you and speaking add to it, and now and then an answer pauses for a few seconds part way. The very first load after installing took over two minutes; later loads took about 18 seconds.

Turning a short recorded sentence into text: 1.0 s on the processor, 0.17 s on the card, both on battery. Starting Ultron until it listens: 47 s (one run), against over three minutes for our first version on the same busy laptop.

These speed-ups are for a model running on your PC. With a cloud AI, only the shorter pauses, the exact sums and hold to talk apply.

## New

- **Suit up** (`src/ultron/server/suit_up.py`): one phrase opens your apps side by side, starts your music and tells you about your day. Edit `~/.openjarvis/modes.json` to add your own.
- **Hold to talk** (`src/ultron/hold_to_talk.py`): hold Ctrl+Space, speak, let go. Works with "Listening" switched off and while the window is listening. Change it with `hold_keys` in `~/.openjarvis/desktop.json`; `""` turns it off. Voice ID isn't checked when the key is held.
- **Safer with misheard words**: locking, restarting or switching off the PC needs both the action and the computer in the sentence ("lock the computer"). Hands-free in the window waits for "Ultron", or for you to tap the mic, and says so when it skips a question, and people talking nearby no longer interrupt a reply (`talk_over` in `desktop.json`).
- **Easy Setup** (`Easy Setup.cmd`): installs what is missing and uses the AI on your PC, so no account or key is needed.
- **The look**: ember orange orb and window.

## Files changed in the original

`ultron_brain.py`, `assistant_tools.py`, `ultron_desktop.py`, `faster_whisper.py`, `colbert_backend.py`, `UltronPage.tsx`, three orb images, and some tests.
