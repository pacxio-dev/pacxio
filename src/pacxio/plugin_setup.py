"""一句话安装（2026-11-10 用户定，）：`pacxio setup --agent claude-code|codex|antigravity|workbuddy`；
不给 --agent 时自动找本机装了的 agent（PATH 上的 claude / codex，或 Antigravity 的 agy / ~/.gemini/config），都装上。
WorkBuddy 属于项目级安装，不进自动探测，需显式 `--agent workbuddy`。

做的事：
1. Claude Code / Codex：在本机生成共享插件市场 `~/.pacxio/plugin/`，并用 agent 自己的命令装上；
2. Antigravity：直接生成原生插件目录 `~/.gemini/config/plugins/pacxio/`（`plugin.json` + `mcp_config.json` + `skills/`），
   App / IDE / `agy` CLI 自动发现，不碰 `~/.gemini/config/config.json`；
3. WorkBuddy：交给 `workbuddy_setup.py` 在指定项目内安装 `.codebuddy/skills/` 与 MCP 配置（带备份与回滚）；
4. 缺默认字体（思源黑体）时跑随包的 `fetch_fonts.py` 下载（约 33 MB；联网只在这个脚本里，核心引擎不联网）；
5. 起一次 MCP 服务走握手，确认能用。

不给 --yes：只列出要做的事和要跑的命令，什么都不动（和 `mcp install` 一样）。
以前用 `mcp install` 或手动软链接装过的，会在 warnings 里提示怎么去掉，免得工具和 Skill 重复；不替用户删。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from pacxio.messages import t
from pacxio.model.common import Issue, Result

AGENTS = ("claude-code", "codex", "antigravity", "workbuddy")
CLI = {"claude-code": "claude", "codex": "codex"}  # 通过 CLI 插件命令安装的 agent
LABEL = {
    "claude-code": "Claude Code",
    "codex": "Codex",
    "antigravity": "Antigravity",
    "workbuddy": "WorkBuddy",
}
NAME = "pacxio"  # 插件名，也是插件市场名：装出来是 pacxio@pacxio
SKILL = "packaging-prepress"
MARKER = ".pacxio-generated"  # 只清理带这个标记的目录，别的不碰
CLI_TIMEOUT_S = 120
DESCRIPTION = (
    "Packaging design to factory files: dielines, 3D, print PDF, finish plates and preflight, "
    "with a local workbench."
)
ANTIGRAVITY_PROMPTS = [
    "Make a mailer box for my brand, 240 × 170 × 70 mm",
    "Design a reverse tuck carton, 80 × 50 × 180 mm, 350g SBS",
    "Show me the dieline and folding 3D for FEFCO 0427, 280 × 210 × 60 mm",
]
SKILL_ENTRY = """
# Packaging prepress

Load the workflow from the running pacxio MCP server each time this Skill is used:

1. Read `pacxio://skill/SKILL.md` with the pacxio server's MCP `resources/read`
   operation. This returns the full workflow and its confirmation rules for the
   version actually running in this session.
2. Read the references it requests from that same server, using
   `pacxio://skill/references/<filename>.md`. Do not substitute the plugin cache's
   reference copies when MCP is available.
3. Prefer that server's tools, including `job_next`, `studio_open`, `studio_wait`,
   `pacxio_run` and `pacxio_help`, so the instructions and commands use one version.
   Only the user confirms a choice or proof; never click their Workbench buttons.
4. Read `pacxio_update_status` to check the running and prepared versions. Briefly
   tell the user only when an update is waiting for a later startup or a check has
   failed; neither requires interrupting their current design task.

Automatic updates apply only to a standard, unpinned `uv tool install pacxio` from
PyPI. pip, pinned, editable, source/development and custom-source installations
remain manual. The managed launcher checks in the background at MCP startup. A
ready update is used on a later startup; this session keeps its running version.
A failed check keeps the working version. Do not claim that an available update
is already running. `PACXIO_AUTO_UPDATE=0` turns automatic updates off.

If the pacxio MCP server or its resources are unavailable, explain that this Skill
cannot load the current workflow or provide automatic updates through MCP. The
manual CLI remains an option: read `SKILL.local.md` and its local references first.
That file is the full workflow snapshot from plugin installation, not a promise of
the latest version. Use it with the corresponding installed CLI version, or restore
MCP before relying on newer behavior. Never install packages during a design task
to work around a missing tool.
"""


def _home_dir() -> Path:
    return Path.home()


def plugin_home() -> Path:
    return Path(os.environ.get("PACXIO_HOME", str(_home_dir() / ".pacxio"))) / "plugin"


def _claude_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", str(_home_dir() / ".claude")))


def _codex_dir() -> Path:
    return Path(os.environ.get("CODEX_HOME", str(_home_dir() / ".codex")))


def _antigravity_dir() -> Path:
    return Path(os.environ.get("ANTIGRAVITY_CONFIG_DIR", str(_home_dir() / ".gemini" / "config")))


def antigravity_plugin_dir() -> Path:
    return _antigravity_dir() / "plugins" / NAME


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _skill_entry(source: str) -> str:
    frontmatter = re.match(r"\A---\r?\n.*?\r?\n---(?:\r?\n|\Z)", source, re.DOTALL)
    if frontmatter is None:
        raise ValueError("The bundled Skill has no YAML frontmatter")
    return frontmatter.group(0).rstrip() + "\n" + SKILL_ENTRY


def _prepare_skill_bundle() -> tuple[Path, str, str]:
    from pacxio.mcp_server import skill_dir

    src = skill_dir()
    if src is None:
        raise FileNotFoundError(
            t("The Skill bundled with the package (packaging-prepress) was not found")
        )
    full_skill = (src / "SKILL.md").read_text(encoding="utf-8")
    entry_skill = _skill_entry(full_skill)
    return src, full_skill, entry_skill


def _reset_managed_dir(root: Path) -> None:
    if root.exists():
        if not (root / MARKER).is_file():
            raise FileExistsError(
                t(
                    "{root} already has other content (not made by pacxio setup); not overwriting",
                    root=root,
                )
            )
        shutil.rmtree(root)


def _copy_skill_bundle(src: Path, dest_skill: Path, full_skill: str, entry_skill: str) -> None:
    # 软链接（scripts/fetch_fonts.py）复制成真文件：插件会被 agent 复制或迁移，链接会断
    shutil.copytree(
        src,
        dest_skill,
        symlinks=False,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
    )
    (dest_skill / "SKILL.local.md").write_text(full_skill, encoding="utf-8")
    (dest_skill / "SKILL.md").write_text(entry_skill, encoding="utf-8")


def build_plugin(dest: Path | None = None) -> dict[str, Any]:
    """生成 Claude Code / Codex 共用插件市场目录，返回路径和版本。"""
    from pacxio import __version__
    from pacxio.mcp_install import server_command

    src, full_skill, entry_skill = _prepare_skill_bundle()
    root = dest or plugin_home()
    _reset_managed_dir(root)
    plugin = root / NAME
    cmd, args = server_command()
    author = {"name": "pacxio"}
    _write_json(root / ".claude-plugin" / "marketplace.json", {
        "name": NAME, "owner": author, "metadata": {"description": "pacxio, installed by `pacxio setup`"},
        "plugins": [{"name": NAME, "source": f"./{NAME}", "description": DESCRIPTION, "version": __version__}],
    })  # fmt: skip
    _write_json(root / ".agents" / "plugins" / "marketplace.json", {
        "name": NAME, "interface": {"displayName": "pacxio"},
        "plugins": [{"name": NAME, "source": {"source": "local", "path": f"./{NAME}"},
                     "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                     "category": "Design"}],
    })  # fmt: skip
    _write_json(plugin / ".claude-plugin" / "plugin.json", {
        "name": NAME, "version": __version__, "description": DESCRIPTION, "author": author,
    })  # fmt: skip
    _write_json(plugin / ".codex-plugin" / "plugin.json", {
        "name": NAME, "version": __version__, "description": DESCRIPTION, "author": author,
        "mcpServers": "./.mcp.json", "skills": "./skills/",
        "interface": {"displayName": "pacxio", "shortDescription": "Design packaging and get factory files",
                      "category": "Design",
                      "defaultPrompt": ["Make a mailer box for my brand, 240 × 170 × 70 mm"]},
    })  # fmt: skip
    _write_json(plugin / ".mcp.json", {"mcpServers": {NAME: {"command": cmd, "args": args}}})
    _copy_skill_bundle(src, plugin / "skills" / SKILL, full_skill, entry_skill)
    (root / MARKER).write_text(__version__ + "\n", encoding="utf-8")
    return {
        "dir": str(root),
        "plugin": str(plugin),
        "version": __version__,
        "command": [cmd, *args],
    }


def build_antigravity_plugin(dest: Path | None = None) -> dict[str, Any]:
    """生成 Antigravity 原生插件目录（~/.gemini/config/plugins/pacxio/）。

    只写 Antigravity 规范允许的顶层清单字段与 mcp_config.json，不修改 config.json。
    """
    from pacxio import __version__
    from pacxio.mcp_install import server_command

    src, full_skill, entry_skill = _prepare_skill_bundle()
    root = dest or antigravity_plugin_dir()
    _reset_managed_dir(root)
    cmd, args = server_command()
    _write_json(
        root / "plugin.json",
        {
            "name": NAME,
            "displayName": NAME,
            "version": __version__,
            "description": DESCRIPTION,
            "author": {"name": "pacxio", "url": "https://pacxio.dev"},
            "homepage": "https://pacxio.dev",
            "repository": "https://github.com/pacxio-dev/pacxio",
            "suggestedPrompts": list(ANTIGRAVITY_PROMPTS),
        },
    )
    _write_json(root / "mcp_config.json", {"mcpServers": {NAME: {"command": cmd, "args": args}}})
    _copy_skill_bundle(src, root / "skills" / SKILL, full_skill, entry_skill)
    (root / MARKER).write_text(__version__ + "\n", encoding="utf-8")
    return {
        "dir": str(root),
        "plugin": str(root),
        "version": __version__,
        "command": [cmd, *args],
    }


def _agent_commands(agent: str, root: Path, installed: bool, has_market: bool) -> list[list[str]]:
    sel = f"{NAME}@{NAME}"
    if agent == "claude-code":
        market = (["claude", "plugin", "marketplace", "update", NAME] if has_market
                  else ["claude", "plugin", "marketplace", "add", str(root)])  # fmt: skip
        plug = (
            ["claude", "plugin", "update", sel]
            if installed
            else ["claude", "plugin", "install", sel, "-s", "user"]
        )
        return [market, plug]
    add: list[list[str]] = (
        [] if has_market else [["codex", "plugin", "marketplace", "add", str(root)]]
    )
    return [*add, ["codex", "plugin", "add", sel]]


def find_agent_cli(cmd: str) -> str | None:
    """Locate an agent CLI on PATH first, then probe common user/native installer directories.

    Rescues fresh Windows/macOS terminals where Claude Code / Codex / agy was just installed
    into ~/.local/bin, ~/.claude/local, %APPDATA%\\npm, or /opt/homebrew/bin before PATH refreshed.
    """
    hit = shutil.which(cmd)
    if hit:
        return hit
    home = _home_dir()
    dirs: list[Path] = [home / ".local" / "bin"]
    if cmd == "claude":
        dirs.append(home / ".claude" / "local")
    if sys.platform.startswith("win"):
        local_app = os.environ.get("LOCALAPPDATA")
        app_data = os.environ.get("APPDATA")
        if local_app:
            dirs.extend([Path(local_app) / "Programs" / cmd, Path(local_app) / cmd])
        if app_data:
            dirs.append(Path(app_data) / "npm")
        names = (f"{cmd}.exe", f"{cmd}.cmd", f"{cmd}.bat", cmd)
    else:
        dirs.extend([Path("/opt/homebrew/bin"), Path("/usr/local/bin"), home / ".npm-global" / "bin"])
        names = (cmd,)
    for d in dirs:
        for name in names:
            cand = d / name
            try:
                if cand.is_file() and (sys.platform.startswith("win") or os.access(cand, os.X_OK)):
                    return str(cand)
            except OSError:
                continue
    return None


def _run(line: list[str]) -> subprocess.CompletedProcess[str]:
    exe = find_agent_cli(line[0])
    if exe is None:
        raise FileNotFoundError(line[0])
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [exe, *line[1:]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=CLI_TIMEOUT_S,
        env=env,
    )


def _claude_state() -> tuple[bool, bool]:
    """(插件市场已加, 插件已装)：读 claude 自己的记录文件，不改。"""
    plugins = _claude_dir() / "plugins"
    market = installed = False
    try:
        market = NAME in json.loads(
            (plugins / "known_marketplaces.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError, TypeError):
        pass
    try:
        data = json.loads((plugins / "installed_plugins.json").read_text(encoding="utf-8"))
        installed = f"{NAME}@{NAME}" in (data.get("plugins") or data)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return market, installed


def _codex_state() -> tuple[bool, bool]:
    try:
        cfg = tomllib.loads((_codex_dir() / "config.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return False, False
    return NAME in (cfg.get("marketplaces") or {}), f"{NAME}@{NAME}" in (cfg.get("plugins") or {})


def _antigravity_state() -> tuple[bool, bool]:
    try:
        installed = (antigravity_plugin_dir() / "plugin.json").is_file()
    except OSError:
        installed = False
    return True, installed


def _antigravity_detected() -> bool:
    if find_agent_cli("agy"):
        return True
    for path in (_antigravity_dir(), _home_dir() / ".gemini" / "antigravity"):
        try:
            if path.is_dir():
                return True
        except OSError:
            pass
    return False


def _old_installs(agent: str) -> list[Issue]:
    """以前装过的独立 MCP / Skill：和插件重复，提示用户去掉（不替用户删）。"""
    out: list[Issue] = []
    if agent == "claude-code":
        skill = _claude_dir() / "skills" / SKILL
        claude_json = _home_dir() / ".claude.json"
        try:
            user_mcp = NAME in (
                json.loads(claude_json.read_text(encoding="utf-8")).get("mcpServers") or {}
            )
        except (OSError, ValueError, AttributeError):
            user_mcp = False
        if user_mcp:
            out.append(Issue(id="SETUP", message=t("Claude Code still has a separately installed pacxio MCP that duplicates the plugin's"),
                             fix="claude mcp remove -s user pacxio"))  # fmt: skip
    elif agent == "codex":
        skill = _home_dir() / ".agents" / "skills" / SKILL
        try:
            codex_cfg = tomllib.loads((_codex_dir() / "config.toml").read_text(encoding="utf-8"))
            old_mcp = NAME in (codex_cfg.get("mcp_servers") or {})
        except (OSError, tomllib.TOMLDecodeError):
            old_mcp = False
        if old_mcp:
            out.append(Issue(id="SETUP", message=t("The Codex config still has a separately installed [mcp_servers.pacxio] that duplicates the plugin's"),
                             fix=t("Delete the [mcp_servers.pacxio] section in {path}", path=_codex_dir() / "config.toml")))  # fmt: skip
    elif agent == "antigravity":
        skill = _antigravity_dir() / "skills" / SKILL
        for mcp_path in (
            _antigravity_dir() / "mcp_config.json",
            _home_dir() / ".gemini" / "antigravity" / "mcp_config.json",
        ):
            try:
                has_old = NAME in (
                    json.loads(mcp_path.read_text(encoding="utf-8")).get("mcpServers") or {}
                )
            except (OSError, ValueError, AttributeError):
                has_old = False
            if has_old:
                out.append(Issue(
                    id="SETUP",
                    message=t("Antigravity still has a separately installed pacxio MCP in {path} that duplicates the plugin's", path=mcp_path),
                    fix=t('Remove the "pacxio" entry under mcpServers in {path}', path=mcp_path),
                ))  # fmt: skip
    else:
        return out
    try:
        dup_skill = skill.exists() or skill.is_symlink()
    except OSError:
        dup_skill = False
    if dup_skill:
        out.append(Issue(id="SETUP", message=t("{skill} is a separately installed Skill that duplicates the plugin's", skill=skill),
                         fix=t("rm {skill} (if it is a symlink, only the link is removed)", skill=skill)))  # fmt: skip
    return out


def _fonts_ready() -> bool:
    from pacxio.api import DEFAULT_FONT
    from pacxio.fontfiles import TextError, find_font

    try:
        find_font(DEFAULT_FONT)
    except TextError:
        return False
    return True


def detect_agents() -> list[str]:
    """本机能运行的 agent：PATH 或常见安装目录上的 claude / codex，或 Antigravity（agy / ~/.gemini/config）。"""
    found = [a for a in CLI if find_agent_cli(CLI[a])]
    if _antigravity_detected():
        found.append("antigravity")
    return found


def setup(
    agent: str | None = None,
    yes: bool = False,
    fonts: bool = True,
    *,
    project: Path | None = None,
    scope: str | None = None,
    remove: bool = False,
    test_cloud_url: str | None = None,
) -> Result:
    """agent 不给时自动找本机装了的 agent，找到几个装几个（终端一行安装：`pacxio setup --yes`）。"""
    r = Result(command="setup", job=None)
    if agent == "workbuddy":
        if scope not in (None, "project", "user"):
            return r.fail(
                Issue(id="ARG", message=t("WorkBuddy MCP scope must be project or user")), 2
            )
        from pacxio.workbuddy_setup import setup as setup_workbuddy

        return setup_workbuddy(
            project, yes=yes, fonts=fonts, remove=remove, scope=scope, test_cloud_url=test_cloud_url
        )
    if test_cloud_url is not None:
        return r.fail(Issue(id="ARG", message=t("--test-cloud-url requires --agent workbuddy")), 2)
    if project is not None or scope is not None or remove:
        return r.fail(
            Issue(id="ARG", message=t("--project, --scope and --remove require --agent workbuddy")),
            2,
        )
    if agent is not None and agent not in AGENTS:
        return r.fail(
            Issue(
                id="ARG",
                message=t("Unknown agent {client}", client=agent),
                fix=t("Available: ") + ", ".join(AGENTS),
            ),
            2,
        )
    agents = [agent] if agent else detect_agents()
    if not agents:
        return r.fail(
            Issue(
                id="SETUP",
                message=t(
                    "No supported agent found (no claude / codex / agy command or Antigravity config directory)"
                ),
                fix=t(
                    "Install Claude Code, Codex, or Antigravity first (or choose explicitly with --agent claude-code|codex|antigravity|workbuddy)"
                ),
            ),
            3,
        )
    cli_agents = [a for a in agents if a in CLI]
    has_agy = "antigravity" in agents
    root = plugin_home()
    agy_root = antigravity_plugin_dir()
    plan: dict[str, list[list[str]]] = {}
    installed: dict[str, bool] = {}
    for a in cli_agents:
        has_market, installed[a] = _claude_state() if a == "claude-code" else _codex_state()
        plan[a] = _agent_commands(a, root, installed[a], has_market)
    if has_agy:
        _, installed["antigravity"] = _antigravity_state()
    from pacxio.cloud.config import closed_available

    cloud_mode = not closed_available()
    need_fonts = fonts and not cloud_mode and not _fonts_ready()
    steps: list[str] = []
    if cli_agents:
        steps.append(t("Build the plugin (Skill + MCP) in {root}", root=root))
        steps.extend(" ".join(x) for a in cli_agents for x in plan[a])
    if has_agy:
        steps.append(
            t("Update the Antigravity plugin (Skill + MCP) in {root}", root=agy_root)
            if installed["antigravity"]
            else t("Install the Antigravity plugin (Skill + MCP) in {root}", root=agy_root)
        )
    steps.extend(
        [
            t("Download the open-source Source Han Sans fonts (about 33 MB)")
            if need_fonts
            else t("Fonts: provided by the cloud (local annotations use system fonts)")
            if fonts and cloud_mode
            else t("Fonts: already there, skipped")
            if fonts
            else t("Fonts: skipped (--no-fonts)"),
            t(
                "Packaged installs check for updates in the background at each MCP startup; ready updates apply on a later startup, failures keep the working version, and current sessions keep their version. Source/development installs do not auto-update."
            ),
            t("Start the MCP server once as a self-check"),
        ]
    )
    r.data = {
        "agents": agents,
        "detected": agent is None,
        "plugin_dir": str(root if cli_agents else agy_root),
        "already_installed": installed,
        "steps": steps,
    }
    if has_agy:
        r.data["antigravity_plugin_dir"] = str(agy_root)
    for a in agents:
        r.warnings.extend(_old_installs(a))
    if not yes:
        r.warnings.append(
            Issue(id="SETUP", message=t("Not installed yet: check data.steps, then add --yes"))
        )
        return r
    missing = [a for a in cli_agents if find_agent_cli(CLI[a]) is None]
    if missing:
        a = missing[0]
        fallback = (
            t(
                "Install {label} first (or open a new terminal so {cli} is on PATH), or write a project-level .mcp.json directly with: pacxio mcp install --client claude-code --scope project --yes",
                label=LABEL[a],
                cli=CLI[a],
            )
            if a == "claude-code"
            else t(
                "Install {label} first and check that {cli} runs in the terminal",
                label=LABEL[a],
                cli=CLI[a],
            )
        )
        return r.fail(Issue(id="SETUP", message=t("{cli} command not found", cli=CLI[a]), fix=fallback), 3)
    plugin_cmd: list[str] | None = None
    if cli_agents:
        try:
            r.data["plugin"] = build_plugin(root)
            plugin_cmd = r.data["plugin"]["command"]
        except (OSError, ValueError) as e:
            return r.fail(Issue(id="SETUP", message=t("Building the plugin failed: {error}", error=e),
                                fix=t("Set PACXIO_HOME to use another folder, or delete that folder and try again")), 1)  # fmt: skip
        ran: list[dict[str, Any]] = []
        for line in (x for a in cli_agents for x in plan[a]):
            done = _run(line)
            ran.append({"run": line, "code": done.returncode})
            if done.returncode != 0:
                r.data["ran"] = ran
                return r.fail(Issue(id="SETUP", message=t("{cmd} failed: {tail}", cmd=" ".join(line), tail=((done.stderr or "") or (done.stdout or "")).strip()[-800:]),
                                    fix=t("Run this command by hand to see the full error; the plugin folder is {root}", root=root)), 1)  # fmt: skip
        r.data["ran"] = ran
    if has_agy:
        try:
            agy_info = build_antigravity_plugin(agy_root)
            r.data["antigravity_plugin"] = agy_info
            if "plugin" not in r.data:
                r.data["plugin"] = agy_info
            plugin_cmd = plugin_cmd or agy_info["command"]
        except (OSError, ValueError) as e:
            return r.fail(
                Issue(
                    id="SETUP",
                    message=t("Building the plugin failed: {error}", error=e),
                    fix=t(
                        "Set ANTIGRAVITY_CONFIG_DIR to use another folder, or check permissions on {root}",
                        root=agy_root,
                    ),
                ),
                1,
            )
    if need_fonts:
        r.data["fonts"] = _fetch_fonts(r)
    elif fonts and cloud_mode:
        r.data["fonts"] = "cloud"
    elif fonts:
        r.data["fonts"] = "ready"
    from pacxio.mcp_install import _handshake

    assert plugin_cmd is not None
    check = _handshake(plugin_cmd)
    r.data["server"] = check
    if not check.get("ok"):
        return r.fail(Issue(id="SETUP", message=t("The plugin is installed, but the MCP server does not start: {why}", why=check.get("why")),
                            fix=t("Run pacxio env check")), 1)  # fmt: skip
    names = t(" and ").join(LABEL[a] for a in agents)
    r.warnings.append(
        Issue(
            id="SETUP",
            message=t(
                "Installed: fully quit and restart {names} to load the plugin tools (the current chat session cannot see newly registered MCP tools until restarted)",
                names=names,
            ),
        )
    )
    if cloud_mode:
        from pacxio.cloud import config as cloud_config

        if not cloud_config.login().token:
            r.warnings.append(
                Issue(
                    id="CLOUD_LOGIN",
                    message=t(
                        "Optional: run a quick email-code sign-in now (no extra setup) so your first cloud render runs without pausing"
                    ),
                    fix="pacxio login",
                )
            )
    return r


def _fetch_fonts(r: Result) -> str:
    from pacxio.mcp_server import skill_dir

    src = skill_dir()
    script = src / "scripts" / "fetch_fonts.py" if src else None
    if script is None or not script.is_file():
        r.warnings.append(
            Issue(
                id="FONT",
                message=t("The font download script bundled with the package was not found"),
                fix=t("See what is missing with pacxio env check"),
            )
        )
        return "missing-script"
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=1800,
        env=env,
    )
    if done.returncode != 0 or not _fonts_ready():
        r.warnings.append(Issue(id="FONT", message=t("Font download failed: ") + ((done.stderr or "") or (done.stdout or "")).strip()[-500:],
                                fix=t("When online, run: {python} {script}", python=sys.executable, script=script)))  # fmt: skip
        return "failed"
    return "downloaded"


__all__ = [
    "AGENTS",
    "antigravity_plugin_dir",
    "build_antigravity_plugin",
    "build_plugin",
    "detect_agents",
    "find_agent_cli",
    "plugin_home",
    "setup",
]
