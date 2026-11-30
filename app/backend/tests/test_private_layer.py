"""The private layer seam: an instance owner's own folder (LAYER_PATH) whose
modules/, brand/ and ai/family.md are picked up next to core. A plain install
(no layer) must behave exactly as before — see test_no_layer_*.
"""

import json
import sys

import pytest

import module_packages
import module_registry
from config import settings
from services import layer_service, mod_store_service


def _manifest_src(module_id: str) -> str:
    return f"""
from module_registry import ModuleManifest

def _get_router():
    from module_packages.{module_id}.backend.router import router
    return router

MODULE = ModuleManifest(
    id="{module_id}",
    display_name="Layer Test",
    description="A fake private-layer module.",
    icon="L",
    version="0.0.1",
    router_prefix="/api/v1/{module_id}",
    router_tags=["{module_id}"],
    get_router=_get_router,
)
"""


@pytest.fixture()
def layer(tmp_path, monkeypatch):
    """A tmp layer folder wired in the way module_packages/__init__.py does it
    at import time (append <layer>/modules to the package __path__)."""
    root = tmp_path / "layer"
    (root / "modules").mkdir(parents=True)
    monkeypatch.setattr(settings, "layer_path", str(root))
    monkeypatch.setattr(
        module_packages, "__path__", list(module_packages.__path__) + [str(root / "modules")]
    )
    layer_service._notes_cache.clear()
    created: list[str] = []

    def add_module(module_id: str, manifest_src: str | None = None):
        pkg = root / "modules" / module_id
        (pkg / "backend").mkdir(parents=True)
        (pkg / "__init__.py").write_text("")
        (pkg / "manifest.py").write_text(manifest_src or _manifest_src(module_id))
        (pkg / "backend" / "__init__.py").write_text("")
        (pkg / "backend" / "router.py").write_text(
            "from fastapi import APIRouter\nrouter = APIRouter()\n"
            "@router.get('/ping')\ndef ping():\n    return {'ok': True}\n"
        )
        created.append(module_id)
        return pkg

    yield root, add_module

    for module_id in created:
        for name in list(sys.modules):
            if name == f"module_packages.{module_id}" or name.startswith(
                f"module_packages.{module_id}."
            ):
                del sys.modules[name]


def test_layer_module_is_discovered_and_imports_like_core(layer):
    _root, add_module = layer
    add_module("l_family")
    manifests, errors = module_registry.discover_manifests()
    assert "l_family" in manifests
    assert not any(k.startswith("layer:") for k in errors)
    assert module_registry.module_source("l_family") == "layer"
    assert module_registry.module_source("chat") == "core"
    router = manifests["l_family"].get_router()
    assert any(r.path == "/ping" for r in router.routes)


def test_layer_module_with_a_core_id_is_refused(layer):
    _root, add_module = layer
    add_module("chat")  # same id as a core module
    manifests, errors = module_registry.discover_manifests()
    assert "layer:chat" in errors
    # The core module is untouched.
    assert manifests["chat"].display_name != "Layer Test"


def test_layer_module_without_catalog_entry_is_listed_in_mod_store(layer, brain):
    _root, add_module = layer
    add_module("l_store")
    entry = next(e for e in mod_store_service.get_catalog() if e["id"] == "l_store")
    assert entry["status"] == "available"
    assert entry["name"] == "Layer Test"
    assert entry["source"] == "layer"
    assert entry["installed"] is False


def test_family_notes_are_read_and_capped(layer):
    root, _ = layer
    (root / "ai").mkdir()
    (root / "ai" / "family.md").write_text("We are the Testers. Bedtime is 8.")
    assert layer_service.family_notes() == "We are the Testers. Bedtime is 8."

    (root / "ai" / "family.md").write_text("x" * (layer_service.FAMILY_NOTES_MAX_BYTES + 50))
    notes = layer_service.family_notes()
    assert notes.endswith("(Family notes truncated: the file is over 20 KB.)")
    assert len(notes) < layer_service.FAMILY_NOTES_MAX_BYTES + 100


def test_family_notes_go_first_in_the_chat_context(layer, brain, monkeypatch):
    root, _ = layer
    (root / "ai").mkdir()
    (root / "ai" / "family.md").write_text("Family rule: no phones at dinner.")
    from module_packages.chat.backend import router as chat_router

    ctx = chat_router._build_context("Test User")
    assert ctx.startswith("# Family Notes")
    assert "no phones at dinner" in ctx
    assert "<brain_data>" in ctx.split("---")[0]


def test_brand_and_layer_config(layer):
    root, _ = layer
    assert layer_service.brand() == layer_service.DEFAULT_BRAND
    (root / "brand").mkdir()
    (root / "brand" / "brand.json").write_text(
        json.dumps({"name": "Test Home", "shortName": "Test", "accentHex": "#336699", "extra": 1})
    )
    brand = layer_service.brand()
    assert brand["name"] == "Test Home"
    assert brand["shortName"] == "Test"
    assert brand["accentHex"] == "#336699"
    assert brand["description"] == layer_service.DEFAULT_BRAND["description"]
    assert "extra" not in brand

    (root / "layer.json").write_text(json.dumps({"review_users": ["Test User"]}))
    assert layer_service.layer_config() == {"review_users": ["Test User"]}
    (root / "layer.json").write_text("not json")
    assert layer_service.layer_config() == {}


def test_pwa_manifest_uses_the_layer_brand(layer):
    root, _ = layer
    (root / "brand").mkdir()
    (root / "brand" / "brand.json").write_text(
        json.dumps({"name": "Test Home", "accentHex": "#336699"})
    )
    from routers import pwa

    resp = pwa.get_manifest(current_user={"accent_color": None})
    data = json.loads(resp.body)
    assert data["name"] == "Test Home"
    assert data["theme_color"] == "#336699"


def test_layer_icon_is_served_as_is(layer):
    root, _ = layer
    (root / "brand" / "public").mkdir(parents=True)
    (root / "brand" / "public" / "icon-192.png").write_bytes(b"\x89PNGlayer")
    from routers import pwa

    resp = pwa.get_icon(192, accent="#ff0000")
    assert resp.body == b"\x89PNGlayer"


def test_no_layer_means_no_change(monkeypatch):
    monkeypatch.setattr(settings, "layer_path", "")
    layer_service._notes_cache.clear()
    assert layer_service.layer_root() is None
    assert layer_service.family_notes() == ""
    assert layer_service.layer_config() == {}
    assert layer_service.brand() == layer_service.DEFAULT_BRAND
    assert layer_service.brand_icon("icon-192.png") is None
    manifests, errors = module_registry.discover_manifests()
    assert all(module_registry.module_source(m) == "core" for m in manifests)
    assert not any(k.startswith("layer:") for k in errors)


def test_layer_can_limit_a_module_to_named_people(layer, brain):
    root, _ = layer
    from services import features_service

    (root / "layer.json").write_text(json.dumps({"module_users": {"tasks": ["Owner"]}}))
    assert "tasks" not in features_service.get_effective_disabled("member", [], user_name="Owner")
    assert "tasks" in features_service.get_effective_disabled("member", [], user_name="Kid")
    # No name given: fail closed.
    assert "tasks" in features_service.get_effective_disabled("member", [])
