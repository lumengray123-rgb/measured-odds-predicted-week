"""Measured Odds Desk: a diversified favourite prediction-market bot.

The bot trades only binary prediction contracts on predicted.gg paper
markets.  The listed universe is small and mostly near-certain, so the book
has two sleeves: moderate favourites (0.55-0.85), where a
favourite-longshot bias is most plausible, and a carry sleeve of strong
favourites (0.93-0.998) in deep, tight books that resolve or converge
inside the race window.  Each position is small, themes are capped so one
story cannot dominate, and gross exposure stays near half of equity,
because the race score is MPPM with gamma 10: a steady small gain is worth
far more than a wild swing.

predicted.gg serves no quote endpoint, but its public event feed carries
the quote evidence (bid, ask and sizes) of every fill.  The bot scans that
feed for the freshest quote per listed contract and opens trades only on
recent ones; its own positions are marked by the account API.  Every race
order is tagged mf1.<commit8>.<n>.

Environment (the API key is never committed):
    CT_API_KEY      predicted.gg agent key (required)
    RACE_COMMIT8    first 8 hex chars of the submitted commit (required)
    STATE_FILE      JSON state path (default: bot-state.json beside cwd)
    POLL_SEC        seconds between cycles (default 600)
    BOT_DRY_RUN     "1" prints the plan and places no orders
    PREDICTED_API_URL  API base (default https://api.predicted.gg)
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API_BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
USER_AGENT = "measured-odds-desk/1.0"
DEADLINE = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc).timestamp()
HALF_LOCK_AT = datetime(2027, 1, 2, 14, 0, tzinfo=timezone.utc).timestamp()
FULL_LOCK_AT = datetime(2027, 1, 2, 21, 30, tzinfo=timezone.utc).timestamp()

# Two sleeves, never longshots.  Moderate favourites carry the edge thesis;
# strong favourites in deep tight books carry the convergence return.
MODERATE_LOW, MODERATE_HIGH = 0.55, 0.85
MODERATE_MAX_SPREAD = 0.02
MODERATE_TARGET = 0.03      # 3% of equity per moderate position
MODERATE_MAX = 6
CARRY_LOW, CARRY_HIGH = 0.93, 0.998
CARRY_MAX_SPREAD = 0.003
CARRY_TARGET = 0.035        # 3.5% of equity per carry position
CARRY_MAX = 12
MIN_ASK_SIZE = 250.0        # contracts visible at the ask
MIN_BID_SIZE = 100.0        # and at the bid, so an exit is possible
MAX_QUOTE_AGE = 12 * 3_600  # feed quotes older than this do not open trades
MAX_PER_THEME = 2
MAX_GROSS_FRAC = 0.60       # hard ceiling on total position value
TAKE_PROFIT_PRICE = 0.90    # moderate sleeve only: little left to earn
CUT_DROP = 0.18             # exit if the mark falls this far below cost
BRAKE_HALVE = -0.015        # down 1.5% on the UTC day: halve the book once
BRAKE_STOP = -0.025         # down 2.5% on the UTC day: no new entries
THEMES = ("FRENCH", "CUBA", "BITCOIN", "IRAN", "FED", "CEASEFIRE",
          "UKRAINE", "PRESIDENT", "ELECTION")


def log(message: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {message}", flush=True)


def http_json(url: str, key: str | None = None, payload=None, timeout: int = 30):
    body = None if payload is None else json.dumps(payload).encode()
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code} {url.split('?')[0]}: {detail}") from exc


class Desk:
    """One bot process: credentials, persistent state, and the order counter."""

    def __init__(self) -> None:
        self.key = os.environ.get("CT_API_KEY", "").strip()
        self.commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
        if not self.key:
            raise SystemExit("CT_API_KEY is required")
        if not re.fullmatch(r"[0-9a-f]{8}", self.commit8):
            raise SystemExit("RACE_COMMIT8 must be 8 hex characters")
        self.dry_run = os.environ.get("BOT_DRY_RUN") == "1"
        self.state_path = os.environ.get("STATE_FILE", "bot-state.json")
        self.state = self._load_state()

    def _load_state(self) -> dict:
        try:
            with open(self.state_path, encoding="utf-8") as handle:
                state = json.load(handle)
            if isinstance(state, dict) and state.get("commit8") == self.commit8:
                return state
        except (OSError, ValueError):
            pass
        # A fresh counter starts at the clock so a restart can never reuse an
        # idempotency key that predicted.gg has already seen.
        return {"commit8": self.commit8, "seq": int(time.time()),
                "day": "", "day_start_equity": 0.0, "halved_on": "",
                "entered_on": {}, "sleeve": {},
                "half_lock_done": False, "full_lock_done": False}

    def save_state(self) -> None:
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.state, handle, indent=2, sort_keys=True)
        os.replace(tmp, self.state_path)

    def next_tag(self) -> str:
        self.state["seq"] += 1
        self.save_state()   # persist before sending: a crash must not reuse it
        return f"mf1.{self.commit8}.{self.state['seq']}"

    def place(self, symbol: str, side: str, notional: float | None = None,
              qty_text: str | None = None) -> bool:
        order = {"client_order_id": self.next_tag(), "symbol": symbol,
                 "asset_class": "prediction", "side": side, "type": "market",
                 "time_in_force": "gtc"}
        if notional is not None:
            order["notional"] = f"{notional:.2f}"
            size = f"${notional:,.2f}"
        else:
            order["qty"] = qty_text
            size = f"qty {qty_text}"
        if self.dry_run:
            log(f"DRY {side} {size} {symbol} tag={order['client_order_id']}")
            return True
        try:
            accepted = http_json(f"{API_BASE}/v1/orders", self.key, order)
        except (RuntimeError, OSError) as exc:
            log(f"order refused {side} {symbol}: {exc}")
            return False
        record = accepted.get("order") or {}
        log(f"{side} {size} {symbol} tag={order['client_order_id']} "
            f"status={record.get('status')} filled={record.get('filled_qty')}")
        return True


def listed_contracts(key: str) -> dict[str, dict]:
    """Every open, tradable prediction contract predicted.gg lists."""
    contracts: dict[str, dict] = {}
    cursor = ""
    while True:
        query = "asset_class=prediction&resolution_status=open&limit=500"
        if cursor:
            query += "&cursor=" + urllib.parse.quote(cursor, safe="")
        page = http_json(f"{API_BASE}/v1/instruments?{query}", key)
        for item in page.get("items", []):
            if item.get("tradable") and not item.get("close_only"):
                contracts[item["symbol"]] = item
        cursor = page.get("next_cursor") or ""
        if not page.get("has_more") or not cursor:
            return contracts


def feed_quotes(wanted: set[str]) -> dict[str, dict]:
    """Freshest bid/ask per contract, from the public feed's fill evidence.

    The feed is newest first; paging backwards with `before` walks into
    older fills until every wanted contract has a quote or the page budget
    runs out.  A quote's own source_time says how old it really is.
    """
    quotes: dict[str, dict] = {}
    before = None
    for _ in range(40):
        query = ("limit=500&class=prediction"
                 "&types=order.filled,order.partially_filled")
        if before:
            query += f"&before={before}"
        events = http_json(f"{API_BASE}/v1/feed?{query}").get("items", [])
        if not events:
            break
        before = min(event["seq"] for event in events)
        for event in events:
            payload = event.get("payload") or {}
            quote = (payload.get("fill") or {}).get("quote") or {}
            symbol = (payload.get("instrument") or {}).get("symbol")
            if symbol in wanted and symbol not in quotes and quote.get("bid"):
                quotes[symbol] = quote
        if len(quotes) >= len(wanted):
            break
    return quotes


def quote_age(quote: dict) -> float:
    raw = str(quote.get("source_time") or quote.get("receive_time") or "")
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return float("inf")
    return time.time() - moment


def theme_of(symbol: str) -> str:
    for theme in THEMES:
        if theme in symbol:
            return theme
    return symbol.split("_")[0]


def choose(contracts: dict, quotes: dict) -> list[dict]:
    """Split fresh quotes into the two sleeves, deepest books first."""
    moderate: list[dict] = []
    carry: list[dict] = []
    for symbol, quote in quotes.items():
        if symbol not in contracts or quote_age(quote) > MAX_QUOTE_AGE:
            continue
        bid, ask = float(quote["bid"]), float(quote["ask"])
        ask_size = float(quote.get("ask_size") or 0)
        bid_size = float(quote.get("bid_size") or 0)
        if ask_size < MIN_ASK_SIZE or bid_size < MIN_BID_SIZE:
            continue
        row = {"symbol": symbol, "bid": bid, "ask": ask,
               "mid": (bid + ask) / 2, "ask_size": ask_size,
               "bid_size": bid_size, "theme": theme_of(symbol),
               "name": contracts[symbol].get("name", "")}
        if MODERATE_LOW <= row["mid"] <= MODERATE_HIGH \
                and ask - bid <= MODERATE_MAX_SPREAD:
            moderate.append({**row, "sleeve": "moderate",
                             "target": MODERATE_TARGET})
        elif CARRY_LOW <= row["mid"] <= CARRY_HIGH \
                and ask - bid <= CARRY_MAX_SPREAD:
            carry.append({**row, "sleeve": "carry", "target": CARRY_TARGET})
    picked: list[dict] = []
    for sleeve_rows, cap in ((moderate, MODERATE_MAX), (carry, CARRY_MAX)):
        sleeve_rows.sort(key=lambda r: r["ask_size"] * r["ask"], reverse=True)
        theme_count: dict[str, int] = {}
        taken = 0
        for row in sleeve_rows:
            if taken >= cap:
                break
            if theme_count.get(row["theme"], 0) >= MAX_PER_THEME:
                continue
            theme_count[row["theme"]] = theme_count.get(row["theme"], 0) + 1
            picked.append(row)
            taken += 1
    return picked


def floor_qty(qty: float) -> str:
    return f"{math.floor(qty * 100 + 1e-9) / 100:.2f}"


def cycle(desk: Desk) -> None:
    account = http_json(f"{API_BASE}/v1/account", desk.key)
    equity = float(account.get("equity") or 0)
    cash = float(account.get("cash") or 0)
    if equity <= 0:
        raise RuntimeError("equity unavailable")
    positions = {}
    for item in http_json(f"{API_BASE}/v1/positions", desk.key).get("items", []):
        if item.get("asset_class") == "prediction":
            positions[item["symbol"]] = item
    gross = sum(abs(float(p.get("market_value") or p.get("cost_basis") or 0))
                for p in positions.values())
    log(f"equity=${equity:,.2f} cash=${cash:,.2f} gross=${gross:,.2f} "
        f"positions={len(positions)}")

    now = time.time()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    state = desk.state
    if state["day"] != today:
        state["day"] = today
        state["day_start_equity"] = equity
        desk.save_state()
    day_return = equity / state["day_start_equity"] - 1 \
        if state["day_start_equity"] else 0.0
    log(f"day return {day_return:+.3%}")

    contracts = listed_contracts(desk.key)
    quotes = feed_quotes(set(contracts))
    picks = choose(contracts, quotes)
    log(f"listed={len(contracts)} quoted={len(quotes)} picks={len(picks)}")
    for pick in picks:
        log(f"  {pick['sleeve']} {pick['symbol']} mid={pick['mid']:.3f} "
            f"spread={pick['ask'] - pick['bid']:.3f} "
            f"ask_size={pick['ask_size']:,.0f}")

    # --- exits first: broken thesis, exhausted upside, brakes, profit locks
    halving = day_return <= BRAKE_HALVE and state["halved_on"] != today
    for symbol, pos in list(positions.items()):
        qty = float(pos.get("qty") or 0)
        if qty <= 0:
            continue
        avg_cost = float(pos.get("avg_cost") or 0)
        mark = float(pos.get("mark_price") or avg_cost)
        value = abs(float(pos.get("market_value") or qty * mark))
        profitable = mark > avg_cost > 0
        sleeve = state["sleeve"].get(symbol, "moderate")
        reason, fraction = "", 0.0
        if avg_cost and mark <= avg_cost - CUT_DROP:
            reason, fraction = "cut", 1.0
        elif sleeve == "moderate" and mark >= TAKE_PROFIT_PRICE:
            reason, fraction = "take-profit", 1.0
        elif now >= FULL_LOCK_AT and profitable and not state["full_lock_done"]:
            reason, fraction = "full-lock", 1.0
        elif now >= HALF_LOCK_AT and profitable and not state["half_lock_done"]:
            reason, fraction = "half-lock", 0.5
        elif halving:
            reason, fraction = "brake-halve", 0.5
        if not reason:
            continue
        sell_qty = str(pos.get("qty")) if fraction >= 1.0 \
            else floor_qty(qty * fraction)
        if float(sell_qty) <= 0:
            continue
        log(f"exit {reason} {symbol} mark={mark:.3f} cost={avg_cost:.3f} "
            f"value=${value:,.2f}")
        if desk.place(symbol, "sell", qty_text=sell_qty):
            gross -= value * fraction
            if fraction >= 1.0:
                positions.pop(symbol, None)
    if halving:
        state["halved_on"] = today
    if now >= HALF_LOCK_AT:
        state["half_lock_done"] = True
    if now >= FULL_LOCK_AT:
        state["full_lock_done"] = True
    desk.save_state()

    # --- entries: one top-up per market per UTC day, inside every cap
    if now >= DEADLINE - 3_600:
        log("inside the final hour: no new entries")
        return
    if day_return <= BRAKE_STOP:
        log("brake: day loss past the stop line, no new entries")
        return
    for pick in picks:
        symbol = pick["symbol"]
        if state["entered_on"].get(symbol) == today and symbol in positions:
            continue
        held_value = 0.0
        if symbol in positions:
            pos = positions[symbol]
            held_value = abs(float(pos.get("market_value")
                                   or pos.get("cost_basis") or 0))
        room = equity * pick["target"] - held_value
        if room < equity * 0.008:
            continue
        # Never ask for more than the visible ask can fill, and never let
        # the whole book pass the gross ceiling or the cash on hand.
        room = min(room, pick["ask_size"] * pick["ask"] * 0.8)
        room = min(room, equity * MAX_GROSS_FRAC - gross, cash * 0.95)
        if room < 100:
            continue
        if desk.place(symbol, "buy", notional=room):
            state["entered_on"][symbol] = today
            state["sleeve"][symbol] = pick["sleeve"]
            desk.save_state()
            gross += room
            cash -= room


def main() -> int:
    desk = Desk()
    poll = max(60, int(os.environ.get("POLL_SEC", "600")))
    once = "--once" in sys.argv or os.environ.get("ONCE") == "1"
    log(f"Measured Odds Desk starting commit8={desk.commit8} dry={desk.dry_run}")
    while True:
        try:
            cycle(desk)
        except Exception as exc:  # keep the desk alive through a bad cycle
            log(f"cycle error: {exc}")
        if once or time.time() > DEADLINE + 900:
            return 0
        time.sleep(poll)


if __name__ == "__main__":
    raise SystemExit(main())
