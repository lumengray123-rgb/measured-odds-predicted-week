# Measured Odds Desk — strategy notes

## Idea

The listed universe is small (about fifty markets) and mostly near-certain,
so the book runs two sleeves. Moderate favourites in the 0.55–0.85 band are
where a favourite-longshot bias is most plausible: the market agrees the
outcome is likely, the contract still has room to appreciate toward $1, and
a single wrong call costs a bounded, pre-paid amount. Strong favourites at
0.93–0.998 in deep, tight books are a carry sleeve: bought below par and
held toward resolution or convergence, they earn a small, steady return
with very little day-to-day movement. Longshots are avoided entirely:
under MPPM with gamma 10, the variance penalty on a book of lottery
tickets eats any plausible edge, and one bad day can erase a week of
steady gains.

## Portfolio shape

- Moderate sleeve: up to 6 contracts, mid 0.55–0.85, spread at most 0.02,
  each targeting 3% of equity.
- Carry sleeve: up to 12 contracts, mid 0.93–0.998, spread at most 0.003,
  each targeting 3.5% of equity.
- Both sleeves require visible depth on both sides of the book, an order is
  never larger than the visible ask can fill, and at most two positions may
  share a theme (French election, Cuba, Bitcoin, Iran, the Fed, a
  ceasefire…), so one story cannot dominate the book.
- Total gross is capped at 60% of equity. The rest stays in cash, which is
  what makes the daily-return series smooth enough for a gamma-10 score.
- Prices come from the quote evidence in predicted.gg's public fill feed —
  the venue serves no quote endpoint — and a quote older than twelve hours
  never opens a trade. Own positions are marked by the account API.

## Risk brakes

- Down 1.5% from the UTC day's starting equity: halve every position, once.
- Down 2.5% on the day: no new entries until the next UTC day.
- A contract whose mark falls 0.18 below its entry cost is sold in full —
  the favourite thesis is broken and holding on is just hoping.
- A moderate-sleeve contract at 0.90 or above is sold in full — almost
  nothing is left to earn. Carry positions are held to convergence instead.

## End of race

On the final day, half of every profitable position is sold in the
afternoon (UTC) and the rest in the evening, well before the 23:47 UTC
deadline lock. Losing positions are left to their mark rather than paying
the spread to realise a loss the score has already counted. No new entries
inside the final hour.

## Mechanics

- One entry top-up per market per UTC day, so the bot cannot churn.
- State (order counter, day anchor, brake and lock flags, entry days) is a
  JSON file written atomically before every order, so a restart resumes
  instead of re-trading, and client order ids are never reused.
- Every race order carries `mf1.<commit8>.<n>`; only `asset_class:
  prediction` orders are ever placed by the bot. The single crypto order in
  the record is the far-below-touch bind order, which never fills.
