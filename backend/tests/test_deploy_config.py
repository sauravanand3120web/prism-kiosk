"""The two production images must agree with each other and with the code (ADR-0034).

`Dockerfile` (VPS) and `Dockerfile.vercel` (public demo) are separate files because the platforms
differ, but the parts below break *silently* when they drift: an image that bakes a different model
than the registry loads will, with HF_HUB_OFFLINE=1, fail every cold start; a body cap above the
platform's would surface as an opaque platform 413 instead of the app's own message.
"""
import pathlib
import re

from modelhub import describe

ROOT = pathlib.Path(__file__).resolve().parents[1]
VPS = (ROOT / "Dockerfile").read_text(encoding="utf-8")
VERCEL = (ROOT / "Dockerfile.vercel").read_text(encoding="utf-8")
VERCEL_BODY_LIMIT = 4_500_000      # Vercel Functions request-body cap (bytes, taking "4.5 MB" at its smallest)


def _env(dockerfile: str, key: str) -> str:
    m = re.search(rf"\b{key}=(\S+)", dockerfile)
    assert m, f"{key} not set"
    return m.group(1).strip('"')


def test_both_images_install_the_audited_lock_with_cpu_torch():
    for df in (VPS, VERCEL):
        assert "-r requirements.lock" in df
        assert "download.pytorch.org/whl/cpu" in df


def test_both_images_bake_the_model_the_registry_loads():
    name = describe("bi-encoder").name
    for df in (VPS, VERCEL):
        assert f'"{name}"' in df or f"'{name}'" in df, f"image does not bake {name}"
        # Offline must come after the bake, or the bake itself cannot download.
        assert df.index(name) < df.index("ENV HF_HUB_OFFLINE=1")


def test_vercel_image_listens_on_port_env():
    assert "${PORT" in VERCEL


def test_vercel_upload_caps_sit_under_the_platform_body_limit():
    file_cap = int(_env(VERCEL, "PRISM_MAX_FILE_BYTES"))
    request_cap = int(_env(VERCEL, "PRISM_MAX_REQUEST_BYTES"))
    assert file_cap <= request_cap
    # Leave room for multipart framing and the form fields.
    assert request_cap + 64 * 1024 <= VERCEL_BODY_LIMIT


def test_vercel_wait_budget_fits_inside_the_function_duration():
    assert 0 < float(_env(VERCEL, "PRISM_MAX_WAIT_SECONDS")) <= 270   # Hobby max duration is 300 s
