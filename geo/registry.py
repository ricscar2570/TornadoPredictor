"""Single-writer local registry. Content addressing detects accidental corruption."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

import numpy as np
from .model import passes, predict, FEATURES


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def fingerprint(value):
    return hashlib.sha256(encode(value)).hexdigest()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def read(root, version):
    if not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("invalid version")
    package = json.loads((root/(version+".json")).read_bytes())
    if fingerprint(package) != version:
        raise ValueError("corrupt package")
    return package


def activate(root, version):
    package = read(root, version)
    if not passes(package["scores"]):
        raise ValueError("holdout gate failed")
    predict(package["model"], np.zeros((1, len(FEATURES))))
    pointer = root/"active.json"
    old = json.loads(pointer.read_bytes())["active"] if pointer.exists() else None
    if old != version:
        atomic(pointer, encode({"active": version, "previous": old}))


def rollback(root):
    previous = json.loads((root/"active.json").read_bytes())["previous"]
    if not previous:
        raise ValueError("no prior version")
    activate(root, previous)


def publish(root, package):
    root.mkdir(exist_ok=True, parents=True)
    version = fingerprint(package)
    path = root/(version+".json")
    if not path.exists():
        atomic(path, encode(package))
    activate(root, version)
    return version
