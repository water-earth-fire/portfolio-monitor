import os
import requests

# ── Ripple NAV constants (2026) ───────────────────────────────────────────────
SHARES          = 160_000_000
LOCKED_XRP      = 34_200_000_000
UNLOCKED_XRP    =  7_800_000_000
ACQUISITIONS    =  4_250_000_000   # GTreasury, Hidden Road, etc.

# ── Deribit ───────────────────────────────────────────────────────────────────
DERIBIT = "https://www.deribit.com/api/v2/"


def xrp_price_usd():
    resp = requests.get(
        "https://api.coingecko.com/api/v3/simple/price",
        params={"ids": "ripple", "vs_currencies": "usd"},
        timeout=10,
    )
    return resp.json()["ripple"]["usd"]


def ripple_nav(price):
    xrp_per_share   = (LOCKED_XRP + UNLOCKED_XRP) / SHARES
    xrp_nav         = xrp_per_share * price
    acq_per_share   = ACQUISITIONS / SHARES
    nav_per_share   = xrp_nav + acq_per_share
    fv_5x           = nav_per_share / 5
    return nav_per_share, fv_5x


def deribit_stats():
    token = _deribit_auth()
    headers = {"Authorization": f"Bearer {token}"}

    def index(coin):
        name = f"{coin.lower()}_usd"
        return requests.get(f"{DERIBIT}public/get_index_price",
                            params={"index_name": name}, timeout=10).json()["result"]["index_price"]

    btc_px  = index("BTC")
    eth_px  = index("ETH")
    usdc_px = index("USDC")

    def account(currency):
        return requests.get(f"{DERIBIT}private/get_account_summary",
                            headers=headers, params={"currency": currency},
                            timeout=10).json()["result"]

    btc  = account("BTC")
    eth  = account("ETH")
    usdc = account("USDC")

    nav = (btc["equity"] * btc_px) + (eth["equity"] * eth_px) + (usdc["equity"] * usdc_px)
    mm  = btc["maintenance_margin"] * btc_px
    mm_pct = (mm / nav * 100) if nav > 0 else 0

    positions = requests.get(f"{DERIBIT}private/get_positions",
                             headers=headers,
                             params={"currency": "USDC", "kind": "option"},
                             timeout=10).json()["result"]
    xrp_notional = sum(p["size"] for p in positions if "XRP" in p["instrument_name"])

    return mm_pct, xrp_notional


def _deribit_auth():
    resp = requests.get(
        f"{DERIBIT}public/auth",
        params={
            "grant_type":    "client_credentials",
            "client_id":     os.environ["DERIBIT_CLIENT_ID"],
            "client_secret": os.environ["DERIBIT_CLIENT_SECRET"],
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["result"]["access_token"]


def send_telegram(text):
    token   = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
        timeout=10,
    )


if __name__ == "__main__":
    price              = xrp_price_usd()
    nav_per_share, fv  = ripple_nav(price)
    mm_pct, xrp_notl   = deribit_stats()

    msg = (
        f"📉 *DRB MM:* {mm_pct:.2f}%  |  🌀 *XRP Notional:* {xrp_notl:,.0f}\n"
        f"*XRP:* ${price:,.2f}  |  *NAV/sh:* ${nav_per_share:.0f}  |  *FV 5x:* ${fv:.0f}"
    )
    send_telegram(msg)
