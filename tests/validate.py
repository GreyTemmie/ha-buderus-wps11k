"""Verify repository structure, metadata and local documentation links."""

import json
import re
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]
component = root / "custom_components" / "buderus_wps"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


assert [p for p in component.parent.iterdir() if (p / "manifest.json").exists()] == [component]
manifest = load_json(component / "manifest.json")
assert manifest["domain"] == component.name
assert manifest["name"] == load_json(root / "hacs.json")["name"]
assert manifest["config_flow"] is True
assert manifest["version"] in (root / "CHANGELOG.md").read_text(encoding="utf-8")
assert (component / "brand/icon.png").is_file()
assert (component / "wps11k.bin").stat().st_size == 54590
strings = load_json(component / "strings.json")
assert strings == load_json(component / "translations/en.json")
services = yaml.safe_load((component / "services.yaml").read_text(encoding="utf-8"))
assert set(services) == set(strings["services"]) == {"list_parameters", "read_parameter"}
for name, service in services.items():
    assert set(service["fields"]) == set(strings["services"][name]["fields"])
for doc in root.rglob("*.md"):
    for url in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
        if not url.startswith(("https://", "#")):
            assert (doc.parent / url.partition("#")[0]).exists(), (doc, url)
# Keep the two installation examples and the displayed integration version aligned.
version = manifest["version"]
assert f"WPS11K Control {version}" in (component / "entity.py").read_text(encoding="utf-8")
guide = (root / "docs/dashboard.md").read_text(encoding="utf-8")
assert f"/local/wps11k-card.js?v={version}" in guide
card, dashboard = [yaml.safe_load(block) for block in re.findall(r"```yaml\n(.*?)```", guide, re.S)]
assert dashboard["views"][0]["cards"] == [card]
assert card["type"] == "custom:wps11k-card"
assert card["room"] != card["boost"]
assert all(card[key].startswith("number.") for key in ("room", "boost"))
print("Repository validation passed")
