#!/usr/bin/env python3
"""Self-check: a provisioned pod must be internally consistent, per flag
combination and per precision profile.

Drives the shared runtime's provisioner (comfyui-runtime/src/provisioner.py,
pinned by pins.json) against this repo's REAL template.json,
models_registry.json and workflows/. Unlike minimax (one swap group, one
quant), qwen carries THREE independent swap groups on three independent envs
(QWEN_IMAGE_PRECISION driving DOWNLOAD_QWEN_IMAGE + DOWNLOAD_QWEN_IMAGE_EDIT,
BOOGU_PRECISION driving download_boogu only), so the highest-risk gate here
is that each group's rewrite stays scoped to its own flags and never leaks
into the other's workflows (spec section 4, hazard 1: the fp8 registry
entries are reachable ONLY through the swap, so a manifest built from raw
workflow text would silently never download them).

For every case, the workflows copied to the user's ComfyUI must declare
exactly the model files the download manifest pulled: in the loader widgets
AND in each node's `properties.models`, which is what the ComfyUI frontend's
"Missing Models" dialog reads. A mismatch there tells the customer a file is
missing and offers to download it to their own PC.

This is also the ONLY gate on template.json's `extra_models` key (krea2's
three unreferenced files plus the shared VAE Utils model): the runtime
validator ignores the key and the provisioner only prints an error line at
boot, so a typo there is invisible everywhere else. It is also the gate that
DOWNLOAD_HMFEMME, retired via deprecated_flags, truly enables and queues
nothing.

Run: python3 tools/test_provisioner.py
Stdlib only, no pytest. Needs template.json + pins.json in the repo root.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_models import runtime_dir  # noqa: E402

# (env value or None for unset) -> expected outcome. Replicates the
# provisioner's resolve rule: exact profile name, else lowercased, else warn
# and fall back to the group's default.
CASES = [None, "bf16", "fp8", "FP8", "not-a-precision"]

PLACEHOLDER = "Your_Character_LoRA_Here.safetensors"

EXPECTED_WORKFLOW_COUNTS = {
    "DOWNLOAD_QWEN_IMAGE": 4,
    "DOWNLOAD_QWEN_IMAGE_EDIT": 3,
    "download_qwen_21": 2,
    "DOWNLOAD_Z_IMAGE": 3,
    "download_boogu": 3,
    "download_krea2": 2,
    "DOWNLOAD_KLEIN3": 2,
    "DOWNLOAD_MOSS": 1,
    "DOWNLOAD_MING": 2,
}
MING_MODELS = {
    "ming_image_0.2_design_int8_convrot.safetensors",
    "ming_image_0.2_ling_mini_2.0_int8_convrot.safetensors",
    "ming_image_vae_bf16.safetensors",
    "qwen3.8_27b_w4a8.safetensors",
}
KLEIN3_MODELS = {
    "flux3-image-klein-int8-convrot.safetensors",
    "qwen3vl_4b_int8_convrot.safetensors",
    "qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors",
    "flux2-vae.safetensors",
}
MOSS_EXTRA_MODELS = {
    "flux2-vae.safetensors",
    "opd-priming-8-steps-dmd-lora_cfg-static_46000.safetensors",
}
MOSS_PROFILES = {
    "int8": {
        "sft": "moss_image_sft_int8_convrot.safetensors",
        "text_encoder": "qwen3.5_9b_int8_convrot.safetensors",
    },
    "bf16": {
        "sft": "moss_image_sft_bf16.safetensors",
        "text_encoder": "qwen3.5_9b_bf16.safetensors",
    },
}
MOSS_REPO = "https://huggingface.co/Comfy-Org/MOSS-Image/resolve/main/"
MOSS_URLS = {
    "flux2-vae.safetensors": (
        "https://huggingface.co/Comfy-Org/Ideogram-4/resolve/main/vae/flux2-vae.safetensors"
    ),
    "opd-priming-8-steps-dmd-lora_cfg-static_46000.safetensors": (
        "https://huggingface.co/lodestones/Kromoss/resolve/af18c55dfbe40471e141ec2558f703c7156a7d4a/"
        "experimental/checkpoints/opd-priming-8-steps-dmd-lora_cfg-static_46000.safetensors"
    ),
    **{p["sft"]: f"{MOSS_REPO}diffusion_models/{p['sft']}" for p in MOSS_PROFILES.values()},
    **{p["text_encoder"]: f"{MOSS_REPO}text_encoders/{p['text_encoder']}"
       for p in MOSS_PROFILES.values()},
}


def moss_destinations(profile: str) -> set:
    files = MOSS_PROFILES[profile]
    return {
        f"diffusion_models/{files['sft']}",
        f"text_encoders/{files['text_encoder']}",
        "vae/flux2-vae.safetensors",
        "loras/opd-priming-8-steps-dmd-lora_cfg-static_46000.safetensors",
    }


KREA2_EXTRA_MODELS = [
    "krea2_raw_bf16.safetensors",
    "krea2_turbo_lora_rank_64_bf16.safetensors",
    "krea2_identity_edit_v1_2_r128.safetensors",
]
VAE_UTILS_MODEL = "Wan2.1_VAE_upscale2x_imageonly_real_v1.safetensors"
VAE_UTILS_REPO = "https://github.com/spacepxl/ComfyUI-VAE-Utils.git"
QWEN_REFPACK_REPO = "https://github.com/Hearmeman24/ComfyUI-QwenImageRefPack.git"
QWEN_21_MODELS = {
    "qwen_image_2.1_int8_convrot.safetensors",
    "qwen3vl_8b_int8_convrot.safetensors",
    "qwen_image_2.1_vae_bf16.safetensors",
}
QWEN_21_WORKFLOWS = {
    "qwen_image_2.1_reference_workflow.json",
    "qwen_image_2.1_workflow.json",
}


def load_json(path: Path, hint: str) -> dict:
    try:
        return json.loads(path.read_text())
    except OSError as e:
        raise SystemExit(f"FATAL: cannot read {path.name} ({hint}): {e}")
    except ValueError as e:
        raise SystemExit(f"FATAL: {path.name} is not valid JSON: {e}")


def expected_profile(group: dict, raw) -> str:
    if raw is None:
        return group["default"]
    if raw in group["profiles"]:
        return raw
    low = raw.strip().lower()
    if low in group["profiles"]:
        return low
    return group["default"]


def declared(workflow_dir: Path, managed: set, registry: dict) -> set:
    """Every managed (swap-group-controlled) basename the copied workflows
    claim to load, from widgets and properties.models, top level and
    subgraphs."""
    names = set()
    for wf in workflow_dir.rglob("*.json"):
        doc = json.loads(wf.read_text())
        groups = [doc.get("nodes", [])] + [
            sg.get("nodes", [])
            for sg in doc.get("definitions", {}).get("subgraphs", [])
        ]
        for group in groups:
            for n in group:
                for v in n.get("widgets_values") or []:
                    if isinstance(v, str) and v in managed:
                        names.add(v)
                for m in (n.get("properties") or {}).get("models") or []:
                    if m.get("name") in managed:
                        names.add(m["name"])
                        assert m.get("url") == registry[m["name"]]["url"], (
                            f"{wf.name}: {m['name']} declares url "
                            f"{m.get('url')}, registry says "
                            f"{registry[m['name']]['url']}"
                        )
    return names


def run_provisioner(template_path: Path, registry_path: Path, env: dict,
                     dst: Path, manifest: Path, models_root: Path):
    proc = subprocess.run(
        [sys.executable, str(PROVISIONER),
         "--template", str(template_path),
         "--registry", str(registry_path),
         "--workflows-src", str(REPO / "workflows"),
         "--workflows-dst", str(dst),
         "--models-root", str(models_root),
         "--manifest", str(manifest)],
        env=env, capture_output=True, text=True,
    )
    return proc


def base_env(**overrides) -> dict:
    env = dict(os.environ)
    env.pop("influencer_maxxing", None)
    for f in EXPECTED_WORKFLOW_COUNTS:
        env.pop(f, None)
    env.pop("QWEN_IMAGE_PRECISION", None)
    env.pop("BOOGU_PRECISION", None)
    env.pop("MOSS_PRECISION", None)
    env.pop("DOWNLOAD_HMFEMME", None)
    env.update(overrides)
    return env


def main() -> int:
    global PROVISIONER
    template = load_json(REPO / "template.json",
                         "written by the migration's config slice; this test "
                         "only goes green once the slices are integrated")
    registry = load_json(REPO / "src" / "models_registry.json", "registry")

    groups = template.get("swap_groups") or []
    assert len(groups) == 3, f"expected exactly three swap groups, got {len(groups)}"
    by_env = {g["env"]: g for g in groups}
    assert set(by_env) == {"QWEN_IMAGE_PRECISION", "BOOGU_PRECISION", "MOSS_PRECISION"}, by_env
    qwen_group = by_env["QWEN_IMAGE_PRECISION"]
    boogu_group = by_env["BOOGU_PRECISION"]
    assert set(qwen_group["flags"]) == {"DOWNLOAD_QWEN_IMAGE"}, qwen_group
    assert boogu_group["flags"] == ["download_boogu"], boogu_group
    moss_group = by_env["MOSS_PRECISION"]
    assert moss_group["flags"] == ["DOWNLOAD_MOSS"], moss_group
    assert moss_group["profiles"] == MOSS_PROFILES, moss_group
    for g in groups:
        assert g["default"] == ("int8" if g is moss_group else "bf16"), g

    all_managed = {f for g in groups for p in g["profiles"].values() for f in p.values()}
    qwen_managed = {f for p in qwen_group["profiles"].values() for f in p.values()}
    boogu_managed = {f for p in boogu_group["profiles"].values() for f in p.values()}
    moss_managed = {f for p in moss_group["profiles"].values() for f in p.values()}
    assert len(qwen_managed | boogu_managed | moss_managed) == (
        len(qwen_managed) + len(boogu_managed) + len(moss_managed)
    ), "the swap groups must not share a filename"
    for name in all_managed:
        assert name in registry, f"swap profile file missing from registry: {name}"
    print(f"✅ three independent swap groups, {len(all_managed)} managed files total, no overlap")

    assert "DOWNLOAD_HMFEMME" in (template.get("deprecated_flags") or {}), \
        "DOWNLOAD_HMFEMME must be retired via deprecated_flags, not deleted"
    assert template["custom_nodes"]["repos"] == [VAE_UTILS_REPO, QWEN_REFPACK_REPO], (
        "VAE Utils and the Qwen Image reference manager must be cloned at boot"
    )
    assert set(template["flags"]["download_qwen_21"].get("extra_models") or []) == {VAE_UTILS_MODEL}
    assert QWEN_21_MODELS <= set(registry), "Qwen Image 2.1 files must be in the registry"
    qwen_21_dir = REPO / "workflows" / "Qwen Image 2.1"
    assert {p.name for p in qwen_21_dir.glob("*.json")} == QWEN_21_WORKFLOWS, (
        "Qwen Image 2.1 must ship only the approved base and reference workflows"
    )
    reference_doc = load_json(
        qwen_21_dir / "qwen_image_2.1_reference_workflow.json",
        "Qwen Image 2.1 reference workflow",
    )
    assert any(
        node.get("type") == "QwenImageReferencePack"
        for node in reference_doc.get("nodes", [])
    ), "the Qwen Image 2.1 reference workflow must use the reference manager"
    assert registry[VAE_UTILS_MODEL] == {
        "url": (
            "https://huggingface.co/spacepxl/Wan2.1-VAE-upscale2x/resolve/main/"
            "Wan2.1_VAE_upscale2x_imageonly_real_v1.safetensors"
        ),
        "subdir": "vae",
    }, "VAE Utils model must land in ComfyUI's native models/vae directory"
    for flag, count in EXPECTED_WORKFLOW_COUNTS.items():
        assert flag in template["flags"], f"missing flag: {flag}"
        # Flags carry "folders" since the per-model regrouping; the invariant
        # worth holding is still the WORKFLOW count, so count the files under
        # them rather than the folders (every flag has exactly one folder, so
        # comparing folder counts would assert 4 == 1).
        shipped = [w for d in template["flags"][flag]["folders"]
                   for w in (REPO / "workflows" / d).rglob("*.json")]
        assert len(shipped) == count, (
            f"{flag}: expected {count} workflows, got {len(shipped)} "
            f"under {template['flags'][flag]['folders']}"
        )
        extras = set(template["flags"][flag].get("extra_models") or [])
        expected_extras = {VAE_UTILS_MODEL}
        if flag == "DOWNLOAD_KLEIN3":
            expected_extras = KLEIN3_MODELS
        if flag == "DOWNLOAD_MING":
            expected_extras = MING_MODELS
        if flag == "DOWNLOAD_MOSS":
            expected_extras = MOSS_EXTRA_MODELS
            assert template["flags"][flag]["folders"] == ["MOSS Image"]
            for dest in moss_destinations("int8") | moss_destinations("bf16"):
                subdir, name = dest.rsplit("/", 1)
                assert registry[name]["url"] == MOSS_URLS[name], name
                assert registry[name]["subdir"] == subdir, name
            moss_graph = load_json(
                REPO / "workflows" / "MOSS Image" / "MOSS_Image_Workflow.json",
                "MOSS Image workflow",
            )
            exts = (".safetensors", ".bin", ".onnx", ".pth", ".pt", ".ckpt", ".gguf")
            referenced = set()
            for node in moss_graph.get("nodes") or []:
                if node["type"] not in ("MarkdownNote", "Power Lora Loader (rgthree)"):
                    assert node.get("properties", {}).get("cnr_id") == "comfy-core", node.get("type")
                for value in node.get("widgets_values") or []:
                    if isinstance(value, str) and value.lower().endswith(exts):
                        referenced.add(Path(value).name)
            assert referenced == MOSS_EXTRA_MODELS | set(MOSS_PROFILES["int8"].values()), sorted(referenced)
            assert any(node.get("type") == "ComfySwitchNode" for node in moss_graph["nodes"])
            serialized = json.dumps(moss_graph).lower()
            assert "lazyswitchkj" not in serialized and "kjnodes" not in serialized
        if flag == "download_krea2":
            expected_extras.update(KREA2_EXTRA_MODELS)
        assert extras == expected_extras, (
            f"{flag}: expected extra_models {sorted(expected_extras)}, got {sorted(extras)}"
        )
    print(f"✅ flag map matches expected shape "
          f"({sum(EXPECTED_WORKFLOW_COUNTS.values())} workflows across "
          f"{len(EXPECTED_WORKFLOW_COUNTS)} workflow flags, 1 shared utility model, "
          "1 deprecated)")

    runtime = runtime_dir()
    PROVISIONER = runtime / "src" / "provisioner.py"
    assert PROVISIONER.is_file(), f"no provisioner at {PROVISIONER}"

    manifests: dict = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        # --- Precision profiles: QWEN_IMAGE_PRECISION, boogu off ---
        for raw in CASES:
            key = expected_profile(qwen_group, raw)
            label = "unset" if raw is None else raw
            slug = re.sub(r"[^A-Za-z0-9]", "_", f"qwen-{label}")
            dst = tmp / f"wf-{slug}"
            manifest = tmp / f"manifest-{slug}.tsv"
            env = base_env(DOWNLOAD_QWEN_IMAGE="true", DOWNLOAD_QWEN_IMAGE_EDIT="true")
            if raw is not None:
                env["QWEN_IMAGE_PRECISION"] = raw
            proc = run_provisioner(REPO / "template.json", REPO / "src" / "models_registry.json",
                                   env, dst, manifest, tmp / f"models-{slug}")
            assert proc.returncode == 0, (
                f"qwen/{label}: provisioner exited {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
            )
            lines = [l for l in manifest.read_text().splitlines() if l]
            downloaded = {l.split("\t")[1].rsplit("/", 1)[1] for l in lines}
            manifests[f"qwen-{label}"] = {l.split("\t", 1)[0] for l in lines}

            wanted = set(qwen_group["profiles"][key].values())
            got = declared(dst, all_managed, registry)
            assert got == wanted, (
                f"qwen/{label}: workflows declare {sorted(got)}, "
                f"selected profile {key!r} is {sorted(wanted)}"
            )
            assert wanted <= downloaded, (
                f"qwen/{label}: profile files missing from manifest: {sorted(wanted - downloaded)}"
            )
            assert PLACEHOLDER not in downloaded, (
                f"qwen/{label}: the scrubbed LoRA placeholder must never be queued for download"
            )
            if raw is not None and key != raw and key != raw.strip().lower():
                assert "warning: unknown" in proc.stdout, (
                    f"qwen/{label}: expected an unknown-precision warning, got:\n{proc.stdout}"
                )
            print(f"✅ QWEN_IMAGE_PRECISION={label} -> {key}: workflows and manifest agree on "
                  f"{len(wanted)} files, boogu untouched")

        # --- Precision profiles: BOOGU_PRECISION, independent of qwen ---
        for raw in CASES:
            key = expected_profile(boogu_group, raw)
            label = "unset" if raw is None else raw
            slug = re.sub(r"[^A-Za-z0-9]", "_", f"boogu-{label}")
            dst = tmp / f"wf-{slug}"
            manifest = tmp / f"manifest-{slug}.tsv"
            # Qwen family pinned to bf16 throughout, to prove the two groups
            # never cross-swap each other's files. DOWNLOAD_QWEN_IMAGE must be
            # ON for that to mean anything: a swap group is gated on its flags
            # (provisioner.py:142), so with qwen off there is no qwen file in
            # the manifest to cross-swap and the assertion below is vacuous.
            env = base_env(download_boogu="true", DOWNLOAD_QWEN_IMAGE="true",
                           QWEN_IMAGE_PRECISION="bf16")
            if raw is not None:
                env["BOOGU_PRECISION"] = raw
            proc = run_provisioner(REPO / "template.json", REPO / "src" / "models_registry.json",
                                   env, dst, manifest, tmp / f"models-{slug}")
            assert proc.returncode == 0, (
                f"boogu/{label}: provisioner exited {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
            )
            lines = [l for l in manifest.read_text().splitlines() if l]
            downloaded = {l.split("\t")[1].rsplit("/", 1)[1] for l in lines}
            manifests[f"boogu-{label}"] = {l.split("\t", 1)[0] for l in lines}

            wanted = set(boogu_group["profiles"][key].values())
            got = declared(dst, boogu_managed, registry)
            assert got == wanted, (
                f"boogu/{label}: workflows declare {sorted(got)}, "
                f"selected profile {key!r} is {sorted(wanted)}"
            )
            assert wanted <= downloaded, (
                f"boogu/{label}: profile files missing from manifest: {sorted(wanted - downloaded)}"
            )
            assert "qwen_image_2512_bf16.safetensors" in downloaded, (
                f"boogu/{label}: qwen family must stay bf16 regardless of BOOGU_PRECISION"
            )
            print(f"✅ BOOGU_PRECISION={label} -> {key}: workflows and manifest agree on "
                  f"{len(wanted)} files, qwen family untouched")

        assert manifests["qwen-not-a-precision"] == manifests["qwen-bf16"] == manifests["qwen-unset"], (
            "qwen: unset / bf16 / garbage must queue the same URLs"
        )
        assert manifests["boogu-not-a-precision"] == manifests["boogu-bf16"] == manifests["boogu-unset"], (
            "boogu: unset / bf16 / garbage must queue the same URLs"
        )
        print("✅ all precision profiles consistent; garbage falls back to bf16 in both groups")

        # --- Precision profiles: MOSS_PRECISION swaps the model and text encoder ---
        for raw, key in ((None, "int8"), ("int8", "int8"), ("bf16", "bf16"), ("nope", "int8")):
            dst = tmp / f"wf-moss-{raw}"
            manifest = tmp / f"manifest-moss-{raw}.tsv"
            models_root = tmp / f"models-moss-{raw}"
            env = base_env(DOWNLOAD_MOSS="true", **({"MOSS_PRECISION": raw} if raw else {}))
            proc = run_provisioner(REPO / "template.json", REPO / "src" / "models_registry.json",
                                   env, dst, manifest, models_root)
            assert proc.returncode == 0, f"moss/{raw}: exited {proc.returncode}\n{proc.stdout}"
            got = {Path(l.split("\t")[1]).relative_to(models_root).as_posix()
                   for l in manifest.read_text().splitlines() if l}
            assert got == moss_destinations(key), (raw, got)
            assert declared(dst, moss_managed, registry) == set(MOSS_PROFILES[key].values()), raw
        print("✅ MOSS_PRECISION: int8 by default, bf16 swaps the model and text encoder")

        # --- DOWNLOAD_HMFEMME: retired, must enable and queue nothing ---
        dst = tmp / "wf-hmfemme"
        manifest = tmp / "manifest-hmfemme.tsv"
        env = base_env(DOWNLOAD_QWEN_IMAGE="true", DOWNLOAD_QWEN_IMAGE_EDIT="true",
                       DOWNLOAD_HMFEMME="true")
        proc = run_provisioner(REPO / "template.json", REPO / "src" / "models_registry.json",
                               env, dst, manifest, tmp / "models-hmfemme")
        assert proc.returncode == 0, f"HMFemme case: exited {proc.returncode}\n{proc.stdout}"
        assert "RETIRED" in proc.stdout, f"expected a RETIRED announcement, got:\n{proc.stdout}"
        assert not list(dst.rglob("HMFemme*")), "DOWNLOAD_HMFEMME must copy no workflow"
        default_files = {p.name for p in (tmp / "wf-qwen_unset").rglob("*.json")}
        hmfemme_files = {p.name for p in dst.rglob("*.json")}
        assert hmfemme_files == default_files, (
            "a retired flag must not change what the live flags already copy: "
            f"{hmfemme_files.symmetric_difference(default_files)}"
        )
        print("✅ DOWNLOAD_HMFEMME=true: announced RETIRED, enables and queues nothing")

        # --- Flag combinations: workflow + manifest counts ---
        # Turn every live flag off explicitly for singleton cases so a future
        # default change cannot leak another family's workflows or models into
        # the case under test.
        defaults_off = {flag: "false" for flag in EXPECTED_WORKFLOW_COUNTS}
        combos = {
            "none": dict(defaults_off),
            "default": {},  # every flag is now default:false (README:15), so this
                            # is the same as "none": an unset pod boots empty
            "all": {f: "true" for f in EXPECTED_WORKFLOW_COUNTS},
        }
        for flag in EXPECTED_WORKFLOW_COUNTS:
            combos[f"{flag}_only"] = {**defaults_off, flag: "true"}

        for combo_name, flags in combos.items():
            slug = re.sub(r"[^A-Za-z0-9]", "_", combo_name)
            dst = tmp / f"wf-combo-{slug}"
            manifest = tmp / f"manifest-combo-{slug}.tsv"
            env = base_env(**flags)
            proc = run_provisioner(REPO / "template.json", REPO / "src" / "models_registry.json",
                                   env, dst, manifest, tmp / f"models-combo-{slug}")
            assert proc.returncode == 0, f"{combo_name}: exited {proc.returncode}\n{proc.stdout}"
            wf_count = len(list(dst.rglob("*.json"))) if dst.exists() else 0
            lines = [l for l in manifest.read_text().splitlines() if l] if manifest.exists() else []
            print(f"✅ flag combo {combo_name!r}: {wf_count} workflow(s) copied, "
                  f"{len(lines)} model(s) queued")
            if combo_name == "none":
                assert wf_count == 0 and len(lines) == 0, (combo_name, wf_count, len(lines))
            elif combo_name == "default":
                assert wf_count == 0 and len(lines) == 0, (combo_name, wf_count, len(lines))
            elif combo_name == "all":
                assert wf_count == sum(EXPECTED_WORKFLOW_COUNTS.values()), (combo_name, wf_count)
            elif combo_name.endswith("_only"):
                flag = combo_name.removesuffix("_only")
                assert wf_count == EXPECTED_WORKFLOW_COUNTS[flag], (
                    combo_name, wf_count
                )
                downloaded = {l.split("\t")[1].rsplit("/", 1)[1] for l in lines}
                if flag == "DOWNLOAD_KLEIN3":
                    assert downloaded == KLEIN3_MODELS, (flag, downloaded)
                elif flag == "DOWNLOAD_MING":
                    assert downloaded == MING_MODELS, (flag, downloaded)
                elif flag == "DOWNLOAD_MOSS":
                    models_root = tmp / f"models-combo-{slug}"
                    queued = {}
                    for line in lines:
                        url, dest = line.split("\t")[:2]
                        rel = Path(dest).relative_to(models_root).as_posix()
                        queued[rel] = url
                    assert set(queued) == moss_destinations("int8"), (flag, set(queued))
                    for rel, url in queued.items():
                        assert url == MOSS_URLS[rel.rsplit("/", 1)[1]], (rel, url)
                else:
                    assert VAE_UTILS_MODEL in downloaded, (
                        f"{flag}: shared VAE Utils model missing from manifest"
                    )
                if flag == "download_krea2":
                    missing = set(KREA2_EXTRA_MODELS) - downloaded
                    assert not missing, (
                        "krea2 extra_models missing from manifest: "
                        f"{sorted(missing)}"
                    )
                if flag == "download_qwen_21":
                    missing = QWEN_21_MODELS - downloaded
                    assert not missing, (
                        "download_qwen_21 models missing from manifest: "
                        f"{sorted(missing)}"
                    )

    print("✅ every flag combination produces the expected workflow/manifest counts")
    from test_influencer_maxxing import main as test_premium_dependencies
    test_premium_dependencies()
    subprocess.run([sys.executable, str(REPO / "tools" / "test_moss.py")], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
