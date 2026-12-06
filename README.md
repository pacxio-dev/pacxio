# pacxio

**AI packaging design to print-ready factory files — boxes, pouches and bottle labels from a prompt.**

[![PyPI version](https://img.shields.io/pypi/v/pacxio?color=2337FF)](https://pypi.org/project/pacxio/)
[![License: MIT](https://img.shields.io/badge/License-MIT-0B0B0D.svg)](LICENSE)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-dev.pacxio%2Fpacxio-2337FF)](https://pacxio.dev/install)
[![Glama MCP](https://glama.ai/mcp/servers/pacxio-dev/pacxio/badges/score.svg)](https://glama.ai/mcp/servers/pacxio-dev/pacxio)
[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)

Design real, manufacturable packaging — folding cartons, mailer boxes, pouches and bottle labels — without drawing dielines by hand or redrawing broken AI mockups. Describe your product and dimensions to get a parametric dieline, a layered CMYK print PDF and native layered Adobe Illustrator (`.ai`) production file rebuilt from your approved concept, named spot finish plates (foil, spot UV, emboss), and a preflighted factory pack.

Dielines (DXF R12, CF2, vector PDF, SVG) for **most FEFCO and ECMA styles, flexible pouches and bottle/cup labels**, interactive 3D folding previews, and the local Workbench are open source (MIT, runs locally). The **source-layered blueprint pipeline** (auto-measurement, native vector typography/tables/barcodes, 6+1 atomic print tracks, fidelity gates, and 300 ppi PDF/X-4 + native layered `.ai` export) runs via the pacxio cloud service. Works inside **Claude Code, Codex, Antigravity, WorkBuddy** and any stdio MCP client (`dev.pacxio/pacxio`), or try the browser dieline generator.

[Website](https://pacxio.dev/) · [Online Generator](https://pacxio.dev/generator) · [Structure Library](https://pacxio.dev/structures) · [Guides](https://pacxio.dev/guides) · [Install](https://pacxio.dev/install) · [Docs](https://pacxio.dev/docs) · [Examples](https://pacxio.dev/examples) · [PyPI](https://pypi.org/project/pacxio/)

---

## See it in action

A 51-second walkthrough: a brief in your coding agent, design choices, dieline approval and the local packaging workbench.

https://github.com/user-attachments/assets/a0312f38-b2d6-444b-a0ae-4d56e6c51edf

[Watch on pacxio.dev](https://pacxio.dev/#demo) · [Try the free browser dieline generator (no install) →](https://pacxio.dev/generator)

## Made with pacxio — Concept to print-ready dieline

Every project below starts from an AI concept to agree the visual direction, then rebuilds the final production file on the exact parametric dieline — native outlined typography, vector tables and barcodes, clean bleed, and press-ready CMYK + named spot finish plates.

| Concept | Print-ready dieline |
|---|---|
| ![pacxio Dieline Tee concept](https://pacxio.dev/assets/gallery/tee-concept.webp)<br>**pacxio Dieline Tee**<br>`FEFCO 0427 mailer · 280 × 210 × 60 mm · Gradient + silver foil` | ![pacxio Dieline Tee print-ready dieline](https://pacxio.dev/assets/gallery/tee-dieline.webp?v=3) |
| ![Tidewell Dash Cordless Handheld Vacuum concept](https://pacxio.dev/assets/gallery/tidewell-concept.webp)<br>**Tidewell Dash Cordless Handheld Vacuum**<br>`Crash-lock bottom · 150 × 105 × 420 mm · Gloss film, emboss + spot UV` | ![Tidewell Dash Cordless Handheld Vacuum print-ready dieline](https://pacxio.dev/assets/gallery/tidewell-dieline.webp?v=3) |
| ![Saltwick Sea Salt Kettle Chips concept](https://pacxio.dev/assets/gallery/saltwick-concept.webp)<br>**Saltwick Sea Salt Kettle Chips**<br>`Stand-up pouch · 160 × 230 × 90 mm · Flexible film` | ![Saltwick Sea Salt Kettle Chips print-ready dieline](https://pacxio.dev/assets/gallery/saltwick-dieline.webp?v=3) |
| ![Brackenfold Granola concept](https://pacxio.dev/assets/gallery/granola-concept-r27.webp)<br>**Brackenfold Granola**<br>`Auto-lock bottom · 130 × 60 × 200 mm · Die-cut window` | ![Brackenfold Granola print-ready dieline](https://pacxio.dev/assets/gallery/granola-dieline.webp?v=2) |
| ![Vera Noir 78% Single Origin Dark Cacao concept](https://pacxio.dev/assets/gallery/veranoir-concept.webp)<br>**Vera Noir 78% Single Origin Dark Cacao**<br>`Reverse tuck end · 95 × 45 × 155 mm · Black card, PET window + gold foil` | ![Vera Noir 78% Single Origin Dark Cacao print-ready dieline](https://pacxio.dev/assets/gallery/veranoir-dieline.webp?v=1) |

[Explore more examples, multi-angle proofs and full specs →](https://pacxio.dev/examples)

## Try locally in 10 seconds (no account required)

Generate a parametric FEFCO 0427 mailer dieline and preview right from your terminal with [uv](https://docs.astral.sh/uv/):

```bash
uvx pacxio structures preview 0427 --L 280 --W 210 --H 60 --out preview/
```

Or connect from any stdio MCP client via the Official MCP Registry (`dev.pacxio/pacxio`):

```bash
uvx pacxio mcp serve
```

## Install in your AI agent

Paste one line into **Claude Code, Codex, Antigravity or WorkBuddy** (inside a project folder):

```text
Read pacxio.dev/install to install pacxio
```

Or install manually with [uv](https://docs.astral.sh/uv/):

```bash
uv tool install pacxio
pacxio setup --agent claude-code --yes   # or --agent codex | --agent antigravity
pacxio mcp doctor
```

For **WorkBuddy** (run inside your project folder):

```bash
pacxio setup --agent workbuddy --scope user --yes
pacxio mcp doctor --client workbuddy
```

Restart your agent after setup, then try a brief:

```text
Make a T-shirt mailer, 280 × 210 × 60 mm.
Show me the dieline before we work on the artwork.
```

[Full installation guide →](https://pacxio.dev/install)

## Source-layered blueprint pipeline

Instead of flattening AI mockups onto a box, pacxio separates structure, copy, graphic artwork and finishes into native print layers via four first-class MCP tools (also available on the CLI):

1. **`restore_measure`** (`pacxio restore measure`) — auto-measures confirmed flat proofs into a millimeter-accurate `blueprint.json` with exact font sizes, vector tables, divider rules, cross-panel merged art slots, visual reuse links, and reference crops.
2. **`restore_blueprint`** (`pacxio restore blueprint`) — builds the substrate/background, native vector tables/rules/cards/barcodes, and outlined engine typography, returning text-free `asset_tasks` (with dual reference images, recommended aspect sizes, and print track hints).
3. **`restore_ingest`** (`pacxio restore ingest`) — routes each text-free artwork into the right **6+1 atomic print track** (`vector_discrete`, `vector_gradient`, `raster_continuous`, `pattern` + orthogonal named-spot finish plates) while enforcing `ASPECT` distortion and 3-axis `FIDELITY` gates.
4. **`restore_polish`** (`pacxio restore polish`) — runs cross-panel seam alignment, renders the 2D dieline confirmation proof, executes full 300 ppi preflight, and generates the verification mockup.

## Open-source core and cloud service

| On your machine · this repository · MIT | On the pacxio cloud service |
|---|---|
| Parametric dielines for most FEFCO & ECMA box styles, flexible pouches and bottle/cup labels | Source-layered blueprint pipeline (`restore_measure` → `restore_blueprint` → `restore_ingest` → `restore_polish`) |
| Lossless lines-and-arcs dieline export: DXF R12, CF2, vector PDF and SVG | Native vector typography, tables, barcodes, PDF/X-4 vector gradients and `BiRefNet-lite` background removal |
| Interactive 3D folding preview with interlocking lock-bottoms and specialty stock shaders (metallic, holographic, pearl, black, textured) | Layered 300 ppi CMYK print PDF/X-4, native layered Adobe Illustrator (`.ai`) production files, flat-color specialty-paper proofs, white ink underlays and named spot finish plates (foil, spot UV, emboss) |
| Local visual Workbench (`127.0.0.1`) with blueprint & fidelity progress cards, workflow Skill and stdio MCP server | 30+ prepress preflight checks, `ASPECT` / `FIDELITY` gates, specification sheet and factory delivery pack |

The client routes cloud commands automatically. Run `pacxio login` to connect your account. Cloud commands send only the required job files to the service and return previews, reports and delivery files to your local job folder.

[How the open-source core and cloud service work →](https://pacxio.dev/docs#open) · [Privacy](https://pacxio.dev/privacy)

## Command line

Find matching structures from a brief, initialize a job, and open the local Workbench:

```bash
pacxio structures suggest --use ecommerce --no-tape --material corrugated --json
pacxio job init jobs/demo --fefco 0427 --L 280 --W 210 --H 60 --material flute_e
pacxio studio start jobs/demo --open
pacxio next jobs/demo
```

Every command accepts `--json` and returns `{ok, command, job, artifacts, data, errors, warnings}`. Errors include a suggested fix. Messages default to English; set `PACXIO_LANG=zh` for Chinese.

[Browse the command guide →](https://pacxio.dev/docs) · [Packaging & prepress guides →](https://pacxio.dev/guides)

## Production checks

- **Print text is typeset by the engine and outlined.** AI-generated print assets must be text-free.
- **Concepts guide the direction; blueprints build the print file.** Final artwork is reconstructed layer by layer on the exact dieline and checked by `ASPECT` and 3-axis `FIDELITY` gates.
- **You approve the proof.** Dieline approval is a user step; your agent must leave it to you.
- **Preflight errors block export.** Fix them before generating factory files.
- **Dielines use lines and arcs.** DXF R12 and CF2 never contain Bézier curves.
- **Cut and crease lines use named spot colors and overprint.** They are never drawn in Registration.
- **Check each structure's verification status.** Structural allowances, seal widths and clearances are initial values unless calibrated — always order a physical proof before the first production run.

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run mypy
uv run pacxio env check
```

Tests that need the closed-source package are skipped in an open-source-only installation. Fonts and ICC profiles are not bundled in this repository.

<details>
<summary><strong>Automatic updates &amp; diagnostics</strong></summary>

Automatic updates apply only to a standard, unpinned `uv tool install pacxio` from PyPI. `pip`, pinned versions, editable/source installs and custom-source installations remain manual. Eligible installations check in the background when MCP starts. A verified update is used on a later startup; your current session keeps its version. Set `PACXIO_AUTO_UPDATE=0` to turn automatic updates off.

Check the running and prepared versions locally with `pacxio update status --json`, or ask your agent to call `pacxio_update_status`.

To migrate an older install:

```bash
uv tool upgrade pacxio
pacxio setup --yes
```

Restart your agent afterward. Setup updates every supported agent found on your machine; add `--agent codex`, `--agent claude-code`, `--agent antigravity` or `--agent workbuddy` to target one. To replace a running Workbench, run `pacxio studio stop <job>` and then `pacxio studio start <job> --open`.

</details>

## License and contact

The code in this repository is licensed under [MIT](LICENSE). Cloud features are provided as a separate service.

[Website](https://pacxio.dev/) · [Documentation](https://pacxio.dev/docs) · [Guides](https://pacxio.dev/guides) · [Terms](https://pacxio.dev/terms) · [support@pacxio.dev](mailto:support@pacxio.dev)

<!-- mcp-name: dev.pacxio/pacxio -->
