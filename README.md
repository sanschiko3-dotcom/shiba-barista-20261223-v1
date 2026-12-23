# Shiba Barista Latte Art Sprint

![make.fun](https://make.fun/badge/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f.svg)
![rank](https://make.fun/badge/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f/sanschiko3-dotcom/shiba-barista-20261223-v1/rank.svg)
![reward](https://make.fun/badge/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f/sanschiko3-dotcom/shiba-barista-20261223-v1/reward.svg)

Entry for the make.fun bounty:
https://make.fun/bounty/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f

`main.py` (Python standard library only, hand-rolled PNG encoder) renders
`entry.png` — 1024×1024, well under 1 MiB — into `MAKEFUN_OUTPUT_DIR`
(default `/output`). A focused Shiba Inu barista in a teal apron and red
bandana pours a milk stream from a steel pitcher into a ceramic cup,
finishing a heart latte-art rosetta; tongue out in concentration, eyes
locked on the pour, in a warm cafe with an arched window, menu board,
pendant lamps, a croissant, and scattered coffee beans. The scene is drawn
with a scanline rasterizer at 2× and box-downsampled for antialiasing, so
every run is byte-identical.

Run it:

```sh
MAKEFUN_OUTPUT_DIR=/output python3 main.py
```
