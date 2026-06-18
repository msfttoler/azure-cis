#!/usr/bin/env python3
"""Assemble rendered slide PNGs into a full-bleed 16:9 PPTX with speaker notes."""
import glob
import os
from pptx import Presentation
from pptx.util import Inches

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "out")
DEST = os.path.join(HERE, "..", "Azure-CIS-Continuous-Compliance.pptx")

NOTES = [
    # 1 cover
    "Set the frame: this is about PROVING CIS compliance continuously, not scanning "
    "faster. 'Audit everything, change nothing' is the whole promise — full coverage, "
    "zero write access to their estate.",
    # 2 agenda
    "About 55 minutes plus buffer. Flag that the live audit (item 3) is the centerpiece; "
    "everything else exists to frame it. Adjust timings to the room.",
    # 3 context
    "Land the pain in their words: today 'are we compliant?' triggers a manual scramble "
    "that's stale immediately and risky to even run. Three beats — drift is constant, the "
    "manual audit is fragile, the unlock is continuous, signed proof.",
    # 4 numbers
    "Anchor scale and safety: 412 checks across BOTH planes in a single run; 100% keyless "
    "OIDC — there is no standing secret to steal. Supporting: two planes/one schema, "
    "SHA-pinned actions, a year of attested evidence, sub-day MTTA on criticals.",
    # 5 flow
    "The mental model: Discover -> Assess -> Prove. Stress that both engines are READ-ONLY "
    "and run in parallel, and that every night and every PR resets the baseline so drift "
    "cannot hide.",
    # 6 deep dive
    "Sell the delta, then the safety. Hours of manual evidence-gathering collapse to minutes, "
    "automated, every run — and every finding is traceable to a signed bundle. The callout is "
    "the key line: audit-only guest checks + allow-listed cloud reads = the audit can never "
    "change what it audits.",
    # 7 demo
    "The moment. Tell them exactly what to watch: OIDC login with no secret in sight, the "
    "read-only engines, a failing control surfacing as a SARIF alert in the Security tab, and "
    "the attested evidence bundle. Run against a dev subscription.",
    # 8 takeaways
    "If they keep three things: read-only by construction, keyless / least-privilege / pinned, "
    "and evidence over assertions. Each maps to a buyer concern — safety, attack surface, audit.",
    # 9 ownership
    "Separation of duties is a control, not an org chart. Policy owners, operators, workload "
    "owners, and evidence consumers are deliberately distinct identities — which is itself part "
    "of the CIS posture.",
    # 10 resources
    "Everything to self-serve: the scaffold (workflows, Ansible, scripts, config), ten deep-dive "
    "docs, the dedicated security & supply-chain doc, and the half-day onboarding guide. Offer "
    "to walk it together.",
    # 11 ask
    "Make it concrete and small: a control-plane run in dev (20 minutes, no runners/VNet), wire "
    "one environment with OIDC and Reader roles, and bring a real finding to triage. We bring the "
    "scaffold, a working session, and a gate tuned to their estate.",
    # 12 close
    "Repeat the promise: prove it, every run. Read-only, keyless, attested. Invite a subscription "
    "and a question, and convert this into a working session.",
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
