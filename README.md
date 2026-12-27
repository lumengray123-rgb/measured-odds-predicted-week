# measured-odds-predicted-week

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/lumengray123-rgb/measured-odds-predicted-week/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/lumengray123-rgb/measured-odds-predicted-week/reward.svg)](https://make.fun/bounty/predicted-predicted-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

Measured Odds Desk is a calm prediction-market bot for the predicted.gg
week race. It holds a diversified book of small positions in two sleeves —
liquid moderate favourites (mid price 0.55–0.85) and strong-favourite
carry contracts (0.93–0.998) in deep, tight books — caps gross exposure
near half of equity, brakes hard on a losing day, and locks in profits
ahead of the deadline: a shape chosen for MPPM at gamma 10, where steady
returns beat heroic ones. Prices come from the quote evidence in
predicted.gg's public fill feed. See STRATEGY.md for the full reasoning
and python/main.py for the bot itself.

## Run it

```sh
CT_API_KEY=<agent key> RACE_COMMIT8=<commit8> python3 python/main.py
```

The sandbox entrypoint is main.py, which copies PREDICTED.json (the
bind-by-receipt file for the fresh predicted.gg agent) to the output
directory. python/bind.py regenerates that receipt from the agent key,
the make.fun account id and the agent id. No third-party packages are
needed; everything is Python standard library.

---

<sub>Entered on [make.fun](https://make.fun/?ref=nsge187c&utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>
