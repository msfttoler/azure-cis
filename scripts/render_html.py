#!/usr/bin/env python3
"""Render an HTML dashboard, a Markdown job summary, and a PR comment.

Outputs:
  --out <file.html>            self-contained HTML dashboard
  --summary <path>             Markdown appended to $GITHUB_STEP_SUMMARY (optional)
  <out-dir>/pr-comment.md      compact Markdown for the PR comment
"""
from __future__ import annotations

import argparse
import html
import os
import sys
from typing import Any

from _common import SEVERITIES, load_json

STATUS_BADGE = {"pass": "✅", "fail": "❌", "error": "⚠️", "waived": "🟡"}


def _score_color(score: float) -> str:
    if score >= 90:
        return "#1a7f37"
    if score >= 75:
        return "#9a6700"
    return "#cf222e"


def _failures(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {s: i for i, s in enumerate(reversed(SEVERITIES))}
    fails = [f for f in findings if f["status"] in ("fail", "error")]
    return sorted(fails, key=lambda f: order.get((f.get("severity") or "medium").lower(), 99))


def render_html(report: dict[str, Any]) -> str:
    meta = report["metadata"]
    s = report["summary"]
    color = _score_color(s["score"])
    rows = []
    for f in _failures(report["findings"]):
        rows.append(
            "<tr>"
            f"<td>{STATUS_BADGE.get(f['status'], '')}</td>"
            f"<td><code>{html.escape(str(f.get('id')))}</code></td>"
            f"<td>{html.escape(f.get('title', ''))}</td>"
            f"<td><span class='sev sev-{html.escape((f.get('severity') or 'medium'))}'>"
            f"{html.escape((f.get('severity') or 'medium'))}</span></td>"
            f"<td>{html.escape(f.get('plane', ''))}</td>"
            f"<td>{html.escape(str(f.get('target', '')))}</td>"
            f"<td>{html.escape(f.get('remediation', ''))}</td>"
            "</tr>"
        )
    sev_rows = "".join(
        f"<tr><td>{sev}</td><td>{s['by_severity'].get(sev, {}).get('total', 0)}</td>"
        f"<td>{s['by_severity'].get(sev, {}).get('failed', 0)}</td></tr>"
        for sev in reversed(SEVERITIES)
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CIS Compliance — {html.escape(meta['environment'])}</title>
<style>
  body{{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;margin:0;background:#f6f8fa;color:#1f2328}}
  header{{background:#0d1117;color:#fff;padding:24px 32px}}
  h1{{margin:0;font-size:20px}} .sub{{color:#aeb6c0;font-size:13px;margin-top:4px}}
  .wrap{{max-width:1100px;margin:24px auto;padding:0 16px}}
  .cards{{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:24px}}
  .card{{background:#fff;border:1px solid #d0d7de;border-radius:12px;padding:18px 22px;flex:1;min-width:160px}}
  .score{{font-size:42px;font-weight:700;color:{color}}}
  table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #d0d7de;border-radius:12px;overflow:hidden}}
  th,td{{text-align:left;padding:10px 12px;border-bottom:1px solid #eaeef2;font-size:13px;vertical-align:top}}
  th{{background:#f6f8fa}}
  .sev{{padding:2px 8px;border-radius:20px;font-size:11px;font-weight:600;text-transform:uppercase}}
  .sev-critical{{background:#ffebe9;color:#cf222e}} .sev-high{{background:#fff1e5;color:#bc4c00}}
  .sev-medium{{background:#fff8c5;color:#7d4e00}} .sev-low{{background:#ddf4ff;color:#0969da}}
  .sev-none{{background:#eaeef2;color:#57606a}}
  h2{{font-size:15px;margin:24px 0 8px}}
</style></head>
<body>
<header>
  <h1>Azure CIS Compliance Report</h1>
  <div class="sub">Environment: <b>{html.escape(meta['environment'])}</b> ·
   Planes: {html.escape(', '.join(meta.get('planes', [])) or 'none')} ·
   Generated: {html.escape(meta.get('generated_at', ''))}</div>
</header>
<div class="wrap">
  <div class="cards">
    <div class="card"><div>Overall score</div><div class="score">{s['score']}%</div></div>
    <div class="card"><div>Passed</div><div class="score" style="color:#1a7f37">{s['passed']}</div></div>
    <div class="card"><div>Failed</div><div class="score" style="color:#cf222e">{s['failed']}</div></div>
    <div class="card"><div>Waived</div><div class="score" style="color:#9a6700">{s['waived']}</div></div>
    <div class="card"><div>Errored</div><div class="score" style="color:#57606a">{s['errored']}</div></div>
  </div>
  <h2>By severity</h2>
  <table><thead><tr><th>Severity</th><th>Total</th><th>Failed</th></tr></thead><tbody>{sev_rows}</tbody></table>
  <h2>Open findings ({len(_failures(report['findings']))})</h2>
  <table><thead><tr><th></th><th>ID</th><th>Title</th><th>Severity</th><th>Plane</th><th>Target</th><th>Remediation</th></tr></thead>
  <tbody>{''.join(rows) or '<tr><td colspan=7>No open findings 🎉</td></tr>'}</tbody></table>
</div></body></html>
"""


def render_markdown(report: dict[str, Any], top: int = 15) -> str:
    meta, s = report["metadata"], report["summary"]
    lines = [
        f"## 🛡️ Azure CIS Compliance — `{meta['environment']}`",
        "",
        f"**Score: {s['score']}%** · ✅ {s['passed']} passed · ❌ {s['failed']} failed · "
        f"🟡 {s['waived']} waived · ⚠️ {s['errored']} errored · "
        f"planes: {', '.join(meta.get('planes', [])) or 'none'}",
        "",
        "| Severity | Total | Failed |",
        "| --- | ---: | ---: |",
    ]
    for sev in reversed(SEVERITIES):
        b = s["by_severity"].get(sev, {})
        if b.get("total"):
            lines.append(f"| {sev} | {b.get('total', 0)} | {b.get('failed', 0)} |")
    fails = _failures(report["findings"])
    if fails:
        lines += ["", f"### Top open findings (showing {min(top, len(fails))} of {len(fails)})",
                  "", "| Sev | ID | Title | Target |", "| --- | --- | --- | --- |"]
        for f in fails[:top]:
            lines.append(
                f"| {f.get('severity', '')} | `{f.get('id')}` | "
                f"{f.get('title', '')[:80]} | {str(f.get('target', ''))[:60]} |"
            )
    else:
        lines += ["", "🎉 No open findings."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary", default=None, help="path to $GITHUB_STEP_SUMMARY")
    args = ap.parse_args()

    report = load_json(args.input)

    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(render_html(report))

    md = render_markdown(report)
    pr_path = os.path.join(os.path.dirname(args.out) or ".", "pr-comment.md")
    with open(pr_path, "w", encoding="utf-8") as fh:
        fh.write(md)

    if args.summary:
        try:
            with open(args.summary, "a", encoding="utf-8") as fh:
                fh.write(md)
        except OSError as exc:
            print(f"::warning::Could not write job summary: {exc}")

    print(f"Wrote HTML -> {args.out} and PR comment -> {pr_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
