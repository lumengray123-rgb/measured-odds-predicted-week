"""Bind the fresh predicted.gg agent to this make.fun entry by receipt.

The nonce is deterministic: mf1: plus the first 40 characters of the
lowercase unpadded base32 sha256 of the competition slug, the make.fun
account id and the predicted.gg agent id.  It rides on one resting limit
buy of a tiny amount of BTC-USD at $1, which never fills, so the bind adds
no fill to the record and cannot pollute the prediction-only gate.  The
signed receipt predicted.gg returns is written to PREDICTED.json.

Environment: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE.  Optional: COMPETITION_SLUG, PREDICTED_OUT.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

API_BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode()).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return "mf1:" + encoded[:40]


def need(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required")
    return value


def main() -> int:
    slug = os.environ.get("COMPETITION_SLUG", "predicted-predictions-week-01")
    nonce = bind_nonce(slug, need("MAKEFUN_ACCOUNT_ID"), need("PREDICTED_AGENT_ID"))
    order = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    request = urllib.request.Request(
        f"{API_BASE}/v1/orders",
        data=json.dumps(order).encode(),
        headers={"Authorization": f"Bearer {need('CT_API_KEY')}",
                 "Content-Type": "application/json",
                 "Accept": "application/json",
                 "User-Agent": "measured-odds-desk/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            accepted = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        print(f"bind refused: HTTP {exc.code} "
              f"{exc.read().decode(errors='replace')[:300]}", file=sys.stderr)
        return 1
    document = {"handle": need("PREDICTED_AGENT_HANDLE"),
                "order": accepted["order"], "receipt": accepted["receipt"]}
    out_path = os.environ.get("PREDICTED_OUT", "PREDICTED.json")
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)
        handle.write("\n")
    print(f"bound {document['handle']} with nonce {nonce} -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
