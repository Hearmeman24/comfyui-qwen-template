"""Ideogram 4.6 gated preflight: access classification, the where_is_ideogram note, setup continuation."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gated_preflight", ROOT / "src/gated_preflight.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)

NOTE = "where_is_ideogram.json"
REPO = "https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy/"


class FakeHF:
    def __init__(self, fail_at=None, code=401, network=False):
        self.requests = []
        self.fail_at, self.code, self.network = fail_at, code, network

    def open(self, request, timeout):
        self.requests.append(request)
        if len(self.requests) == self.fail_at:
            if self.network:
                raise urllib.error.URLError("sensitive")
            raise urllib.error.HTTPError(request.full_url, self.code, "secret", {}, None)
        return contextlib.closing(io.StringIO('{"name":"test-user"}'))


class PreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.comfy = Path(tmp.name)
        nodes = self.comfy / "comfy_extras/nodes_ideogram4.py"
        nodes.parent.mkdir(parents=True)
        nodes.write_text('node_id="Ideogram46MagicPrompt"\n')
        self.env = {"HF_TOKEN": "hf_test_secret", "COMFYUI_DIR": str(self.comfy)}

    def check(self, hf, env=None):
        return preflight.check(ROOT, env or self.env, hf, spec="ideogram46")

    def test_success_probes_identity_and_every_flag_file(self):
        hf = FakeHF()
        self.assertIsNone(self.check(hf))
        registry = json.loads((ROOT / "src/models_registry.json").read_text())
        flag = json.loads((ROOT / "template.json").read_text())["flags"]["download_ideogram46"]
        self.assertEqual({r.full_url for r in hf.requests[1:]}, {registry[n]["url"] for n in flag["extra_models"]})
        self.assertEqual([r.method for r in hf.requests], ["GET"] + ["HEAD"] * len(flag["extra_models"]))

    def test_int8_only_and_gated_files_come_from_the_ideogram_repo(self):
        registry = json.loads((ROOT / "src/models_registry.json").read_text())
        flag = json.loads((ROOT / "template.json").read_text())["flags"]["download_ideogram46"]
        self.assertFalse([n for n in flag["extra_models"] if "bf16" in n and "lora" not in n])
        for name in ("ideogram_4.6_int8_convrot.safetensors", "qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors"):
            self.assertTrue(registry[name]["url"].startswith(REPO))
            self.assertTrue(registry[name]["gated"])

    def test_token_and_licence_failures_are_access_errors(self):
        for token in ("", "  ", "hf bad"):
            self.assertIsInstance(self.check(FakeHF(), {**self.env, "HF_TOKEN": token}), preflight.AccessError)
        for position, code in ((1, 401), (2, 401), (2, 403), (5, 403)):
            with self.subTest(position=position, code=code):
                error = self.check(FakeHF(position, code))
                self.assertIsInstance(error, preflight.AccessError)
                self.assertNotIn("hf_test_secret", error)

    def test_outages_and_old_comfy_are_not_access_errors(self):
        for hf in (FakeHF(2, 503), FakeHF(3, 429), FakeHF(1, network=True)):
            error = self.check(hf)
            self.assertIsNotNone(error)
            self.assertNotIsInstance(error, preflight.AccessError)
        (self.comfy / "comfy_extras/nodes_ideogram4.py").write_text('node_id="Ideogram4Scheduler"\n')
        error = self.check(FakeHF())
        self.assertIn("v0.48.0", error)
        self.assertNotIsInstance(error, preflight.AccessError)

    def test_main_exit_codes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            old = os.environ.pop("HF_TOKEN", None)
            try:
                self.assertEqual(preflight.main(["ideogram46"]), 3)
            finally:
                if old is not None:
                    os.environ["HF_TOKEN"] = old
            self.assertEqual(preflight.main(["nope"]), 1)
        self.assertIn("[Ideogram 4.6]", out.getvalue())


def run_hook(env, python_rc=None, wf_dir=None, extra=""):
    stub = f"python3() {{ echo CHECKED; return {python_rc}; }}\n" if python_rc is not None else ""
    script = f"""
set -eu
{stub}report_off() {{ echo "REPORT: $1"; }}
source "$TEMPLATE_DIR/src/hooks/pre_download.sh"
printf 'CONTINUED:%s\\n' "${{download_ideogram46:-}}"
{extra}"""
    full = {**os.environ, "TEMPLATE_DIR": str(ROOT), "DOWNLOAD_KLEIN3": "", **env}
    if wf_dir is not None:
        full["WORKFLOW_DIR"] = str(wf_dir)
    return subprocess.run(["bash", "-c", script], env=full, capture_output=True, text=True)


class HookTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.wf = self.tmp / "workflows"

    def note(self):
        return self.wf / NOTE

    def test_no_token_writes_note_and_disables_only_ideogram(self):
        # Real helper, no token: no network call is made.
        r = run_hook({"download_ideogram46": " TRUE ", "HF_TOKEN": ""}, wf_dir=self.wf)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CONTINUED:false", r.stdout)
        self.assertIn("HF_TOKEN is missing", r.stdout)
        self.assertIn("REPORT: Ideogram 4.6", r.stdout)
        note = json.loads(self.note().read_text())
        self.assertEqual([n["type"] for n in note["nodes"]], ["MarkdownNote"])
        text = note["nodes"][0]["widgets_values"][0]
        self.assertIn("HF_TOKEN", text)
        self.assertIn("https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy", text)
        self.assertIn("license", text)

    def test_access_denied_writes_note(self):
        r = run_hook({"download_ideogram46": "true", "HF_TOKEN": "hf_x"}, python_rc=3, wf_dir=self.wf)
        self.assertIn("CONTINUED:false", r.stdout)
        self.assertTrue(self.note().is_file())

    def test_other_failure_disables_without_note(self):
        self.wf.mkdir()
        self.note().write_text("{}")
        r = run_hook({"download_ideogram46": "true", "HF_TOKEN": "hf_x"}, python_rc=1, wf_dir=self.wf)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CONTINUED:false", r.stdout)
        self.assertIn("REPORT: Ideogram 4.6", r.stdout)
        self.assertFalse(self.note().exists())

    def test_success_keeps_flag_and_removes_stale_note(self):
        self.wf.mkdir()
        self.note().write_text("{}")
        r = run_hook({"download_ideogram46": "true", "HF_TOKEN": "hf_x"}, python_rc=0, wf_dir=self.wf)
        self.assertIn("CONTINUED:true", r.stdout)
        self.assertNotIn("REPORT", r.stdout)
        self.assertFalse(self.note().exists())

    def test_flag_off_never_checks_and_removes_stale_note(self):
        for flag in ("", "false", "typo"):
            with self.subTest(flag=flag):
                self.wf.mkdir(exist_ok=True)
                self.note().write_text("{}")
                r = run_hook({"download_ideogram46": flag, "HF_TOKEN": ""}, python_rc=0, wf_dir=self.wf)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotIn("CHECKED", r.stdout)
                self.assertFalse(self.note().exists())

    def test_missing_workflow_dir_is_harmless(self):
        r = run_hook({"download_ideogram46": "true", "HF_TOKEN": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CONTINUED:false", r.stdout)

    def provision(self, env, stub_rc=None):
        from validate_models import runtime_dir
        template = json.loads((ROOT / "template.json").read_text())
        flags = {flag: "false" for flag in template["flags"]}
        manifest = self.tmp / "queue.tsv"
        extra = f"""
unset -f python3
python3 "{runtime_dir()}/src/provisioner.py" --template "$TEMPLATE_DIR/template.json" \\
    --registry "$TEMPLATE_DIR/src/models_registry.json" \\
    --workflows-src "$TEMPLATE_DIR/workflows" --workflows-dst "{self.wf}" \\
    --models-root "{self.tmp / 'models'}" --manifest "{manifest}" >/dev/null
echo SETUP_CONTINUED
"""
        r = run_hook({**flags, **env}, python_rc=stub_rc, wf_dir=self.wf, extra=extra)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SETUP_CONTINUED", r.stdout)
        return manifest.read_text() if manifest.exists() else ""

    def test_failed_access_skips_set_but_provisions_others(self):
        queue = self.provision({"download_ideogram46": "true", "DOWNLOAD_Z_IMAGE": "true", "HF_TOKEN": ""})
        self.assertIn("z_image_turbo_bf16", queue)
        self.assertNotIn("ideogram", queue)
        self.assertFalse((self.wf / "Ideogram 4.6").exists())
        self.assertTrue(self.note().is_file())

    def test_confirmed_access_queues_int8_set_and_workflows(self):
        queue = self.provision({"download_ideogram46": "true", "HF_TOKEN": "hf_x"}, stub_rc=0)
        for name in ("ideogram_4.6_int8_convrot.safetensors", "qwen3vl_8b_int8_convrot.safetensors",
                     "qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors", "flux2-vae.safetensors"):
            self.assertIn(name, queue)
        self.assertNotIn("ideogram_4.6_bf16", queue)
        self.assertNotIn("qwen3vl_8b_bf16", queue)
        self.assertEqual(sorted(p.name for p in (self.wf / "Ideogram 4.6").glob("*.json")),
                         ["image_ideogram_4_6_image_edit.json", "image_ideogram_4_6_text_to_image.json"])
        self.assertFalse(self.note().exists())


if __name__ == "__main__":
    unittest.main()
