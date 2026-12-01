"""When is a look worth its cost?

Each action is priced in the same currency, with user-editable costs:

* keep cutting   expected worn cuts before the next chance to reconsider, times the worn-cut price
* change         expected useful cuts thrown away, times the early-change price
* take a photo   the photo price, plus the better of the two above averaged over what the photo might
                 show (a preposterior average), judged with the error a fresh photo really has

The cheapest action wins. The policy never sees a photo it has not paid for: it is handed only the row
of the table for the photos taken so far.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

import numpy as np

from secondlook import calibrate
from secondlook.calibrate import MAX_AHEAD, Bands
from secondlook.models import Lab, State, Tools

KEEP, PHOTO, CHANGE, UNSURE = "KEEP CUTTING", "TAKE A PHOTO", "CHANGE TOOL", "CAN'T TELL"
WINDOW = 5  # cuts until keeping would be reconsidered anyway
POINTS = 9  # outcomes of a photo that are averaged over
UNSURE_GAP = 10  # at most one stop for CAN'T TELL in this many cuts


@dataclass(frozen=True)
class Costs:
    photo: float = 1.0
    worn_cut: float = 4.0
    early_cut: float = 0.5

    def __post_init__(self) -> None:
        for k, v in asdict(self).items():
            if not (np.isfinite(v) and 0 <= v <= 1000):
                raise ValueError(f"cost {k} must be between 0 and 1000")


@dataclass
class Table:
    """Every state a tool can be in: one row per (cut, last photo)."""

    tool: int
    n_cuts: int
    cut: np.ndarray
    photo_cut: np.ndarray
    pred: np.ndarray
    low: np.ndarray
    high: np.ndarray
    p_now: np.ndarray
    p_horizon: np.ndarray
    remaining: np.ndarray  # earliest, middle, latest
    disagree: np.ndarray
    novel: np.ndarray
    unsure: np.ndarray
    reason: np.ndarray
    worn_ahead: np.ndarray  # expected worn cuts in the window
    useful_ahead: np.ndarray  # expected useful cuts left
    worn_after: np.ndarray  # the same two after each possible photo
    useful_after: np.ndarray
    sensor: np.ndarray
    photo: np.ndarray
    photos: np.ndarray  # cuts with a usable photo
    rejected: np.ndarray  # cuts with a photo that failed the quality check
    index: dict[tuple[int, int], int]

    def row(self, cut: int, photo_cut: int) -> int:
        return self.index[(cut, photo_cut)]


def _ahead(b: Bands, pred: np.ndarray, st: State, limit: float) -> tuple[np.ndarray, np.ndarray]:
    grid = np.array([0, *sorted(b.growth)])
    curve = np.stack([b.p_within(pred, st, limit, int(h)) for h in grid], axis=1)
    curve = np.maximum.accumulate(curve, axis=1)
    every = np.stack([np.interp(np.arange(MAX_AHEAD + 1), grid, c) for c in curve])
    return every[:, 1 : WINDOW + 1].sum(axis=1), (1 - every[:, 1:]).sum(axis=1)


def build_table(lab: Lab, tools: Tools, tool: int, limit: float = 200.0, horizon: int = 10) -> Table:
    out = lab.outputs(tools, tool)
    b = calibrate.bands(lab, tools)
    shots = out.loc[out["photo"].notna(), "cut"].to_numpy()
    cuts, when = [], []
    for c in out["cut"]:
        for p in [-1, *shots[shots <= c]]:
            cuts.append(int(c))
            when.append(int(p))
    cut, photo_cut = np.array(cuts), np.array(when)
    st = lab.states(out, cut, photo_cut)
    pred = lab.fuse(tools, st)
    low, high = b.range(pred, st)
    p_now = b.p_at_least(pred, st, limit)
    worn, useful = _ahead(b, pred, st, limit)
    # what a photo taken now might show
    which = calibrate.bucket(st.x["has_photo"].to_numpy(), st.x["age"].to_numpy(float))
    qs = (np.arange(POINTS) + 0.5) / POINTS
    spread = np.array(
        [
            [calibrate.weighted_quantile(b.scores[i], b.weights[i], q) for q in qs]
            for i in range(len(calibrate.BUCKETS))
        ]
    )
    fresh = State(st.tool, cut, cut.copy(), st.x.assign(has_photo=1.0, age=0.0, sensor_at_photo=np.nan), st.y)
    wa, ua = np.empty((len(cut), POINTS)), np.empty((len(cut), POINTS))
    for j in range(POINTS):
        guess = np.clip(pred + spread[which, j] * calibrate.scale(pred), 0, None)
        wa[:, j], ua[:, j] = _ahead(b, guess, fresh, limit)
    novelty = b.novelty(calibrate.raw_matrix(lab, [tool])[0])
    row_of = {int(c): i for i, c in enumerate(out["cut"])}
    novel = np.array([novelty[row_of[c]] for c in cut]) > b.novelty_limit
    dead = np.array([out["n_dead"].to_numpy()[row_of[c]] for c in cut])
    is_fresh = (photo_cut >= 0) & (cut - photo_cut <= calibrate.FRESH)
    wide = (low < 0.5 * limit) & (high > 1.5 * limit)
    reason = np.full(len(cut), "", dtype=object)
    silent = ~np.isfinite(st.x["sensor"].to_numpy(float))
    reason[wide] = "the range is too wide to act on"
    reason[novel & ~is_fresh] = "the sensors sound unlike every training tool"
    reason[(dead >= 4) & ~is_fresh] = "too few sensor channels are alive"
    reason[silent & ~is_fresh] = "no usable sensor recording"
    table_index = {(int(c), int(p)): i for i, (c, p) in enumerate(zip(cut, photo_cut, strict=True))}
    return Table(
        tool=tool, n_cuts=len(out), cut=cut, photo_cut=photo_cut, pred=pred, low=low, high=high,
        p_now=p_now, p_horizon=b.p_within(pred, st, limit, horizon),
        remaining=b.remaining(pred, st, limit), disagree=b.disagreement(st), novel=novel,
        unsure=reason != "", reason=reason,
        # rounded here so the interface, which is sent rounded numbers, decides exactly the same
        worn_ahead=np.round(worn, 2), useful_ahead=np.round(useful, 1), worn_after=np.round(wa, 2),
        useful_after=np.round(ua, 1),
        sensor=st.x["sensor"].to_numpy(float), photo=st.x["photo"].to_numpy(float),
        photos=shots, rejected=np.array([], int), index=table_index,
    )  # fmt: skip


def prices(t: Table, i: int, costs: Costs, caution: float = 1.0) -> dict[str, float]:
    """``caution`` makes the rule fear worn cuts more than the probabilities say. It is chosen on training
    tools and only ever used for deciding; what happened is always settled at the real costs."""
    worn = costs.worn_cut * caution
    keep = worn * t.worn_ahead[i]
    change = costs.early_cut * t.useful_ahead[i]
    after = np.minimum(worn * t.worn_after[i], costs.early_cut * t.useful_after[i]).mean()
    return {KEEP: float(keep), CHANGE: float(change), PHOTO: float(costs.photo + after)}


def decide(
    t: Table, i: int, costs: Costs, *, can_look: bool, caution: float = 1.0
) -> tuple[str, dict[str, float]]:
    """The label for one state. CAN'T TELL overrides everything except a photo that could settle it."""
    p = prices(t, i, costs, caution)
    if t.unsure[i]:
        return UNSURE, p
    options = {k: v for k, v in p.items() if can_look or k != PHOTO}
    return min(options, key=lambda k: (options[k], k != KEEP)), p


@dataclass(frozen=True)
class Outcome:
    tool: int
    policy: str
    photos: int
    wasted_photos: int
    change_at: int | None
    worn_cuts: int
    unused_cuts: int
    missed: bool
    cost: float
    log: tuple[tuple[int, str], ...] = ()


def settle(
    tool: int, name: str, n: int, cross: int | None, change_at: int | None, photos: int, wasted: int,
    costs: Costs, log: list[tuple[int, str]] | None = None,
) -> Outcome:  # fmt: skip
    """Price what happened, using the true crossing. A change at cut c means c is the last cut made."""
    last = n - 1 if change_at is None else change_at
    end = n if cross is None else cross
    worn = max(0, last - end + 1) if cross is not None else 0
    unused = max(0, (end - 1) - last) if change_at is not None else 0
    cost = costs.photo * photos + costs.worn_cut * worn + costs.early_cut * unused
    missed = cross is not None and (change_at is None or change_at >= cross)
    return Outcome(tool, name, photos, wasted, change_at, worn, unused, missed, float(cost), tuple(log or ()))


def replay(
    t: Table, cross: int | None, costs: Costs, name: str = "look policy", look: str = "policy",
    every: int = 10, random_at: frozenset[int] = frozenset(), caution: float = 1.0,
) -> Outcome:  # fmt: skip
    """Run one tool from its first cut. Photos stay hidden until taken.

    ``look``: policy, never, always, every (nth cut), random (given cuts).
    """
    usable = set(int(c) for c in t.photos)
    last_photo, photos, wasted, last_unsure = -1, 0, 0, -UNSURE_GAP
    log: list[tuple[int, str]] = []
    for c in range(t.n_cuts):
        looked = False
        if (look == "always") or (look == "every" and c % every == every - 1) or c in random_at:
            photos, looked = photos + 1, True
            last_photo, wasted = (c, wasted) if c in usable else (last_photo, wasted + 1)
            log.append((c, PHOTO))
        while True:
            i = t.row(c, last_photo)
            action, _ = decide(t, i, costs, can_look=look == "policy" and not looked, caution=caution)
            if action == UNSURE:
                log.append((c, UNSURE))
                if look == "policy" and not looked and c - last_unsure >= UNSURE_GAP:
                    last_unsure, action = c, PHOTO
                else:
                    p = prices(t, i, costs, caution)
                    action = KEEP if p[KEEP] <= p[CHANGE] else CHANGE
            if action != PHOTO:
                break
            photos, looked = photos + 1, True
            log.append((c, PHOTO))
            last_photo, wasted = (c, wasted) if c in usable else (last_photo, wasted + 1)
        if action == CHANGE:
            log.append((c, CHANGE))
            return settle(t.tool, name, t.n_cuts, cross, c, photos, wasted, costs, log)
    return settle(t.tool, name, t.n_cuts, cross, None, photos, wasted, costs, log)


def fixed_change(tool: int, n: int, cross: int | None, at: int, costs: Costs, name: str) -> Outcome:
    return settle(tool, name, n, cross, at if at < n else None, 0, 0, costs)


def hindsight(tool: int, n: int, cross: int | None, costs: Costs) -> Outcome:
    at = None if cross is None else cross - 1
    return replace(settle(tool, "perfect hindsight", n, cross, at, 0, 0, costs), missed=False)


CAUTIONS = (1.0, 2.0, 4.0, 8.0, 16.0, 32.0)


def choose_caution(tables: list[tuple[Table, int | None]], costs: Costs, look: str = "policy") -> float:
    """The caution with the lowest total cost on training tools; the smallest one wins a tie."""
    total = {
        k: sum(replay(t, cross, costs, look=look, caution=k).cost for t, cross in tables) for k in CAUTIONS
    }
    return min(CAUTIONS, key=lambda k: (round(total[k], 6), k))


def threshold_change(sensor: np.ndarray, level: float) -> int:
    """First cut whose trailing mean of the sensor estimate reaches the level (or past the end)."""
    s = np.asarray(sensor, float)
    for c in range(len(s)):
        w = s[max(0, c - 2) : c + 1]
        w = w[np.isfinite(w)]
        if len(w) and w.mean() >= level:
            return c
    return len(s)
