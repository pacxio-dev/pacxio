# Command reference


| Command | What it does |
|---|---|
| `env check` | Check dependencies / Ghostscript / fonts / profiles |
| `next` | Where the job stands, who it waits on, which command runs next and which reference to read (same source as the workbench's "Now"; run it before every round of work) |
| `styles list` | Box styles and their parameters |
| `job init` | Create a job and generate the dieline; `--set key=value` sets other style parameters (e.g. lock tongue width `--set tongue_w=30`); `--print-method offset\|flexo` (slotted boxes default to flexo) |
| `job init --fefco <code> / --ecma <code> / --recipe <file>` | Geometry-engine structures (style `structure` / multi-part `structure_set`); `--L --W --H` are inside dimensions; FEFCO defaults to material flute_b (`structures.md`) |
| `structures list / show / preview / suggest / check` | Structure catalog (FEFCO + ECMA): search by criteria, show one (with a recipe for given sizes), dieline image + 3D without a job, suggest 2–3 options for a need, practicality check (`structures.md`) |
| `structures files <code> --L --W --H --out <dir> [--format dxf\|cf2\|pdf\|svg] [--material]` | Dieline files without a job (the same functions as the delivery pack's dieline, with die corner radii); for when only the dieline is needed, no design |
| `structures list / show / editable … --lang en\|zh` | Language of the structure descriptions, closing steps, labels and editable parameters |
| `job liner <job> kraft\|white` | Change the corrugated liner (`job init --liner` works too): with kraft liner the dieline confirmation image and 3D show kraft color, and the spec sheet says so |
| `job paper <job>` | View or customize specialty paper stock (`--material`, `--color #RRGGBB`, `--finish`, `--name`, `--back`) and auto white ink underlay (`--white auto\|off`, `--choke`, `--keep-metal`) |
| `panels` | Panel map: size, orientation, safe area, suggested pixels |
| `window add / list / remove` | Windows on carton body panels (window film is the factory's job; `--film` only records whether there is film); a window that breaks the rules (too close to a crease / the glue area …) is not written to the job, and a fix is given |
| `concept styles [id]` | Read visual style packs from `pacxio.dev/styles` (cached locally; `--category`, `--job`, `--full`, `--refresh`): aesthetic direction summaries (not rigid templates) with contrasting A/B pairs and printability/paper/finish/font hints |
| `concept gen / import / list / choose` | Concept images: generate (`--style`, `--category`, `--design`) / import (`--view main\|back\|flat --faces`, optional `--style`, `--category`; several flat candidates can be imported at once, only the one with the most accurate proportions is kept) / list / record the chosen direction, extract main colors, and return style rebuild hints when tagged (main view only) |
| `concept confirm` | Record that the user confirmed the flats in use (`--by` names the user; only after the user clearly confirms; confirm again after swapping an image) |
| `concept prompt` | Write the image prompt without generating: `--step main` main view (`--style` `--category` `--design` `--text` `--scene` `--name`, same skeleton as `concept gen`), `--step back` back view (flat boxes seen from below), `--step flat` flats (single-part default is the body wrap; `--pairs` two panels per image, `--separate` each panel its own image; multi-part grouped by part; the file header gives canvas ratio and resolution tier); an SVG logo is saved as a PNG input image |
| `concept use` | Switch back to an older back view / flat after several versions (the newest is in use by default; only when the user says so) |
| `concept tag / rectify` | Tag older concept images with view and panels; straighten flats into one image per panel (for measuring) |
| `visual import / gen / prepare` | Print assets: import / generate (no text) / prepare |
| `visual trace` | Trace to vector SVG; without `--method` it picks by the image and records per-region routing (`vector` / `image` / `svg`) in `*.meta.json` (`--route-only` analyzes regions without tracing; `--region-route id=vector\|image\|svg` overrides a region) — regular linear/radial gradients can be fitted directly into band-free smooth `<linearGradient>` / `<radialGradient>` SVGs with `--method gradient` (exported as native PDF/X-4 CMYK shadings, including transparent fade-outs via vector SMask); whole illustrations use vtracer full-color tracing (colors converted with ICC; `--gradient-steps` smoothly bands gradients when banded vector tracing is forced), line art, icons and flat-color graphics use `--method shapes` (`--palette` snaps to brand colors, `--lines` traces thin lines along centerlines with chromatic channel extraction, multiscale gap bridging and variable-width outlines; dense one-color line art is traced with vtracer and merged into a few `--tones`, lightened overall with `--strength`; `--erase` paints out an area before tracing) |
| `restore graphics` | Measure positions and sizes of icons, logos and dividers from the flats (aligned columns move together, finishes made from them follow); `--apply` writes them to the job. Run it before `restore text` |
| `restore photo` | Redraw a photo from the flat: `restore photo <job> <placement>` cuts the reference and writes the prompt (no generation); after generating, `--image <image>` brings it back, prepares it, swaps the asset and records the source |
| `restore frames` | For rectangular photos, measure the full extent from a visible neutral frame first; the photo, vectors in the same frame and linked finishes move together. No frame, missing edges or custom clipping are not guessed. Only `--apply` writes back, and it rolls back if new preflight issues appear. Run it before cutting the photo reference |
| `restore rows` | Repeated selling-point rows: only when the count and order of long colored dividers are reliable, align the group of lines first, then measure icons and text within each row; `--fonts` allows installed fonts, `--apply` writes back with preflight rollback. Shared styles, wording, stacking and linked finishes are not changed |
| `restore colors` | Fit reliable text, traced vector color blocks, unlocked fills, and one-color small icons to the current ICC, liner preview and total ink; snaps near-key colors (ΔE ≤ 6) and unifies each key/brand color to one CMYK across faces and layers, keeps given key colors and linked finishes, refuses without ICC. `--apply` writes local colors and rolls back on new preflight issues. `COLOR_LIMIT` means the difference is still above target after limited sampling; it is not a strict gamut proof or a press result |
| `restore text` | Measure text size, line spacing and position from the flat (each level set together, line breaks unchanged, kept inside the safe area); `--apply` writes to the job (backed up to `history/` first), blocks new overlaps with later vector / solid layers using real glyphs, never changes stacking; `--fonts` swaps fonts too (by default only suggests; only with the user's consent), `--tracking` measures tracking of single-line text, multi-line body text is left alone. Fonts must already be in the font folder or added to the job with `font add`; system fonts are never downloaded or imported automatically. If the open font library is installed (`library/` in the font folder), a quick pass shortlists its closest fonts and only those are compared in full — they only appear as suggestions (`--no-library` skips it). A font is suggested only when its letter detail matches too, so a smeared bar or a heavier weight is not mistaken for a match |
| `restore face` | A single panel (top, bottom, mailer panels): straighten that panel of the flat to its real size and remove text, for `visual trace`; the output includes the box to place it back on the panel |
| `restore strip` | Join adjacent panels of the flat into a continuous source at real size for `visual trace` (text removed, fold lines removed, small offsets aligned); by default builds the body wrap (`space=body`), or pass `--faces` (e.g. `back,top_lid`, `top_tuck,top_lid,back,base,front`, or multi-part `lid.top,lid.front`) to stitch across lid/bottom/mailer/multi-part creases in `space=blank`; `--erase x,y,w,h` removes leftover text; `--keep <panel>` or per-seam `--seam a\|b=a\|b\|both` (`both` meets halfway within `--blend-mm`, default 8 mm) aligns large seam offsets only after the user chooses |
| `restore lettering` | Display titles and large lettering: scans placements against hard admission rules (display categories only, never informational/regulatory/age/quantity copy; ≤ 5 Latin words / ≤ 8 CJK chars; ≥ 4 mm height; font NCC < 0.50 or stylized outline/arc/connected script) and writes `flat/lettering.json` + side-by-side comparison PNGs `flat/lettering_<id>.png`; `--auto` traces recommended items as smooth vectors for Stage ⑤ dieline review (signed off together with `approve`), `--confirm <id> --by <name>` confirms explicitly (`--allow-gray` for 0.50–0.65), and `--revert <id>` restores original font typesetting in one step |
| `restore iterate` | Automatic multi-round refinement (`--max-rounds`, default 3): runs `graphics`, `frames`, `rows`, `text`, automatic display `lettering`, and `colors`, rolls back immediately on score regression or new preflight issues, protects `--lock` / locked / manually edited / confirmed lettering placements, records `flat/iterations.json` (including timing and manual-edit rate), renders the proof, and writes `flat --diff` |
| `restore measure` | **Primary layered blueprint pipeline — step 1** (MCP `restore_measure`): auto-measures confirmed flat proofs into a millimeter-accurate `<job>/blueprint.json` (exact font sizes, wrapping, native parametric tables & divider rules, cross-panel merged art slots, visual `reuse_from` links, and clean reference crops `restore/ref-*.png`); supports `--out` and `--no-crops` |
| `restore blueprint` | **Primary layered blueprint pipeline — step 2** (MCP `restore_blueprint`): applies `--spec <job>/blueprint.json` to write background/substrate, native vector tables/rules/cards/ISO barcodes, and exact outlined typography (with 0.25 pt binary-search overflow fitting), returning text-free `asset_tasks` with dual `ref_images`, `recommended_size`, `track_hint`, and generation guidance; supports `--no-clear` |
| `restore ingest` | **Primary layered blueprint pipeline — step 3** (MCP `restore_ingest`): ingests a generated text-free artwork file (`--slot <id> --file <path>`) via the **6+1 atomic print tracks** (`vector_discrete`, `vector_gradient`, `raster_continuous`, `pattern` + orthogonal named-spot finish plates), enforcing `ASPECT` distortion and 3-axis `FIDELITY` gates; supports `--track` and `--trim/--no-trim` |
| `restore polish` | **Primary layered blueprint pipeline — step 4** (MCP `restore_polish`): runs cross-panel seam alignment, renders the 2D dieline confirmation proof, executes full 300 ppi preflight (propagating slot `ASPECT` and `FIDELITY` warnings), and generates the 3D verification mockup (`--no-mockup` skips 3D) |
| `restore run` | **Legacy fallback** one-click restoration pipeline (MCP `restore_run`; prefer the 4-step blueprint pipeline above for new jobs): auto-detects cold start vs existing draft, runs extraction/tracing + `restore iterate` + preflight + `render` + `flat --diff`, writes `flat/restore_run.json` without spending image credits automatically; supports `--resume`, `--fonts`, `--seam`, `--lock`, `--dry-run`, `--force` |
| `font add / list` | Add the user's brand fonts, view licence information and pinned font versions |
| `font pin` | Pin or verify (`--check`) the font versions and SHA-256 hashes recorded in `job.json`; `--refresh` updates pins to the currently installed fonts |
| `content import / add / edit / remove / list / confirm` | Content list: records word for word what goes on the pack; the user confirms the wording |
| `conventions list / show` | Category conventions: what usually goes on each panel (hints, not rules) |
| `art add` | Background fill / pattern / image / vector graphic / text (`--tag` labels the information type, `--before` inserts under a placement; `--vertical` vertical text; `--skew-y` / `--skew-x` skew, see fonts.md; multi-part styles use full panel names like `lid.top`, or `--part`) |
| `art move / remove` | Change stacking order / remove a placement |
| `art same-face` | Same front and back: one panel shares another's layout |
| `art set` | Change a placement (box, panel, style, color, clipping shape …; `--clear` removes a field); id and stacking order stay |
| `art fill` | Replace a placeholder with a real image / graphic (position and stacking unchanged; keeps the placeholder's shape and linked content item) |
| `style set / list / remove` | Text styles (levels): heading, body, small print … changing a style changes the whole level |
| `plan` | Copy layout draft: text per panel, layout sketches, layout brief, placeholder target sizes, checks; `--confirm` records the user's confirmation |
| `finish add`, `finish list / set / remove` | Local finishes: named spot colors, overprinted; real outlines from SVG / PNG, or `--placement <text id>` from set text |
| `finish fit` | Make finish graphics pass F02 (remove spikes, fill narrow gaps); writes a candidate and a comparison image first, `--apply` after the user agrees |
| `attach add`, `attach list / set / remove` | Attachments (metal badges): made separately and stuck on with adhesive, not printed, no finish plate; shape + relief SVGs, shown on the confirmation image, a placement layer, the spec sheet, 1:1 artwork and 3D |
| `color add / list / remove` | Key colors: name, Pantone, print CMYK, where used (adding the same name again changes it); go into the spec sheet and the callout layer, K01 checks whether the layout uses them |
| `surface add / list / set / remove` | Lamination / varnish: coverage (default the whole sheet, no knock-out at bonding areas), explicit knock-outs when the factory asks; no spot color is generated |
| `render` | Dieline confirmation image (flat + cut lines + dimensions + finish callouts, `preview.png`) and dieline SVG, no checks; this is what the user confirms |
| `studio start / status / stop / serve` | Local workbench: a web canvas on this machine showing every output by stage, refreshing live |
| `notes list / add / reply / resolve` | Notes the user wrote on workbench images (with position and snapshot); the agent checks them every round and replies after changing things; `resolve` only when the user says it can be closed |
| `zoom` | Read small text on the confirmation image: a 200 DPI crop of a panel (`--panel`) or area (`--box`), saved to `studio/zoom/`; the open-source edition asks the cloud for it (with a usage limit) |
| `flat` | Compare panel by panel with the flats (for the agent); `--diff` writes the differences, shown next to the dieline confirmation image on the workbench |
| `mockup` | 3D mockup (view only; `--require` declares information that must appear) |
| `approve` | Record the user's confirmation of the dieline confirmation image (the only gate before export); `--status` only shows it |
| `preflight` | Preflight check, writes the report |
| `export` | Delivery pack (production files + spec sheet + die DXF) and archive (confirmation image `confirm.png`, proof, preflight report …); refused with errors, and without confirmation when `--require-approval` is given |

Every command supports `--json`, printing `{ok, command, job, artifacts, data, errors, warnings}`; exit codes are 0 success, 1 errors, 2 bad arguments, 3 missing environment.

## Cloud account (open-source edition)

| Command | What it does |
|---|---|
| `login` | Sign in to the pacxio cloud service: gives a web address and an 8-character code; the user signs in in their own browser with an email code (the first time signs them up), checks it and clicks Approve; the token is saved in `~/.pacxio/cloud.json`. Agents use `--no-wait`: it returns right after giving the address and code, and once the user has approved, run the cloud command again. Without a sign-in, the first cloud command starts it automatically (`CLOUD_LOGIN`) |
| `logout` | Sign out: revokes this computer's token on the server and deletes the token saved locally |
| `cloud status` | Service address, signed-in email, whether it is reachable, whether closed commands run locally or in the cloud |

Usage, connected computers and account deletion are on the web: `https://api.pacxio.dev/account`.

## MCP (agents call tools instead of typing commands)

- Install: `uv tool install pacxio`, then `pacxio setup --agent claude-code --yes` (or `codex`; without `--agent` it installs into every agent found on this machine). Setup installs the pacxio plugin, downloads Source Han Sans if it is missing (about 33 MB, needs the network), and checks itself at the end; without `--yes` it only lists what it would do. Restart the agent to load it. A Skill / MCP installed separately before is reported in the warnings with the command to remove it, which runs only with the user's consent. `pacxio mcp doctor` checks the setup. To register only the MCP (e.g. a project `.mcp.json`), `pacxio mcp install --client …` still works.
- Workflow: the installed Skill is a stable entry. On each use it reads the full `pacxio://skill/SKILL.md` resource from the running MCP server, then any `pacxio://skill/references/<filename>.md` it needs. Prefer that server's tools so the workflow and commands use the same version. If MCP is missing, explain the limitation; the copied `SKILL.local.md` and references support manual CLI use with the matching installed version, but are installation snapshots rather than current-version guarantees.
- Tools: 8 structure tools; 4 primary blueprint restoration tools (`restore_measure`, `restore_blueprint`, `restore_ingest`, `restore_polish`, plus legacy fallback `restore_run`); `job_next`, `studio_open`, `studio_wait`; `pacxio_update_status` (local update diagnostic); `pacxio_run` (any command, same as the command line above, `--json` added automatically); `pacxio_help`.
- **Only the user confirms**: `pacxio_run` cannot run `content confirm`, `plan --confirm`, `concept choose / use / confirm` or `approve`. After the user clearly says they confirm in the conversation, use `user_confirm` with the user's own words in `user_words`; vague words ("looks good") do not count.

## Updates

Only a standard, unpinned `uv tool install pacxio` from PyPI uses automatic updates. pip, pinned versions, editable/source installs and custom-source installations remain manual. Eligible installations check in the background at each MCP startup. Downloaded updates are verified before use and apply on a later startup. The current MCP session keeps its version; an update failure keeps the working version available. Set `PACXIO_AUTO_UPDATE=0` to disable automatic updates.

Use the MCP `pacxio_update_status` tool or `pacxio update status --json` to inspect the running version, prepared version and last check. Both read local state without starting a download. Briefly tell the user when an update is pending startup or a check failed; routine checks need no announcement.

The global `pacxio` command also follows the verified runtime. The version shown by `uv tool list` identifies the installed bootstrap package and can differ from the version running the commands. Use the connected MCP server's workflow and tools for a design session, rather than mixing its instructions with a separately updated command process.

Users installed before this update mechanism need one migration:

```bash
uv tool upgrade pacxio
pacxio setup --yes
```

Use `--agent claude-code` or `--agent codex` with setup to target only one agent. Restart the agent after migration. A running Workbench keeps its current server process; to replace it, run `pacxio studio stop <job>` then `pacxio studio start <job> --open` and use the returned address. Job files and saved confirmations remain in the job folder.
