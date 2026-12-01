from decimal import Decimal

RESULTS = ("win", "loss", "void", "push")


def compute_stats(rows) -> dict:
    """rows: iterable of (result, odds, stake). Units: win=stake*(odds-1), loss=-stake,
    void/push=0. ROI = units / stake on win+loss picks."""
    w = l = v = 0
    units = staked = Decimal(0)
    for result, odds, stake in rows:
        odds, stake = Decimal(odds), Decimal(stake)
        if result == "win":
            w += 1; units += stake * (odds - 1); staked += stake
        elif result == "loss":
            l += 1; units -= stake; staked += stake
        else:
            v += 1
    roi = (units / staked * 100) if staked else Decimal(0)
    return {"wins": w, "losses": l, "voids": v, "units": units.quantize(Decimal("0.01")),
            "staked": staked.quantize(Decimal("0.01")), "roi": roi.quantize(Decimal("0.01"))}
