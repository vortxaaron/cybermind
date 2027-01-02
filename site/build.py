"""Build docs/ (the GitHub Pages site).

site/home/ becomes the home page. static/mcp_dashboard.html becomes dashboard/.

Run from anywhere:  python site/build.py
Each replacement must match exactly once, so dashboard edits that would break
the website stop the build.
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE, DOCS = ROOT / "site", ROOT / "docs"
DASHBOARD = DOCS / "dashboard"
recorded = json.loads((SITE / "recorded.json").read_text(encoding="utf-8"))
day = recorded["recorded_utc"][:10]

BANNER = f"""<div class="notice teal" id="demo-banner" style="margin-bottom:16px"><strong>Recorded website demo.</strong> This page replays outputs saved from the local Python app. Offline results were recorded on {day}. No AI model or server runs here, and your clicks stay in this browser tab. Agent timelines are slowed down for playback. <a href="../" style="color:var(--teal)">← CyberMind home</a></div>
"""
REPLACEMENTS = [
    ("</style>", ".controls label{min-width:0;max-width:100%}#case-select{width:100%}</style>"),
    # Let the tab bar scroll inside narrow screens instead of widening the page.
    ("@media(max-width:1020px){.app{grid-template-columns:1fr}",
     "@media(max-width:1020px){.app{grid-template-columns:minmax(0,1fr)}.side{min-width:0}"),
    ("<script>\n'use strict';", "<script src=\"demo-api.js\"></script>\n<script>\n'use strict';"),
    ('<meta name="viewport" content="width=device-width,initial-scale=1">',
     '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
     '<meta name="description" content="Interactive recorded demo of CyberMind, a security gateway for AI agent tool calls.">\n'
     '<link rel="icon" href="data:,">'),
    ('<div id="global-message"', BANNER + '<div id="global-message"'),
    ('<input type="password" id="token"', '<input type="hidden" id="token"'),
    ('<button id="connect" class="small">', '<button id="connect" class="small hidden">'),
    ("One local dashboard · Synthetic tool effects<br>No Docker or cloud gateway required",
     "Recorded website demo<br>Synthetic tool effects"),
    ('<option value="live">Live LLM · API costs</option>',
     '<option value="live" disabled>Live LLM · local app only</option>'),
    ("Start a standard MCP stdio session. The dashboard displays",
     "Replay a recorded MCP stdio session. The dashboard displays"),
    ("Ready to launch after connecting your reviewer token.", "Ready. Choose a scenario and run the Agent."),
    ("Connect to see audit history.", "No gateway events yet"),
    ("Live LLM uses the model configured in .env and may incur API charges. Compare Both runs the same cases and repetitions for each agent.",
     "Live LLM shows a saved GPT-4.1-mini run from December 29, 2026 (complete suite, one repetition). Compare Both shows it beside the Offline Agent."),
    ('<option value="live">Live LLM</option>', '<option value="live">Live LLM · saved run</option>'),
    ("  if(live&&!confirm('Run '+episodes+' live episodes with your configured model? Synthetic prompts go to your provider. Each episode may incur multiple API charges.'))return;\n", ""),
    ("    controls.forEach(id=>$(id).disabled=false);", "    controls.forEach(id=>$(id).disabled=false);\n    syncBenchMode();"),
    ("'Benchmark complete · '+", "'Recorded benchmark loaded · '+"),
    ("localhost only · ", "recorded website demo · "),
]

html = (ROOT / "static" / "mcp_dashboard.html").read_text(encoding="utf-8")
for old, new in REPLACEMENTS:
    if html.count(old) != 1:
        raise SystemExit(f"Expected exactly one match, found {html.count(old)}: {old[:80]!r}")
    html = html.replace(old, new)

shutil.rmtree(DOCS, ignore_errors=True)  # docs/ is entirely generated
shutil.copytree(SITE / "home", DOCS)
(DOCS / ".nojekyll").touch()
(DASHBOARD / "data").mkdir(parents=True)
(DASHBOARD / "index.html").write_text(html, encoding="utf-8")
shutil.copy(SITE / "demo-api.js", DASHBOARD / "demo-api.js")
for name in ("recorded.json", "live-recorded.json"):
    shutil.copy(SITE / name, DASHBOARD / "data" / name)
print("built", DOCS)
