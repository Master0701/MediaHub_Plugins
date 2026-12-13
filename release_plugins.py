from __future__ import annotations

import argparse
import hashlib
import zipfile
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import voice_release_gate

ROOT = Path(__file__).resolve().parent
PLUGINS_DIR = ROOT / "plugins"
AI_NODE_PLUGINS_DIR = ROOT / "ai_node_plugins"
PENDING = ROOT / "RELEASE_NOTES_PENDING.md"
RELEASE_NOTES = ROOT / "RELEASE_NOTES.md"
README = ROOT / "README.md"
CATALOG = ROOT / "catalog" / "plugin_catalog.json"
AI_CATALOG = ROOT / "catalog" / "ai_plugin_catalog.json"
RELEASE_DIR = ROOT / "release"
BUILD_SCRIPT = ROOT / "build_plugins.py"
NULLTEST_SOURCE = ROOT / "tools" / "dev" / "plugin_nulltest"
# Nulltest-Assetname wird aus dem aktuellen Build-Ergebnis ermittelt.
NULLTEST_ASSET = None


@dataclass(frozen=True)
class Plugin:
    key: str
    plugin_id: str
    name: str
    version: str
    package_name: str
    compatibility: str
    description: str
    manifest_path: Path
    group: str
    extension: str

    @property
    def publishable(self) -> bool:
        return self.version != "0.0.0"

    @property
    def artifact(self) -> str:
        return (
            f"MediaHub_{self.package_name}_v{self.version}"
            f"{self.extension}"
        )

def validate_release_text_encoding(
    text: str,
    label: str,
) -> None:
    """Bricht bei typischen Encoding-Schäden in Release-Texten ab."""

    import re

    problems = []

    if "\ufffd" in text:
        problems.append(
            "Unicode-Ersatzzeichen U+FFFD gefunden"
        )

    # Typischer Schaden aus ASCII-/OEM-Pipelines:
    #
    #   Hörbücher
    #   für
    #   Schreibvorgänge
    #
    # Ein Fragezeichen mitten in einem Wort ist in unseren
    # deutschen Release-Notizen kein erwarteter Normalfall.
    damaged_word = re.compile(
        r"(?<=[A-Za-zÄÖÜäöüß])\?(?=[A-Za-zÄÖÜäöüß])"
    )

    if damaged_word.search(text):
        problems.append(
            "Fragezeichen innerhalb eines Wortes gefunden"
        )

    # Beschädigtes großes Ä am Wortanfang, z. B. Änderungen.
    if re.search(
        r"(?m)(?:^|[\s(])\?(?:nder|nderung|nderungen)",
        text,
    ):
        problems.append(
            "möglicherweise beschädigtes 'Ä' gefunden"
        )

    if problems:
        details = "; ".join(problems)

        raise RuntimeError(
            f"{label} enthält wahrscheinlich beschädigte "
            f"Umlaute/UTF-8-Zeichen: {details}. "
            "Release wurde aus Sicherheitsgründen abgebrochen."
        )



def validate_repository_text_encoding() -> None:
    """Prüft relevante Repository-Dateien auf bekannte Encoding-Schäden."""

    extensions = {
        ".py", ".json", ".md", ".txt",
        ".yml", ".yaml", ".html", ".js",
        ".css", ".ps1", ".cmd", ".bat",
    }

    skip_dirs = {
        ".git", ".venv", "venv", "__pycache__",
        ".pytest_cache", ".mypy_cache", ".ruff_cache",
        "release", "dist", "build", "node_modules",
    }

    q = "?"

    damaged_words = (
        q + "ber",
        "f" + q + "r",
        "F" + q + "r",
        "H" + q + "rbuch",
        "H" + q + "rb" + q + "cher",
        "unterst" + q + "tzt",
        "verf" + q + "gbar",
        "f" + q + "lschlich",
        "zus" + q + "tz",
        q + "brigen",
        "Priorit" + q + "t",
        "k" + q + "nnen",
        q + "nderung",
        q + "nderungen",
        "ge" + q + "ndert",
        q + "bernommen",
        "g" + q + "ltig",
        "Ung" + q + "ltig",
        "ung" + q + "ltig",
        "k" + q + "nstlich",
        "enth" + q + "lt",
        "zuverl" + q + "ssig",
        "ben" + q + "tigt",
        "Schreibvorg" + q + "nge",
        "l" + q + "schen",
    )

    # Als Unicode-Escapes im Quelltext, damit der Guard
    # seine eigenen Suchmuster nicht selbst findet.
    mojibake = (
        "\u00c3\u00a4",
        "\u00c3\u00b6",
        "\u00c3\u00bc",
        "\u00c3\u0084",
        "\u00c3\u0096",
        "\u00c3\u009c",
        "\u00c3\u009f",
        "\u00e2\u20ac\u201c",
        "\u00e2\u20ac\u201d",
        "\u00e2\u20ac\u2122",
        "\u00e2\u20ac\u0153",
        "\u00e2\u20ac\u017e",
        "\ufffd",
    )

    allowed = {
        (
            "plugins/metadata_editor/tests/"
            "test_ai_metadata_edition_preview_v043.py",
            "Ver" + q + "ffentlichung",
        ),
    }

    problems = []
    checked = 0

    for candidate in sorted(ROOT.rglob("*")):
        if not candidate.is_file():
            continue

        if any(
            part in skip_dirs
            or part.endswith("-venv")
            for part in candidate.parts
        ):
            continue

        if candidate.suffix.lower() not in extensions:
            continue

        checked += 1
        rel = candidate.relative_to(ROOT).as_posix()

        try:
            content = candidate.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            problems.append(
                f"{rel}: kein gültiges UTF-8 ({exc})"
            )
            continue

        for number, line in enumerate(content.splitlines(), 1):
            for token in damaged_words + mojibake:
                if token not in line:
                    continue

                if (rel, token) in allowed:
                    continue

                problems.append(
                    f"{rel}:{number}: "
                    f"verdächtiges Encoding-Muster {token!r}"
                )

    if problems:
        preview = "\n".join(problems[:30])

        if len(problems) > 30:
            preview += (
                f"\n... und {len(problems) - 30} weitere Treffer"
            )

        raise RuntimeError(
            "Repository enthält wahrscheinlich beschädigte "
            "UTF-8-/Umlaut-Texte:\n"
            + preview
            + "\nRelease wurde aus Sicherheitsgründen abgebrochen."
        )

    print(
        f"[OK] Repository-Encoding geprüft: "
        f"{checked} Textdateien ohne bekannte Schäden."
    )

def run(*args: str, capture: bool = False) -> str:
    print("+", " ".join(args))
    result = subprocess.run(
        args,
        cwd=ROOT,
        check=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
    )
    return result.stdout.rstrip("\r\n") if capture else ""


def git(*args: str, capture: bool = False) -> str:
    return run("git", *args, capture=capture)


def load_build_helpers():
    spec = importlib.util.spec_from_file_location("mediahub_build_plugins", BUILD_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("build_plugins.py konnte nicht geladen werden.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "safe_package_name"):
        raise RuntimeError("safe_package_name fehlt in build_plugins.py.")
    return module


def load_plugins() -> list[Plugin]:
    build = load_build_helpers()
    plugins: list[Plugin] = []

    source_groups = (
        ("MediaHub", PLUGINS_DIR, ".mhplugin"),
        ("AI-Node", AI_NODE_PLUGINS_DIR, ".mhaiplugin"),
    )

    for group, source_root, extension in source_groups:
        if not source_root.exists():
            continue

        for manifest_path in sorted(source_root.glob("*/plugin.json")):
            data = json.loads(manifest_path.read_text(encoding="utf-8"))

            for field in ("id", "name", "version"):
                if not data.get(field):
                    raise RuntimeError(
                        f"Pflichtfeld {field!r} fehlt in {manifest_path}"
                    )

            key = manifest_path.parent.name

            if group == "AI-Node":
                if not hasattr(build, "safe_ai_package_name"):
                    raise RuntimeError(
                        "safe_ai_package_name fehlt in build_plugins.py. "
                        "Die AI-Node-Build-Unterstützung ist unvollständig."
                    )
                package_name = str(build.safe_ai_package_name(data, key))
                api_version = str(data.get("api_version") or "nicht angegeben")
                compatibility = f"AI-Node API {api_version}"
            else:
                package_name = str(build.safe_package_name(data, key))
                minimum = str(
                    data.get("minimum_mediahub_version")
                    or data.get("minimum_mediahub")
                    or "nicht angegeben"
                )
                compatibility = f"mindestens MediaHub v{minimum}"

            plugins.append(
                Plugin(
                    key=key,
                    plugin_id=str(data["id"]),
                    name=str(data["name"]),
                    version=str(data["version"]),
                    package_name=package_name,
                    compatibility=compatibility,
                    description=str(data.get("description") or "").strip(),
                    manifest_path=manifest_path,
                    group=group,
                    extension=extension,
                )
            )

    if not plugins:
        raise RuntimeError("Keine Plugins gefunden.")

    seen_ids: dict[str, Path] = {}
    for plugin in plugins:
        previous = seen_ids.get(plugin.plugin_id)
        if previous is not None:
            raise RuntimeError(
                f"Doppelte Plugin-ID {plugin.plugin_id!r}: "
                f"{previous} und {plugin.manifest_path}"
            )
        seen_ids[plugin.plugin_id] = plugin.manifest_path

    return plugins

def infer_tag(text: str) -> str:
    match = re.search(
        r"^#\s+MediaHub Plugins\s+v?(\d+\.\d+\.\d+)\b",
        text,
        re.MULTILINE,
    )
    if not match:
        raise RuntimeError(
            "Release-Version konnte nicht aus RELEASE_NOTES_PENDING.md gelesen werden. "
            "Erwartet: # MediaHub Plugins v0.5.5"
        )
    return f"v{match.group(1)}"


def extract_plugin_bodies(text: str, plugins: list[Plugin]) -> dict[str, str]:
    bodies: dict[str, str] = {}
    heading_re = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
    matches = list(heading_re.finditer(text))

    for index, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[start:end].strip()

        for plugin in plugins:
            if re.match(
                rf"^{re.escape(plugin.name)}(?:\s+v?\d+\.\d+\.\d+)?$",
                heading,
                re.IGNORECASE,
            ):
                bodies[plugin.key] = body
                break

    return bodies


def generic_body(plugin: Plugin) -> str:
    if plugin.description:
        return f"- {plugin.description}"
    return "- Aktueller Plugin-Stand wurde aus dem Manifest übernommen."


def build_release_notes(source: str, plugins: list[Plugin], tag: str, selected: Plugin | None = None) -> str:
    bodies = extract_plugin_bodies(source, plugins)
    lines = [f"# MediaHub Plugins {tag} – " + (f"Einzel-Release: {selected.name}" if selected else "vollständiges Release"), ""]

    for plugin in plugins:
        lines.append(f"## {plugin.name} v{plugin.version}")
        lines.append("")
        body = bodies.get(plugin.key) or generic_body(plugin)
        if not plugin.publishable:
            if "nicht als GitHub-Release-Plugin" not in body and "nicht veröffentlicht" not in body:
                body += "\n- Entwicklungsstand: kein veröffentlichtes Plugin-Paket."
        lines.append(body)
        lines.append("")

    if selected:
        lines.extend(["## Release-Umfang", "", f"- Auf GitHub neu gebaut: **{selected.name} v{selected.version}**.",
            "- Alle anderen Plugin-Pakete werden unverändert aus einem vorherigen GitHub-Release übernommen und mit SHA256 geprüft.",
            "- Die vollständige Plugin-Übersicht zeigt den gemeinsamen Katalogstand, nicht neu gebaute Pakete.", ""])
    placeholders = [plugin for plugin in plugins if not plugin.publishable]
    if placeholders and not selected:
        lines.append("## Gemeinsamer Release-Stand")
        lines.append("")
        lines.append("- Alle veröffentlichten Plugins wurden aus den aktuellen Manifesten vollständig neu gebaut.")
        lines.append("- Für jedes veröffentlichte Plugin stehen eine `.mhplugin`- oder `.mhaiplugin`-Datei und eine `.sha256`-Prüfsumme bereit.")
        lines.append("- Die MediaHub- und AI-Node-Plugin-Kataloge wurden aus den aktuellen Manifesten erzeugt.")
        lines.append("- Geplante Plugins mit Version 0.0.0 bleiben im Katalog sichtbar, werden aber nicht als veröffentlichte Release-Pakete geprüft.")
        lines.append("")

    # Den dokumentierten Build- und Teststand aus den Pending-Notizen übernehmen.
    section = re.search(
        r"^## Gemeinsamer Build- und Teststand\s*\n(.*?)(?=^## |\Z)",
        source,
        re.MULTILINE | re.DOTALL,
    )
    if section:
        lines.extend([
            "## Gemeinsamer Build- und Teststand",
            "",
            section.group(1).strip(),
            "",
        ])

    build = load_build_helpers()
    nulltest_version, nulltest_script = build.select_plugin_nulltest_source()
    nulltest_version_text = ".".join(map(str, nulltest_version))
    nulltest_asset_name = f"MediaHub_Plugin_Nulltest_v{nulltest_version_text}.zip"
    lines.extend(["## Release-Infrastruktur", "",
        "- Der aktuelle reguläre Nulltest wird automatisch numerisch aus seinem Dateinamen ermittelt; DEV-Varianten werden nicht paketiert.",
        "- Nulltest-Quellen werden unabhängig von Git-Zeilenenden reproduzierbar paketiert und mit SHA256 geprüft.",
        "- Platzhalter bleiben im Katalog, aber nicht in den öffentlichen Release-Assets. Das Quellpaket enthält reguläre Voice-Quellen und eine eigene SHA256-Datei.", ""])
    lines.extend([
        f"## Zusatzwerkzeug: MediaHub Plugin-Nulltest v{nulltest_version_text}", "",
        f"- Separates ZIP-Asset `{nulltest_asset_name}` mit SHA256-Prüfsumme.",
        f"- Enthaltenes Testskript: `{nulltest_script.name}`.",
        "- Nulltest ist ein Diagnosewerkzeug, kein installierbares Plugin.",
        "- Frühere Teststände und offene Tests sind im Abschnitt 'Gemeinsamer Build- und Teststand' dokumentiert.", "",
    ])
    return "\n".join(lines).rstrip() + "\n"


def build_readme(notes: str, plugins: list[Plugin], tag: str) -> str:
    version_lines = "\n".join(
        f"- **{plugin.name} {plugin.version}**" for plugin in plugins
    )
    compatibility = "\n".join(
        f"- **{plugin.name} {plugin.version}** – {plugin.compatibility}"
        for plugin in plugins
    )

    return f"""# MediaHub Plugins

Offizielles Erweiterungs-Repository für MediaHub.

## Aktueller Stand

{version_lines}

{notes.strip()}

## Kompatibilität

{compatibility}

## Projektaufbau

- `plugins/` – MediaHub-Plugins (`.mhplugin`)
- `ai_node_plugins/` – AI-Node-/Raspberry-Pi-Plugins (`.mhaiplugin`)
- `shared/` – gemeinsam genutzte Laufzeiten, APIs und Design-Bausteine
- `catalog/` – Plugin-Store- und Updatekataloge
- `docs/` – Architektur-, Design- und Entwicklungsunterlagen
- `tools/dev/` – dauerhaft nützliche Entwickler- und Diagnosetools
- `release/` – lokal und in GitHub Actions erzeugte Plugin-Pakete

Jedes Plugin bleibt optional und kann einzeln installiert, aktualisiert und entfernt werden.

## Release ausführen

Lokaler Prüflauf ohne Veröffentlichung:

```powershell
release_plugins.cmd -Tag {tag} -NoPush
```

Vollständiges Release:

```powershell
release_plugins.cmd -Tag {tag}
```

Alle Versions- und Paketnamen werden automatisch aus den jeweiligen
`plugins/*/plugin.json` und `ai_node_plugins/*/plugin.json` übernommen.
Der neueste reguläre Nulltest wird automatisch erkannt; seine Prüfsumme wird beim Build erzeugt.
Ein fehlgeschlagener, noch unveröffentlichter Tag kann mit dem bestehenden
Release-Assistenten über `--retry-failed-tag OLD_COMMIT` wiederaufgenommen werden.
Bereits veröffentlichte Tags und abweichende Remote-Refs bleiben unverändert.
"""


def verify_document_versions(text: str, plugins: list[Plugin], label: str) -> None:
    for plugin in plugins:
        expected = f"{plugin.name} v{plugin.version}"
        alternate = f"{plugin.name} {plugin.version}"

        if plugin.publishable:
            if expected not in text and alternate not in text:
                raise RuntimeError(f"{label}: aktuelle Version fehlt: {expected}")
        elif label == "README.md":
            if alternate not in text:
                raise RuntimeError(f"{label}: Platzhalterversion fehlt: {alternate}")

        found = re.findall(
            rf"{re.escape(plugin.name)}\s+v?(\d+\.\d+\.\d+)",
            text,
            re.IGNORECASE,
        )
        wrong = {version for version in found if version != plugin.version}
        if wrong:
            raise RuntimeError(
                f"{label}: veraltete Version(en) für {plugin.name}: {sorted(wrong)}"
            )


def verify_catalog(plugins: list[Plugin]) -> None:
    plugins = [plugin for plugin in plugins if plugin.group == "MediaHub"]

    if not CATALOG.is_file():
        raise RuntimeError(f"Plugin-Store-Katalog fehlt: {CATALOG}")

    raw = CATALOG.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise RuntimeError(f"Plugin-Katalog enthält UTF-8-BOM: {CATALOG}")

    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise RuntimeError(
            f"Plugin-Katalog ist nicht gültiges UTF-8: {CATALOG}"
        ) from exc

    if data.get("schema_version") != 2:
        raise RuntimeError("Plugin-Katalog verwendet nicht schema_version 2.")
    if data.get("repository") != "Master0701/MediaHub_Plugins":
        raise RuntimeError("Plugin-Katalog enthält ein falsches Repository.")

    products = data.get("plugins")
    if not isinstance(products, list):
        raise RuntimeError("Plugin-Katalogfeld 'plugins' ist keine Liste.")

    by_id: dict[str, dict] = {}
    for item in products:
        if not isinstance(item, dict):
            raise RuntimeError("Plugin-Katalog enthält einen ungültigen Eintrag.")

        plugin_id = str(item.get("id") or "")
        if not plugin_id:
            raise RuntimeError("Plugin-Katalog enthält einen Eintrag ohne ID.")
        if plugin_id in by_id:
            raise RuntimeError(f"Doppelter Katalogeintrag: {plugin_id}")

        by_id[plugin_id] = item

    expected_ids = {plugin.plugin_id for plugin in plugins}
    unexpected_ids = sorted(set(by_id) - expected_ids)
    if unexpected_ids:
        raise RuntimeError(
            "Plugin-Katalog enthält unbekannte Plugin-IDs: "
            + ", ".join(unexpected_ids)
        )

    for plugin in plugins:
        item = by_id.get(plugin.plugin_id)
        if not item:
            raise RuntimeError(
                f"Katalogeintrag fehlt: {plugin.name} ({plugin.plugin_id})"
            )

        if str(item.get("version")) != plugin.version:
            raise RuntimeError(
                f"Katalogversion falsch für {plugin.name}: "
                f"{item.get('version')} != {plugin.version}"
            )

        if str(item.get("release_asset")) != plugin.artifact:
            raise RuntimeError(
                f"Katalogpaket falsch für {plugin.name}: "
                f"{item.get('release_asset')} != {plugin.artifact}"
            )

        if str(item.get("sha256_asset")) != plugin.artifact + ".sha256":
            raise RuntimeError(
                f"Katalog-Prüfsummenpaket falsch für {plugin.name}"
            )

        manifest = json.loads(
            plugin.manifest_path.read_text(encoding="utf-8")
        )
        catalog_settings = manifest.get("catalog") or {}

        if plugin.publishable:
            expected_status = "available"
            expected_auto_install = bool(
                catalog_settings.get("auto_install", True)
            )
        else:
            expected_status = "planned"
            expected_auto_install = False

        actual_status = str(item.get("status") or "")
        actual_auto_install = bool(item.get("auto_install"))

        if actual_status != expected_status:
            raise RuntimeError(
                f"Katalogstatus falsch für {plugin.name}: "
                f"{actual_status} != {expected_status}"
            )

        if actual_auto_install != expected_auto_install:
            raise RuntimeError(
                f"Katalog-Auto-Install-Einstellung falsch für {plugin.name}: "
                f"{actual_auto_install} != {expected_auto_install}"
            )

        if not plugin.publishable and actual_auto_install:
            raise RuntimeError(
                f"Platzhalter-Plugin darf nicht automatisch installierbar sein: "
                f"{plugin.name}"
            )


def verify_ai_catalog(plugins: list[Plugin]) -> None:
    ai_plugins = [
        plugin for plugin in plugins
        if plugin.group == "AI-Node"
    ]

    if not AI_CATALOG.is_file():
        raise RuntimeError(
            f"AI-Node-Plugin-Katalog fehlt: {AI_CATALOG}"
        )

    raw = AI_CATALOG.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise RuntimeError(
            f"AI-Node-Katalog enthält UTF-8-BOM: {AI_CATALOG}"
        )

    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise RuntimeError(
            f"AI-Node-Katalog ist nicht gültiges UTF-8: {AI_CATALOG}"
        ) from exc

    if data.get("schema_version") != 1:
        raise RuntimeError(
            "AI-Node-Katalog verwendet nicht schema_version 1."
        )
    if data.get("repository") != "Master0701/MediaHub_Plugins":
        raise RuntimeError(
            "AI-Node-Katalog enthält ein falsches Repository."
        )
    if data.get("package_extension") != ".mhaiplugin":
        raise RuntimeError(
            "AI-Node-Katalog enthält eine falsche Paketendung."
        )

    items = data.get("plugins")
    if not isinstance(items, list):
        raise RuntimeError(
            "AI-Node-Katalogfeld 'plugins' ist keine Liste."
        )

    by_id: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            raise RuntimeError(
                "AI-Node-Katalog enthält einen ungültigen Eintrag."
            )

        plugin_id = str(item.get("id") or "")
        if not plugin_id:
            raise RuntimeError(
                "AI-Node-Katalog enthält einen Eintrag ohne ID."
            )
        if plugin_id in by_id:
            raise RuntimeError(
                f"Doppelter AI-Node-Katalogeintrag: {plugin_id}"
            )
        by_id[plugin_id] = item

    expected_ids = {plugin.plugin_id for plugin in ai_plugins}
    actual_ids = set(by_id)

    missing_ids = sorted(expected_ids - actual_ids)
    unexpected_ids = sorted(actual_ids - expected_ids)

    if missing_ids:
        raise RuntimeError(
            "AI-Node-Katalogeinträge fehlen: "
            + ", ".join(missing_ids)
        )
    if unexpected_ids:
        raise RuntimeError(
            "AI-Node-Katalog enthält unbekannte Plugin-IDs: "
            + ", ".join(unexpected_ids)
        )

    for plugin in ai_plugins:
        item = by_id[plugin.plugin_id]

        if str(item.get("version")) != plugin.version:
            raise RuntimeError(
                f"AI-Katalogversion falsch für {plugin.name}: "
                f"{item.get('version')} != {plugin.version}"
            )

        release_asset = str(
            item.get("release_asset")
            or item.get("package_asset")
            or ""
        )
        if release_asset != plugin.artifact:
            raise RuntimeError(
                f"AI-Katalogpaket falsch für {plugin.name}: "
                f"{release_asset} != {plugin.artifact}"
            )

        if (
            str(item.get("sha256_asset"))
            != plugin.artifact + ".sha256"
        ):
            raise RuntimeError(
                f"AI-Katalog-Prüfsummenpaket falsch für "
                f"{plugin.name}"
            )


def build_plugin_nulltest_release_asset() -> None:
    # Gleiche Build-Funktion wie bei `python build_plugins.py nulltest`.
    build = load_build_helpers()
    build.build_plugin_nulltest_release_asset()


def verify_plugin_nulltest_release_asset() -> None:
    """Verify the same newest unambiguous nulltest used by the build."""
    build = load_build_helpers()
    version, script = build.select_plugin_nulltest_source()
    version_text = ".".join(map(str, version))
    artifact = RELEASE_DIR / f"MediaHub_Plugin_Nulltest_v{version_text}.zip"
    checksum_file = artifact.with_name(artifact.name + ".sha256")
    if not artifact.is_file() or not checksum_file.is_file():
        raise RuntimeError(f"Nulltest-Asset oder SHA256 fehlt: {artifact.name}")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if checksum_file.read_text(encoding="utf-8").split() != [digest, artifact.name]:
        raise RuntimeError("Nulltest-Asset SHA256 oder Dateiname stimmt nicht.")
    build.verify_nulltest_archive(artifact, version, script)
    print(f"[OK] Nulltest-Asset {artifact.name}, Quelle und SHA256 geprueft.")


def verify_artifacts(plugins: list[Plugin]) -> None:
    expected_names: set[str] = set()

    for plugin in plugins:
        artifact = RELEASE_DIR / plugin.artifact
        checksum_file = artifact.with_name(
            artifact.name + ".sha256"
        )

        if not artifact.is_file():
            raise RuntimeError(f"Build-Datei fehlt: {artifact}")
        if not checksum_file.is_file():
            raise RuntimeError(f"Prüfsumme fehlt: {checksum_file}")

        expected = hashlib.sha256(
            artifact.read_bytes()
        ).hexdigest()
        recorded = checksum_file.read_text(
            encoding="utf-8"
        ).strip().split()[0]

        if expected.lower() != recorded.lower():
            raise RuntimeError(
                f"SHA256 stimmt nicht: {artifact.name}"
            )

        expected_names.add(plugin.artifact)
        expected_names.add(plugin.artifact + ".sha256")

    stale = [
        path.name
        for path in RELEASE_DIR.iterdir()
        if path.is_file()
        and (
            ".mhplugin" in path.name
            or ".mhaiplugin" in path.name
        )
        and path.name not in expected_names
    ]

    if stale:
        raise RuntimeError(
            "Veraltete Build-Dateien gefunden: "
            + ", ".join(sorted(stale))
        )


def verify_selected_artifact(plugin: Plugin) -> None:
    artifact = RELEASE_DIR / plugin.artifact
    checksum = RELEASE_DIR / (plugin.artifact + ".sha256")
    if not artifact.is_file() or not checksum.is_file():
        raise RuntimeError(f"Einzel-Plugin-Asset fehlt: {plugin.artifact}")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if checksum.read_text(encoding="utf-8").split()[0].lower() != digest:
        raise RuntimeError(f"SHA256 falsch: {plugin.artifact}")
    print(f"[OK] Einzel-Plugin-Paket und SHA256 geprüft: {plugin.artifact}")


TEMP_FILE_PATTERNS = (
    re.compile(
        r"^MediaHub_.*_Patch.*\.(?:zip|7z|rar)(?:\.sha256)?$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^.*_Patch.*\.(?:zip|7z|rar)(?:\.sha256)?$",
        re.IGNORECASE,
    ),
    re.compile(r"^release_report.*\.(?:json|txt)$", re.IGNORECASE),
)

TEMP_DIR_PATTERNS = (
    re.compile(r"^_ai_v.*$", re.IGNORECASE),
    re.compile(r"^_patch_backup_.*$", re.IGNORECASE),
    re.compile(r"^_release_preflight_patch.*$", re.IGNORECASE),
    re.compile(r"^_release_cleanup_.*$", re.IGNORECASE),
    re.compile(r"^patch$", re.IGNORECASE),
    re.compile(r"^patch_files$", re.IGNORECASE),
    re.compile(r"^backup_.*$", re.IGNORECASE),
)


def _matches_any(name: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(pattern.match(name) for pattern in patterns)


def _tracked_paths() -> list[str]:
    output = git("ls-files", "-z", capture=True)
    return [
        item.replace("\\", "/")
        for item in output.split("\0")
        if item.strip()
    ]


def _remove_temp_path(path: Path, *, tracked: bool) -> None:
    relative = path.relative_to(ROOT).as_posix()

    if tracked:
        run(
            "git",
            "rm",
            "-r",
            "-f",
            "--ignore-unmatch",
            "--",
            relative,
        )
        return

    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _commit_cleanup_if_needed() -> bool:
    result = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        cwd=ROOT,
    )

    if result.returncode == 0:
        return False
    if result.returncode != 1:
        raise RuntimeError("Could not inspect staged cleanup changes.")

    run(
        "git",
        "commit",
        "-m",
        "Remove temporary release and patch files",
    )
    return True


def cleanup_preflight(*, assume_yes: bool = False) -> None:
    del assume_yes

    tracked_paths = _tracked_paths()
    tracked_top_levels = {
        item.split("/", 1)[0]
        for item in tracked_paths
    }

    candidates: dict[str, bool] = {}

    for name in tracked_top_levels:
        path = ROOT / name

        if path.is_file() and _matches_any(name, TEMP_FILE_PATTERNS):
            candidates[name] = True
        elif path.is_dir() and _matches_any(name, TEMP_DIR_PATTERNS):
            candidates[name] = True

    for path in ROOT.iterdir():
        name = path.name

        if path.is_file() and _matches_any(name, TEMP_FILE_PATTERNS):
            candidates.setdefault(name, name in tracked_top_levels)
        elif path.is_dir() and _matches_any(name, TEMP_DIR_PATTERNS):
            candidates.setdefault(name, name in tracked_top_levels)

    removed_files = 0
    removed_dirs = 0

    for name, tracked in sorted(candidates.items()):
        path = ROOT / name

        if path.is_dir():
            removed_dirs += 1
        else:
            removed_files += 1

        state = "tracked" if tracked else "local"
        print(f"[CLEAN] Removing {state} release helper: {name}")
        _remove_temp_path(path, tracked=tracked)

    cleanup_commit = _commit_cleanup_if_needed()

    print("")
    print("===== Release Preflight =====")
    print(f"[OK] Temporary patch/archive files removed: {removed_files}")
    print(f"[OK] Temporary work/backup folders removed: {removed_dirs}")

    if cleanup_commit:
        print("[OK] Cleanup changes committed automatically")
    else:
        print("[OK] No tracked helper files required cleanup")

    print("[OK] Strict Git worktree check follows")


ALLOWED_RELEASE_ROOTS = (
    "plugins/",
    "ai_node_plugins/",
    "shared/",
    "src/",
    "tools/",
    "docs/",
    "catalog/",
    "tests/",
    ".github/",
)

ALLOWED_RELEASE_FILES = {
    ".gitignore",
    "LICENSE",
    "README.md",
    "pyproject.toml",
    "CHANGELOG.md",
    "RELEASE_NOTES.md",
    "RELEASE_NOTES_PENDING.md",
    "GIT_COMMIT_VORSCHLAG.txt",
    "GIT_TEXTE_FUER_RELEASE_NOTES_PENDING.md",
    "THIRD_PARTY_LICENSES.md",
    "build_plugins.py",
    "prepare_plugin_release.py",
    "release_plugins.py",
    "RELEASE_PLAN.json",
    "release_asset_prepare.py",
    "voice_release_gate.py",
    "release_plugins.ps1",
    "release_plugins.cmd",
    "validate_plugins.py",
}


def normalize_status_path(raw: str) -> str:
    path = raw.strip().strip('"').replace("\\\\", "/")
    if " -> " in path:
        path = path.split(" -> ", 1)[1].strip().strip('"')
    return path


def is_allowed_release_path(path: str) -> bool:
    normalized = normalize_status_path(path)
    return (
        normalized in ALLOWED_RELEASE_FILES
        or any(
            normalized.startswith(root)
            for root in ALLOWED_RELEASE_ROOTS
        )
    )


def worktree_entries() -> list[tuple[str, str]]:
    output = git("status", "--porcelain=v1", "--untracked-files=all", "-z", capture=True)
    parts = output.split("\0")
    entries: list[tuple[str, str]] = []
    index = 0

    while index < len(parts):
        item = parts[index]
        index += 1
        if not item:
            continue

        status = item[:2]
        path = item[3:] if len(item) > 3 else ""

        if status[0] in {"R", "C"} and index < len(parts):
            path = parts[index]
            index += 1

        entries.append((status, normalize_status_path(path)))

    return entries


def validate_release_worktree() -> list[tuple[str, str]]:
    entries = worktree_entries()
    unexpected = [
        f"{status} {path}"
        for status, path in entries
        if not is_allowed_release_path(path)
    ]

    if unexpected:
        raise RuntimeError(
            "Unerwartete Dateien im Arbeitsbaum. "
            "Release wurde gestoppt:\n"
            + "\n".join(unexpected)
        )

    if entries:
        print("")
        print("Erwartete Projektaenderungen erkannt:")
        for status, path in entries:
            print(f"  {status} {path}")
    else:
        print("[OK] Keine offenen Projektaenderungen vor dem Release.")

    return entries


def planned_release_paths(explicit_paths: list[str]) -> list[str]:
    """Select changed files only; reject unexpected paths and directories."""
    entries = validate_release_worktree()
    changed = {path for _, path in entries}
    if explicit_paths:
        selected = [normalize_status_path(path) for path in explicit_paths]
        missing = sorted(changed.difference(selected))
        if missing:
            raise RuntimeError(
                "Nicht freigegebene Aenderungen vorhanden; Release abgebrochen:\n"
                + "\n".join(missing)
            )
    else:
        selected = sorted(changed)
    for path in selected:
        if not path or path.startswith("/") or ".." in path.split("/"):
            raise RuntimeError(f"Ungueltiger Release-Pfad: {path!r}")
        if not is_allowed_release_path(path):
            raise RuntimeError(f"Release-Pfad nicht erlaubt: {path!r}")
        if (ROOT / path).is_dir():
            raise RuntimeError(f"Ordner statt Datei ausgewaehlt: {path!r}")
    return selected


def stage_release_changes(selected_paths: list[str]) -> list[str]:
    """Stage only explicitly selected files, never whole plugin directories."""
    if not selected_paths:
        raise RuntimeError(
            "Keine Release-Dateien gewaehlt. --release-path fuer jede "
            "freigegebene Datei angeben; parallele Aenderungen bleiben unangetastet."
        )
    existing_staged = git("diff", "--cached", "--name-only", capture=True)
    if existing_staged.strip():
        raise RuntimeError("Git-Index ist bereits belegt; keine automatische Uebernahme.")
    for item in selected_paths:
        normalized = item.replace("\\", "/").strip("/")
        if not normalized or normalized in (".", "..") or ".." in normalized.split("/"):
            raise RuntimeError(f"Ungueltiger Release-Pfad: {item!r}")
        if not is_allowed_release_path(normalized):
            raise RuntimeError(f"Release-Pfad nicht erlaubt: {item!r}")
        if (ROOT / normalized).is_dir():
            raise RuntimeError(f"Nur einzelne Dateien freigeben, keine Ordner: {item!r}")
    run("git", "add", "-A", "--", *selected_paths)

    staged = git(
        "diff",
        "--cached",
        "--name-only",
        "--diff-filter=ACDMRTUXB",
        "-z",
        capture=True,
    )
    paths = [
        normalize_status_path(item)
        for item in staged.split("\0")
        if item.strip()
    ]

    unexpected = [
        path for path in paths
        if not is_allowed_release_path(path)
    ]
    if unexpected:
        run("git", "reset", "--", *unexpected)
        raise RuntimeError(
            "Unerwartete Dateien wurden aus dem Release-Commit entfernt:\\n"
            + "\n".join(unexpected)
        )

    return paths


def commit_release_changes(tag: str, selected_paths: list[str]) -> None:
    staged = stage_release_changes(selected_paths)

    if not staged:
        print("Keine Quellcode- oder Release-Aenderungen zu committen.")
        return

    print("")
    print("Dateien im Release-Commit:")
    for path in staged:
        print(f"  - {path}")

    run(
        "git",
        "commit",
        "-m",
        f"Prepare MediaHub Plugins {tag} release",
    )


def ensure_clean_before_publish() -> None:
    status = git("status", "--porcelain=v1", capture=True)
    if status:
        raise RuntimeError(
            "Der Arbeitsbaum ist nach dem Release-Commit nicht sauber:\\n"
            + status
        )
    print("[OK] Arbeitsbaum ist nach dem Release-Commit sauber.")


def failed_tag_ref(tag: str, expected_commit: str) -> str:
    """Permit an explicit recovery only for an unpublished, unchanged tag."""
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag) or not re.fullmatch(r"[0-9a-f]{40}", expected_commit):
        raise RuntimeError("Retry benötigt einen regulären Tag und den vollständigen alten Commit.")
    origin = git("remote", "get-url", "origin", capture=True)
    if origin not in ("https://github.com/Master0701/MediaHub_Plugins.git", "https://github.com/Master0701/MediaHub_Plugins", "git@github.com:Master0701/MediaHub_Plugins.git"):
        raise RuntimeError("Retry nur für das vorgesehene Plugin-Repository.")
    ref = f"refs/tags/{tag}"
    lines = git("ls-remote", "--tags", "origin", ref, ref + "^{}", capture=True)
    refs = {name: sha for sha, name in (line.split() for line in lines.splitlines())}
    old = refs.get(ref)
    if not old or refs.get(ref + "^{}", old) != expected_commit:
        raise RuntimeError("Remote-Tag fehlt oder zeigt nicht auf den angegebenen fehlgeschlagenen Commit.")
    if git("rev-parse", ref, capture=True) != old or git("rev-list", "-n", "1", tag, capture=True) != expected_commit:
        raise RuntimeError("Lokaler und entfernter Tag stimmen nicht überein.")
    if git("branch", "--show-current", capture=True) != "main":
        raise RuntimeError("Retry benötigt den main-Branch.")
    git("merge-base", "--is-ancestor", expected_commit, "HEAD")
    # A missing release is meaningful only if the repository itself is accessible.
    base = "https://api.github.com/repos/Master0701/MediaHub_Plugins"
    headers = {"User-Agent": "MediaHub-Release-Assistent", "Accept": "application/vnd.github+json"}
    with urllib.request.urlopen(urllib.request.Request(base, headers=headers), timeout=30) as response:
        if json.load(response).get("full_name", "").lower() != "master0701/mediahub_plugins":
            raise RuntimeError("GitHub-Repository nicht eindeutig bestätigt.")
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/releases/tags/" + tag, headers=headers), timeout=30):
            raise RuntimeError("Bereits veröffentlichter Release bleibt unverändert.")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
    return old


def publish_failed_tag(tag: str, expected_commit: str, original_ref: str) -> None:
    old = failed_tag_ref(tag, expected_commit)
    if old != original_ref:
        raise RuntimeError("Tag wurde während der Prüfung verändert.")
    ref = f"refs/tags/{tag}"
    # No remote deletion. Atomic, leased push protects against concurrent tag changes.
    run("git", "tag", "-f", "-a", tag, "-m", f"MediaHub Plugins {tag}")
    new = git("rev-parse", ref, capture=True)
    try:
        run("git", "push", "--atomic", f"--force-with-lease={ref}:{old}", "origin", "HEAD:refs/heads/main", f"{ref}:{ref}")
    except Exception:
        run("git", "update-ref", ref, old, new)
        raise


def update_tag(tag: str) -> None:
    local_existing = git(
        "tag",
        "--list",
        tag,
        capture=True,
    )

    if local_existing:
        raise RuntimeError(
            f"Release-Tag {tag} existiert lokal bereits. "
            "Bestehende Release-Tags werden niemals gelöscht, "
            "verschoben oder neu erstellt."
        )

    remote_existing = git(
        "ls-remote",
        "--tags",
        "origin",
        f"refs/tags/{tag}",
        capture=True,
    )

    if remote_existing:
        raise RuntimeError(
            f"Release-Tag {tag} existiert auf origin bereits. "
            "Bestehende Release-Tags werden niemals gelöscht, "
            "verschoben oder neu erstellt."
        )

    run(
        "git",
        "tag",
        "-a",
        tag,
        "-m",
        f"MediaHub Plugins {tag}",
    )
    run(
        "git",
        "push",
        "origin",
        tag,
    )




# MediaHub AI archive cleanup v2
def cleanup_mediahub_ai_archives() -> int:
    removed = 0
    for archive in sorted(ROOT.glob("MediaHub_AI_*.zip")):
        if not archive.is_file():
            continue
        print(
            "[CLEAN] Removing local release helper: "
            + archive.name
        )
        archive.unlink()
        removed += 1
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Universeller MediaHub-Plugin-Release-Assistent v3"
    )
    parser.add_argument("--plugin", help="Optional: einzelnes Plugin (Ordnername oder Plugin-ID)")
    parser.add_argument("--tag", help="Release-Tag, z. B. v0.5.5")
    parser.add_argument("--retry-failed-tag", metavar="OLD_COMMIT", help="Unveröffentlichten fehlgeschlagenen Tag nach vollständigem Build und Test gezielt wiederaufnehmen")
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--no-push", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="Nur lesen und pruefen; kein Build, Cleanup, Git oder Upload")
    parser.add_argument("--release-path", action="append", default=[],
                        help="Optional: einzelne Dateien explizit freigeben; Standard: alle erwarteten Aenderungen")
    args = parser.parse_args()

    # Keine automatische Bereinigung: sie konnte Dateien loeschen und
    # eigene Commits ausloesen, noch vor der Freigabe.
    voice_release_gate.check_source(ROOT)
    voice_release_gate.audit_local_if_present(ROOT)
    selected_before_build = planned_release_paths(args.release_path)
    validate_repository_text_encoding()
    plugins = load_plugins()
    selected = None
    if args.plugin:
        matches = [p for p in plugins if args.plugin in (p.key, p.plugin_id)]
        if len(matches) != 1 or not matches[0].publishable:
            raise RuntimeError("Plugin nicht eindeutig oder nicht veröffentlichbar: " + args.plugin)
        selected = matches[0]

    pending_text = (PENDING if PENDING.exists() or not args.retry_failed_tag else RELEASE_NOTES).read_text(encoding="utf-8")
    validate_release_text_encoding(
        pending_text,
        "RELEASE_NOTES_PENDING.md",
    )

    tag = args.tag or infer_tag(pending_text)
    if not tag.startswith("v"):
        tag = "v" + tag

    retry_ref = None
    if args.retry_failed_tag:
        if args.no_push or args.skip_tests:
            raise RuntimeError("Retry erfordert den vollständigen Release mit Tests.")
        retry_ref = failed_tag_ref(tag, args.retry_failed_tag)
    elif not args.no_push and not args.dry_run:
        if git("tag", "--list", tag, capture=True) or git("ls-remote", "--tags", "origin", f"refs/tags/{tag}", capture=True):
            raise RuntimeError("Tag existiert bereits; kein Build/Commit/Push gestartet.")
    notes = build_release_notes(pending_text, plugins, tag, selected)
    validate_release_text_encoding(
        notes,
        "generierte Release Notes",
    )

    if args.dry_run:
        print(f"[DRY-RUN] Release {tag}; keine Dateien werden veraendert.")
        print(f"[DRY-RUN] GitHub-Titel: {notes.splitlines()[0][2:]}")
        print("[DRY-RUN] GitHub-Beschreibung (generiert):")
        print(notes)
        print("[DRY-RUN] Freigegebene Commit-Dateien:")
        for path in selected_before_build:
            print(f"  - {path}")
        if not selected_before_build:
            print("  (keine offenen Aenderungen)")
        print("[DRY-RUN] Quellen und Build-Voraussetzungen werden geprüft.")
        # Ein Dry-Run darf weder Pakete voraussetzen noch welche erzeugen.
        # Vorhandene Pakete werden optional geprüft; fehlende werden nur gemeldet.
        import build_plugins as build
        candidates = [selected] if selected else [p for p in plugins if p.publishable]
        for plugin in candidates:
            source = (AI_NODE_PLUGINS_DIR if plugin.group == "AI-Node" else PLUGINS_DIR) / plugin.key
            manifest_path = source / "plugin.json"
            if not manifest_path.is_file():
                raise RuntimeError(f"Plugin-Quelle fehlt: {manifest_path}")
            manifest = build.read_manifest(source)
            if str(manifest.get("version")) != plugin.version:
                raise RuntimeError(f"Plugin-Version abweichend: {plugin.key}")
            if plugin.group == "AI-Node":
                build._validate_ai_node_package_source(source)
            artifact = ROOT / "release" / plugin.artifact
            checksum = artifact.with_suffix(artifact.suffix + ".sha256")
            if artifact.is_file() and checksum.is_file():
                print(f"[DRY-RUN] Vorhandenes Paket: {artifact.name} (wird beim Release neu gebaut oder übernommen)")
            else:
                print(f"[DRY-RUN] Paket fehlt lokal: {artifact.name} (wird beim Release gebaut bzw. übernommen)")
        version, nulltest_source = build.select_plugin_nulltest_source()
        if not (build.NULLTEST_SOURCE / "README.md").is_file():
            raise RuntimeError("Nulltest-README fehlt.")
        nulltest_name = "MediaHub_Plugin_Nulltest_v" + ".".join(map(str, version)) + ".zip"
        nulltest_zip = ROOT / "release" / nulltest_name
        nulltest_sha = ROOT / "release" / (nulltest_name + ".sha256")
        if nulltest_zip.is_file() and nulltest_sha.is_file():
            verify_plugin_nulltest_release_asset()
            print(f"[DRY-RUN] Nulltest-Paket vorhanden und geprüft: {nulltest_name}")
        else:
            print(f"[DRY-RUN] Nulltest-Quelle vorhanden: {nulltest_source.name}; Paket wird beim echten Release gebaut.")
        print("[DRY-RUN] Quellenprüfung OK; kein Build und keine vollständige Release-Abnahme.")
        print("[DRY-RUN] Kein Cleanup, Commit, Tag, Push oder Release.")
        return 0

    # Explicit approval BEFORE any file writes, builds, commits or pushes.
    print("\nVorgesehene Release-Dateien vor dem Build:")
    for path in selected_before_build:
        print(f"  - {path}")
    if not args.yes:
        answer = input(
            f"Release {tag} (Dateien schreiben, Build, Commit"
            + (", Push und Tag" if not args.no_push else ", ohne Push/Tag")
            + ") "
            "jetzt starten? Zum Bestaetigen RELEASE eingeben: "
        )
        if answer.strip() != "RELEASE":
            raise RuntimeError("Release-Vorbereitung wurde nicht bestaetigt.")

    build_selector = selected.key if selected else None
    if selected and selected.group == "AI-Node" and any(
        p.group == "MediaHub" and p.key == selected.key for p in plugins
    ):
        build_selector = "ai:" + selected.key
    plan = {"tag": tag, "mode": "single" if selected else "all",
            "plugin": build_selector,
            "plugin_id": selected.plugin_id if selected else None,
            "package": selected.artifact if selected else None}
    (ROOT / "RELEASE_PLAN.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    PENDING.write_text(notes, encoding="utf-8")
    RELEASE_NOTES.write_text(notes, encoding="utf-8")
    README.write_text(build_readme(notes, plugins, tag), encoding="utf-8")

    print(f"Release: {tag}")
    for plugin in plugins:
        state = "veröffentlicht" if plugin.publishable else "Platzhalter"
        print(f"  - [{plugin.group}] {plugin.name} v{plugin.version} "f"[{state}] -> {plugin.artifact}")

    run(sys.executable, "validate_plugins.py")

    # Kataloge und Release-Artefakte vor den Tests aus den aktuellen
    # Plugin-Manifesten neu erzeugen. Dadurch prüfen die Katalogtests
    # immer die Versionen des aktuellen Release-Stands.
    if selected:
        # Kein --clean: parallele lokale Artefakte nicht löschen.
        run(sys.executable, "build_plugins.py", build_selector)
    else:
        run(sys.executable, "build_plugins.py", "all", "--clean")
    build_plugin_nulltest_release_asset()

    if not args.skip_tests:
        run(sys.executable, "-m", "pytest", "-q")
        run(sys.executable, "-m", "compileall", str(PLUGINS_DIR))
        if AI_NODE_PLUGINS_DIR.exists():
            run(
                sys.executable,
                "-m",
                "compileall",
                str(AI_NODE_PLUGINS_DIR),
            )

    verify_document_versions(
        RELEASE_NOTES.read_text(encoding="utf-8"),
        plugins,
        "RELEASE_NOTES.md",
    )
    verify_document_versions(
        README.read_text(encoding="utf-8"),
        plugins,
        "README.md",
    )
    verify_catalog(plugins)
    verify_ai_catalog(plugins)
    if selected:
        verify_selected_artifact(selected)
    else:
        verify_artifacts(plugins)
    verify_plugin_nulltest_release_asset()
    voice_release_gate.check_catalogs(ROOT)
    for plugin in ([selected] if selected else plugins):
        voice_release_gate.check_package(RELEASE_DIR / plugin.artifact)

    # Include generated notes/catalogs/build-script changes only if Git reports
    # them as changed; never stage an entire directory.
    selected_after_build = planned_release_paths(args.release_path)
    print("\nTatsaechliche Release-Commit-Dateien nach dem Build:")
    for path in selected_after_build:
        print(f"  - {path}")
    commit_release_changes(tag, selected_after_build)
    ensure_clean_before_publish()

    if args.no_push:
        print("Lokaler Release-Lauf abgeschlossen (--no-push).")
        return 0

    # Approval was obtained before any mutating step above.
    if retry_ref is not None:
        publish_failed_tag(tag, args.retry_failed_tag, retry_ref)
    else:
        run("git", "push", "origin", "main")
        update_tag(tag)

    head = git("rev-parse", "HEAD", capture=True)
    tagged = git("rev-list", "-n", "1", tag, capture=True)
    if head != tagged:
        raise RuntimeError(f"Tag {tag} zeigt nicht auf HEAD.")

    print(f"Release {tag} wurde erfolgreich angestoßen.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print(f"\nFEHLER: Befehl fehlgeschlagen ({exc.returncode}).", file=sys.stderr)
        raise SystemExit(exc.returncode)
    except Exception as exc:
        print(f"\nFEHLER: {exc}", file=sys.stderr)
        raise SystemExit(1)

