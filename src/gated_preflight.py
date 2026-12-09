"""Bounded, metadata-only HF access checks for gated model sets.

Usage: gated_preflight.py <klein3|ideogram46>

Exit 0: access confirmed. Exit 3: the token is missing, malformed, invalid,
or lacks access to the gated files (the customer must fix HF_TOKEN or accept
the licence). Exit 1: anything else (network, HF outage, old ComfyUI).
Never log tokens or remote error bodies.
"""
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

SPECS = {
    "klein3": {
        "label": "Klein 3",
        "flag": "DOWNLOAD_KLEIN3",
        "repo": "https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy",
        "support_file": "comfy/ldm/flux3/model.py",
        "support_text": None,
        "old_comfy": "Installed ComfyUI lacks FLUX.3 support. Redeploy with the updated Qwen image (ComfyUI v0.42.1) and use COMFYUI_VERSION=approved.",
    },
    "ideogram46": {
        "label": "Ideogram 4.6",
        "flag": "download_ideogram46",
        "repo": "https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy",
        "support_file": "comfy_extras/nodes_ideogram4.py",
        "support_text": 'node_id="Ideogram46MagicPrompt"',
        "old_comfy": "Installed ComfyUI lacks Ideogram 4.6 support. Redeploy with the updated Qwen image (ComfyUI v0.48.0) and use COMFYUI_VERSION=approved.",
    },
}


class AccessError(str):
    """A failure the customer fixes with HF_TOKEN or by accepting the licence."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check(root, env, opener=None, spec="klein3"):
    cfg = SPECS[spec]
    token = (env.get("HF_TOKEN") or "").strip()
    if not token:
        return AccessError("HF_TOKEN is missing. Set an explicit Hugging Face read token.")
    if any(c.isspace() or ord(c) < 32 or ord(c) > 126 for c in token):
        return AccessError("HF_TOKEN is malformed. Replace it with a valid Hugging Face read token.")
    opener = opener or urllib.request.build_opener(NoRedirect())
    headers = {"Authorization": "Bearer " + token}
    template = json.loads((root / "template.json").read_text())
    registry = json.loads((root / "src/models_registry.json").read_text())
    # All weights are explicit so access checks and provisioning use the same set.
    models = template["flags"][cfg["flag"]]["extra_models"]
    probes = [("HF_TOKEN", "https://huggingface.co/api/whoami-v2", "GET")]
    probes += [(name, registry[name]["url"], "HEAD") for name in models]
    for name, url, method in probes:
        try:
            with opener.open(urllib.request.Request(url, headers=headers, method=method), timeout=10) as response:
                if method == "GET":
                    identity = json.load(response)
                    if not isinstance(identity, dict) or not identity.get("name"):
                        return "HF_TOKEN validity could not be confirmed (unexpected identity response)."
        except urllib.error.HTTPError as exc:
            # HF resolve HEAD redirects to signed storage only after checking access.
            # Do not follow it or forward our Authorization header to another host.
            if method == "HEAD" and exc.code in (302, 303, 307, 308):
                continue
            if exc.code == 401:
                if name == "HF_TOKEN":
                    return AccessError("HF_TOKEN is invalid or expired (HTTP 401). Replace the token.")
                return AccessError(f"Access denied for {name} (HTTP 401). Check token permissions and model access.")
            if exc.code == 403:
                return AccessError(f"Access denied for {name} (HTTP 403). Accept the model license and enable gated-repository read access on your token.")
            return f"Could not verify {name} (HTTP {exc.code}); retry after checking Hugging Face availability and file access."
        except (OSError, ValueError, urllib.error.URLError):
            return f"Could not verify {name}: network/TLS timeout or invalid Hugging Face response. Retry on the next boot."
    support = Path(env.get("COMFYUI_DIR", "/ComfyUI")) / cfg["support_file"]
    if not support.is_file() or (cfg["support_text"] and cfg["support_text"] not in support.read_text(errors="replace")):
        return cfg["old_comfy"]
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    spec = argv[0] if argv else "klein3"
    cfg = SPECS.get(spec)
    if cfg is None:
        print(f"ERROR: unknown gated model set {spec!r}; expected one of {', '.join(SPECS)}.")
        return 1
    try:
        error = check(Path(__file__).resolve().parents[1], os.environ, spec=spec)
    except Exception:
        # Fail closed for this model, but never leak credentials via a traceback.
        error = f"{cfg['label']} preflight failed unexpectedly; check template configuration and retry."
    if error:
        print(f"ERROR [{cfg['label']}]: {error}")
        print(f"[{cfg['label']}] Model access: {cfg['repo']}")
        return 3 if isinstance(error, AccessError) else 1
    print(f"[{cfg['label']}] HF_TOKEN is valid and access to all model files is confirmed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
