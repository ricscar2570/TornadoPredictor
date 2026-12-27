"""Cross-runner identity check for the locked scientific stack."""
import json
from pathlib import Path
from geo.registry import read

root = Path(".local/registry")
version = json.loads((root/"active.json").read_text())["active"]
package = read(root, version)
assert version == Path("evidence/version.txt").read_text().strip(), package["model"]
assert package["scores"] == json.loads(Path("evidence/scores.json").read_text())
print("VERSION PASS", version)
