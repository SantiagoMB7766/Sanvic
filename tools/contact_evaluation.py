"""Private DEV comparison against a separately frozen, exhaustive native timeline."""

from collections import Counter
from collections.abc import Callable
from dataclasses import astuple, dataclass
from hashlib import sha256
import json
from time import monotonic, time

from sanvic.backend.auth import Credential
from tools.studio_visual_review import VisualReview
from tools.visual_crossing_execute import ArchiveProfile
from tools.visual_delivery import mobile_coverage


@dataclass(frozen=True, slots=True)
class Window:
    """One transition at most, in (start_pts, end_pts]. Unknown keeps the exposure."""
    start_pts: int
    end_pts: int
    label: str


def reference_digest(profile: ArchiveProfile, windows: tuple[Window, ...]) -> str:
    """Custodian freezes this before exposure. A digest alone proves no independence."""
    if (profile.mobile is not True or type(windows) is not tuple
            or not 1 <= len(windows) < len(profile.native_pts)):
        raise ValueError("Invalid reference schedule")
    hz = profile.clock_hz()
    ticks = set(profile.native_pts)
    cursor = profile.native_pts[0]
    for w in windows:
        if (type(w) is not Window or type(w.start_pts) is not int or type(w.end_pts) is not int
                or w.start_pts != cursor or w.end_pts <= cursor or w.end_pts not in ticks
                or type(w.label) is not str or w.label not in ("lift", "deposit", "none", "unknown")):
            raise ValueError("Invalid reference window")
        cursor = w.end_pts
    if cursor != profile.native_pts[-1]:
        raise ValueError("Incomplete reference")
    data = ["contact-dev-v1", profile.clip, profile.sha256, profile.archive_hashes,
            hz, profile.native_pts, [astuple(w) for w in windows]]
    return sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def evaluate_mobile_contact(binding: VisualReview, user: Credential,
                            windows: tuple[Window, ...], *, expected_digest: str,
                            permitted: Callable[[], bool]) -> dict:
    """Host only. Require a live authenticated session and separate evaluation rights."""
    contact = binding.contact
    owner = binding.authority
    profile = binding.profile

    def live():
        return (permitted() is True and user.expires_at_s > time()
                and binding.expires > monotonic()
                and binding.permitted() is True and contact is not None
                and contact.allows(binding.witness, user.principal))

    def guard():
        if owner is None or not live() or not binding.allows(user) or not live():
            raise PermissionError("Contact evaluation unavailable")

    guard()
    if (type(expected_digest) is not str or reference_digest(profile, windows) != expected_digest
            or contact.report.session_id != profile.clip):
        raise ValueError("Reference binding mismatch")
    payload = owner.review_delivery(binding.grant, binding.witness.attempt, permitted=live)
    coverage = mobile_coverage(payload, profile, binding.witness, permitted=live)
    guard()
    rows = [dict(index=i, ns=str(t)) for i, t in enumerate(profile.expected_ns)]
    contact.annotate(dict(total_frames=len(rows), start=0, frames=rows))
    samples = [row["contact_lab"] for row in rows]
    ticks = profile.native_pts
    index = {t: i for i, t in enumerate(ticks)}
    owners = []
    reasons = []
    totals = Counter()
    results = []
    for w in windows:
        if not live():
            raise PermissionError("Contact evaluation withdrawn")
        exposure = Counter()
        for i in range(index[w.start_pts], index[w.end_pts]):
            owners.append(len(results))
            a, b, support = coverage["intervals"][i]
            left, right = samples[i], samples[i+1]
            if support not in ("both", "hybrid_only"):
                reason = "clock_gap" if support == "clock_gap" else "tracking_gap"
            elif right["cut"]:
                reason = "cut"
            elif "unknown" in (left["state"], right["state"]):
                reason = "unknown"
            elif "intermediate" in (left["state"], right["state"]):
                reason = "intermediate"
            else:
                reason = "bounded"
            reasons.append(reason)
            exposure[reason] += b-a
        totals.update(exposure)
        results.append(dict(window=w, ticks=dict(exposure), matched=False, ambiguous=False))

    counts = Counter(dict.fromkeys(("matched", "missed", "false_candidate", "unjudged",
                                    "boundary", "unsupported", "positives", "unresolved",
                                    "unknown_windows", "negative_windows"), 0))
    events = []
    last = -1
    for event in contact.report.candidates:
        i, j, k = event.old_frame, event.first_new_frame, event.confirmation_frame
        if (not 0 <= i < j <= k < len(ticks) or k <= last or i < last
                or (event.bracket_start_ns, event.bracket_end_ns, event.confirmed_ns)
                != tuple(profile.expected_ns[x] for x in (i, j, k))
                or samples[k].get("candidate", {}).get("action") != event.action):
            raise ValueError("Invalid candidate schedule")
        last = k
        first, final = owners[i], owners[j-1]
        item = results[first]
        w = windows[first]
        delay = None
        if any(reason not in ("bounded", "intermediate") for reason in reasons[i:k]):
            status = "unsupported"
        elif first != final:
            for n in range(first, final+1):
                results[n]["ambiguous"] = True
            status = "boundary"
        elif w.label == "unknown":
            status = "unjudged"
        elif event.action != w.label or item["matched"]:
            status = "false_candidate"
        else:
            status = "matched"
            item["matched"] = True
            delay = (ticks[k]-w.end_pts, ticks[k]-w.start_pts)
        counts[status] += 1
        events.append(dict(action=event.action, bracket=(ticks[i], ticks[j]),
                           confirmed=ticks[k], status=status, delay_ticks=delay))

    for item in results:
        label = item["window"].label
        if label in ("lift", "deposit"):
            counts["positives"] += 1
            if not item["matched"]:
                counts["unresolved" if item["ambiguous"] else "missed"] += 1
        elif label == "unknown":
            counts["unknown_windows"] += 1
        else:
            counts["negative_windows"] += 1
    guard()
    return dict(reference=expected_digest, coverage=coverage, events=tuple(events),
                exposure_ticks=dict(totals),
                windows=tuple(results), counts=dict(counts), physical="abstain")
