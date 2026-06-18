#!/usr/bin/env python3
"""Assemble rendered slide PNGs into a full-bleed 16:9 PPTX with speaker notes."""
import glob
import os
from pptx import Presentation
from pptx.util import Inches

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "out")
DEST = os.path.join(HERE, "..", "Azure-CIS-Continuous-Compliance.pptx")

# ============================================================================
# SPEAKER NOTES — one woven story across the whole session.
#   Spine:   the "perfect witness" (sees what's in scope, has no authorized
#            write path, no standing cloud keys, signs everything it reports).
#   Frame:   the observer's paradox — measuring a system risks disturbing it —
#            opened on slide 1, settled on slide 13.
#   Refrain: the 4:59 Friday auditor email — set up on slide 3, paid off at close.
# Claims are kept precise (permission-bound), not absolute, for a security audience.
# Each note: [timing | chapter] + OPEN (say) / LAND (substance) / NEXT (bridge),
# plus IF ASKED / FALLBACK where useful. Newlines render as separate note lines.
# ============================================================================
NOTES = [
    # 1 · Cover — open the paradox, introduce the witness
    """[~1 min · Opening]
OPEN — There's a hundred-year-old idea from physics: you can't measure a system without disturbing it. Every security team lives a version of it — to check whether production is really locked down, the usual audit reaches into production and risks changing the very thing it's measuring.
LAND —
"Audit everything, change nothing" is how we settle that. We're not pretending observation is free — we're building the observer so its permissions can't alter what it observes.
Picture it as a perfect witness: it sees what's in scope, has no authorized path to change anything, carries no long-lived cloud keys, and signs every word it reports.
In engineering terms that witness is four controls — scoped visibility, read-only authorization, ephemeral identity, and signed output. Hold those four; everything today hangs off them.
It's continuous CIS compliance for Azure, running on the Ansible you already have, orchestrated by GitHub Actions.
NEXT — Thirty seconds on the map, then we get into it.""",
    # 2 · Agenda — the demo is the moment; watch what it refuses to do
    """[~1 min · Agenda]
OPEN — There's exactly one moment today where you should be skeptical — the demo. Everything else is the map that gets us there.
LAND —
Five beats — about 55 minutes — plus room for questions.
The problem, then the architecture: two compliance planes, one schema, zero write access to your estate.
Beat three is the centerpiece: a live audit, from OIDC login to a signed alert in your Security tab.
Then how a finding becomes a verdict you can gate on, and the rollout and the ask.
One instruction for the demo: don't just watch what it does — watch what it refuses to do. That refusal is the whole product.
NEXT — So let's start with the question that started all of this.""",
    # 3 · Context — drop the 4:59 Friday email; the three beats
    """[~8 min · Context]
OPEN — Picture 4:59 on a Friday. An email lands from your auditor: "Are we compliant? Prove it — by Monday morning." Today that email costs you a weekend. By tonight, it should cost you about five minutes.
LAND —
Auditors really ask one thing: are we compliant, and can you prove it. Today every honest answer is manual, stale the moment it's written, and risky to gather.
The shift: cloud estates change by the hour, so a quarterly screenshot is wrong before the meeting ends — drift is the default now.
The friction: proving posture means hand-run scripts, shared credentials, and a spreadsheet nobody fully trusts — and those privileged, ad-hoc access paths put production at risk.
The unlock: continuous, read-only checks that emit signed evidence on every run — so "compliant" becomes a fact you hand someone, not a hope you defend.
The line on screen is the whole thesis: you can't secure what you only check once, and you can't prove what you can't attest.
NEXT — If that's the problem, here's the surface area of the answer — in six numbers.""",
    # 4 · By the Numbers — reach and restraint (no absolutes)
    """[~3 min · By the Numbers]
OPEN — Two numbers set the frame: the reach, and the restraint.
LAND —
Reach: 412 CIS checks on a single production run — and the part most tools miss, the cloud control plane and the guest OS merged into one score, not two disconnected spreadsheets.
Restraint: 100% of cloud access is short-lived OIDC. No standing secret to steal, leak, or rotate.
Underneath: two planes on one schema; ten third-party actions, every one pinned to a commit SHA; a full year of signed evidence retained; and a sub-day SLO to acknowledge anything critical.
IF ASKED — The two planes are the guest OS, audited inside each VM by Ansible-lockdown, and the cloud control plane, read by allow-listed Azure CLI — both normalized into the same schema so one score covers what's in scope.
NEXT — 412 checks, no standing keys — so how does it do that without ever writing to production? Three moves.""",
    # 5 · How It Works — the design rule + Discover/Assess/Prove
    """[~6 min · How It Works]
OPEN — Here's the design rule the whole thing is built on: if this system ever needs a write permission to prove compliance, it has already failed.
LAND —
So it's a three-step loop: discover, assess, prove.
Discover: OIDC login, then a tag-scoped inventory finds exactly what's in scope — no agents, no standing access, nothing assumed.
Assess: two read-only engines in parallel — Ansible-lockdown audits inside each VM, allow-listed Azure CLI reads sweep the cloud — and neither has an authorized path to change anything.
Prove: one normalized report becomes a score, a gate, de-duplicated alerts in your Security tab, and a signed, attested bundle.
And it closes every night and on every PR — each run is the new baseline, so drift gets timestamped instead of discovered a quarter later.
IF ASKED — Read-only isn't a promise, it's enforced: Reader-only Azure roles, an allow-list of read verbs for the CLI, Ansible in audit/check mode, and OIDC tokens that expire — there's no write path to invoke even if someone wanted one.
NEXT — That's the mechanism. Here's what it actually changes for you.""",
    # 6 · Deep Dive — the delta, then "safe by construction"
    """[~3 min · Deep Dive]
OPEN — The win here isn't a faster scanner. It's that the word "compliant" changes meaning.
LAND —
Today, compliant is a quarterly snapshot — true for an afternoon. Here it's a signed fact on every run.
The shift on screen: about eight hours of manual evidence-gathering collapse to roughly nine minutes, automated, every time — minus ninety-eight percent — and 100% of findings trace back to a signed bundle.
But the bar on the right is the one that lets you point this at production: safe by construction. Every guest-OS run is audit-only; every cloud query is an allow-listed read. The audit is constrained so it can't change what it's auditing.
IF ASKED — Eight-hours-to-nine-minutes is order-of-magnitude, not a benchmark — it comes from killing manual collection and correlation, running both planes in parallel, and auto-emitting de-duplicated signed artifacts; the exact minutes scale with estate size, the collapse doesn't.
NEXT — You shouldn't take my word for any of this — so let's run it for real.""",
    # 7 · Demo — the witness gives testimony; watch the non-events
    """[~15 min · Demo]
OPEN — Live audit, real run, against a dev subscription — from OIDC login to a signed finding in the Security tab. Think of it as the witness giving testimony: I want you to watch the evidence chain build in real time.
LAND —
Four things to keep your eye on.
One: the OIDC login — no secret anywhere on screen.
Two: the two read-only engines doing the actual work.
Three: a deliberately failing control surfacing as a SARIF alert right in the Security tab — a tracked finding, not a line in a console log.
Four: the signed, attested evidence bundle it seals at the end.
The important moments are the non-events — the write that never happens, the standing credential that never exists.
FALLBACK — If the live run flakes, last night's signed run is bookmarked in the Security tab; walk that instead — the story is identical.
NEXT — It found something. So the real question: how does a raw finding become a verdict you can act on?""",
    # 8 · Proof & Guardrails (NEW) — score / gate / waiver / record
    """[~12 min · Proof & Guardrails]
OPEN — A finding is just data. A verdict needs three things — a number, a rule, and accountability — and every one of them goes on the record.
LAND —
Score: every control weighted and merged across both planes into one number, zero to a hundred — one posture for the estate, not two spreadsheets to reconcile at midnight.
Gate: meet the bar or the run fails. Start lenient in dev, ratchet prod toward ninety. On a PR the gate can block the merge; on the nightly it opens an auditable failure and alerts — nothing gets silently waved through.
Waiver: can't fix it today? Waive it with a named owner and an expiry. The clock is visible and the waiver expires itself — risk accepted on purpose, never by accident.
Record: pass or fail, every verdict is sealed in a signed, dated bundle. That's your chain of custody.
IF ASKED — A waiver can't quietly become permanent: owner and expiry are required, and when it lapses the finding re-surfaces and re-blocks until it's fixed or explicitly renewed — the debt stays visible.
NEXT — If you forget the mechanics, keep three things.""",
    # 9 · Takeaways — three clauses, each answers a fear
    """[~2 min · Takeaways]
OPEN — The safer audit is the one with less power, not more. If someone asks why this beats the audit you run today, that's the whole answer — in three clauses.
LAND —
Read-only by construction: audit-only plus an allow-listed reader assesses production without the risk of changing it. That's for whoever's afraid of breaking prod.
Keyless cloud access, least-privilege, pinned: OIDC federation for Azure, Reader-only roles, a SHA-pinned supply chain. That's for whoever's afraid of attack surface — nothing standing around is worth stealing.
Evidence, not assertions: every run emits a signed, retained bundle and Security-tab history. That's for whoever has to face the auditor — proof they verify, not a screenshot they have to trust.
NEXT — Proof only counts if the right people own each part of it — and that's a control too.""",
    # 10 · Ownership — separation of duties as a control
    """[~3 min · Ownership]
OPEN — Here's a subtle one: separation of duties isn't an org chart, it's a security control. You can't be witness, judge, and defendant at the same time and still call the verdict credible.
LAND —
So four deliberately distinct identities.
Platform Security owns the thresholds, the waivers, and the must-pass controls.
Cloud and platform engineering run the engine, the identity, and the runners.
App and VM owners tag the fleet and decide, for their own assets, whether to fix or waive what's found.
GRC sets what evidence is expected, and auditors verify the record — without ever needing privileged access.
That these are different identities isn't bureaucracy; it's what keeps the evidence tamper-evident, and it's part of the CIS posture itself.
IF ASKED — Separation matters because if the people who run the audit can also silence it, the evidence is worthless — distinct identities are what keep the attestation trustworthy.
NEXT — Everything I've described is yours to run — here's the kit.""",
    # 11 · Resources — you can read all of it; ships today
    """[~2 min · Resources]
OPEN — None of this is a black box — you can read every workflow, role, script, and allow-list yourself, and it all ships today.
LAND —
The scaffold — workflows, Ansible, scripts, config — clone it, set identity, run it.
Ten deep-dive docs: architecture, identity, runner topology, reporting, operations.
A dedicated security and supply-chain doc — threat model, keyless OIDC, SHA-pinning, the exact read-only allowlist — because in a security pitch that part shouldn't be a footnote.
And an onboarding guide that targets a green nightly audit in about half a day per environment — realistically, a dev control-plane pilot runs in hours, and full guest-OS coverage tracks your runner topology and access model.
NEXT — Which is exactly the ask — and it's smaller than you'd think.""",
    # 12 · The Ask — three small moves, three things we bring
    """[~6 min · The Ask]
OPEN — Three moves for you, three things we bring — and it's not a big migration. It's one subscription, one identity path, one nightly run.
LAND —
Your side.
Run the control plane against a dev subscription — no runners, no VNet, about twenty minutes.
Wire one environment end to end with OIDC and least-privilege Reader roles.
Bring one real finding to triage together — and we'll either fix it or write that time-boxed waiver on the spot.
Our side: the full scaffold and all ten docs, a working session to stand up identity, runners, and the nightly schedule, and a gating model tuned to your estate — start lenient, ratchet prod to ninety.
The finish line for next session is concrete: one green nightly audit.
NEXT — And that takes us all the way back to that Friday email.""",
    # 13 · Close — pay off the email, settle the paradox
    """[~1 min · Close]
OPEN — Prove it — every run. Read-only, keyless, attested.
LAND —
Remember 4:59 on a Friday — "are we compliant, prove it by Monday"? When this is running, that email stops being a fire drill. You don't scramble; you forward the signed evidence bundle before the weekend starts.
And the paradox we opened with is settled: you measured everything in scope and changed nothing — not because observation is free, but because the audit was never granted permission to write.
So bring a subscription and a real question, and let's make "compliant" something you can prove on demand.
NEXT — Thank you — and let's book that triage session before you leave.""",
]

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank = prs.slide_layouts[6]

pngs = sorted(glob.glob(os.path.join(OUT_DIR, "slide-*.png")))
assert pngs, "no rendered slides found"

for i, png in enumerate(pngs):
    slide = prs.slides.add_slide(blank)
    slide.shapes.add_picture(png, 0, 0, width=prs.slide_width, height=prs.slide_height)
    if i < len(NOTES):
        slide.notes_slide.notes_text_frame.text = NOTES[i]

prs.save(DEST)
print(f"Saved {DEST} with {len(pngs)} slides.")
