# Reusable Copilot CLI skills

These skills encode the Qlik→Power BI migration workflow so it can be re-run on
future migrations.

| Skill | Purpose |
|---|---|
| `qlik-to-powerbi` | Orchestrator - runs the full migration workflow end-to-end |
| `qvf-binary-extract` | Extract/inspect a modern binary Qlik Sense `.qvf` |
| `pbip-model-builder` | Build a clean star-schema Power BI model (TMDL) from SQL |
| `pbip-report-rewire` | Rewire report visuals onto a rebuilt model |

## Install

Copy the skill folders into your Copilot CLI skills directory:

```powershell
# Windows
Copy-Item -Recurse skills\* "$env:USERPROFILE\.copilot\skills\"
```

```bash
# macOS / Linux
cp -r skills/* ~/.copilot/skills/
```

Each skill's `SKILL.md` assumes this repository is cloned locally and refers to
its scripts under `src/` and `examples/`. Set `REPO` in the skill body (or keep
the repo on your `PATH`) so the skill can locate the scripts.
