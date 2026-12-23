## What is in this template

This template runs Qwen-Image (base + Edit), Z-Image Turbo, Boogu-Image,
Krea-2, Flux Klein 3, and MOSS-Image on ComfyUI. Each family ships behind its own download flag, so a
pod only downloads what you ask for.

Every family is off by default. Set the matching flag to `true` on the
template to pull one in, and set as many as you want. Only the workflows
belonging to the flags you enabled are installed.

Every workflow ships with `Your_Character_LoRA_Here.safetensors` in its
LoRA loader slots. That is a placeholder, not a real file: drop your own
LoRA into `models/loras/` and point the loader at it. Turbo and Lightning
distillation LoRAs are the exception: those ARE shipped and load by
default, since the workflow needs them to run at all.

## Settings you can change

Set these in the environment variables tab. Click Edit Template before
you deploy, or edit the variables on this pod and restart it.

| Variable | Default | What it does |
|---|---|---|
| DOWNLOAD_QWEN_IMAGE | false | Qwen-Image base: downloads the models and copies the four base workflows. |
| DOWNLOAD_QWEN_IMAGE_EDIT | false | Qwen-Image-Edit: downloads the models and copies the three edit workflows. |
| download_qwen_21 | false | Qwen Image 2.1: downloads the INT8 diffusion model, INT8 Qwen3-VL text encoder and BF16 VAE, and copies its text-to-image and image-edit workflows. |
| QWEN_IMAGE_PRECISION | bf16 | bf16 or fp8 for the Qwen-Image base model. It repoints the model and rewrites every copied workflow that references it, at boot. Qwen-Image-Edit is not affected: it ships as a single int8 build. |
| DOWNLOAD_Z_IMAGE | false | Z-Image Turbo: downloads the models and copies the three Z-Image workflows. |
| download_boogu | false | Boogu-Image: downloads the models and copies the three Boogu workflows (base / edit / turbo). |
| BOOGU_PRECISION | bf16 | bf16 or fp8. Same idea as QWEN_IMAGE_PRECISION, scoped to Boogu only: the two switches are independent. |
| download_krea2 | false | Krea-2: downloads the Turbo checkpoint, the raw base, both Krea-2 LoRAs and the text encoder, and copies the two Krea-2 workflows. |
| DOWNLOAD_KLEIN3 | false | FLUX.3 Klein distilled INT8, with official text-to-image and image-edit workflows. Requires an explicit HF_TOKEN and gated model access. Failed preflight skips Klein 3 and continues setup. |
| DOWNLOAD_MOSS | false | MOSS-Image SFT: downloads the diffusion model, Qwen3.5-9B text encoder, FLUX.2 VAE and 8-step turbo LoRA, and copies the MOSS Image workflow. Public weights. Leave FULL GENERATION off for the turbo path, or on for 25 steps without the turbo LoRA. |
| MOSS_PRECISION | int8 | int8 or bf16 for the MOSS SFT model and its text encoder. It repoints both files and rewrites the copied workflow, at boot. |
| DOWNLOAD_MING | false | Ming Image 0.2 Design INT8, with text-to-image and image-edit workflows and the Qwen3.8 27B Magic Prompt model. About 43 GB. Public weights; needs ComfyUI 0.48.0 or newer. |
| CIVITAI_LORAS | unset | Comma-separated CivitAI model version IDs to download into models/loras/. |
| CIVITAI_CHECKPOINTS | unset | Comma-separated CivitAI model version IDs to download into models/checkpoints/. |
| civitai_token | unset | Your CivitAI API token. CIVITAI_TOKEN and CIVITAI_API_KEY are also accepted. |
| HF_TOKEN | unset | Required for Klein 3, optional otherwise. Use a read token from the account that accepted the Klein 3 model license; fine-grained tokens need gated repository access. |

## Flux Klein 3 access

Accept the license at https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy,
set `HF_TOKEN` and `DOWNLOAD_KLEIN3=true`, then restart. Setup checks token validity and access to
all four required files before queueing downloads. Missing or rejected tokens, missing model access,
and network failures print `ERROR [Klein 3]` in `/workspace/comfyui.log`; only Klein 3 is skipped.
Each request times out after 10 seconds. Fix the issue and restart to retry.

Klein 3 needs the updated template image based on ComfyUI v0.42.1. Redeploy on the new image;
restarting an older image does not upgrade its approved core. `COMFYUI_VERSION=approved` remains
the default. An older core without FLUX.3 support causes Klein 3 to be skipped. Upload your own
input image for the edit example.

## Picking a precision

You can skip this. bf16 is the default and runs everywhere.

| Precision | What you get |
|---|---|
| bf16 (default) | Full-precision weights. Larger download, works on every GPU. |
| fp8 | Scaled fp8 weights. Smaller download, faster on cards with native fp8 support (4090, L40, H100, H200, RTX 50xx). |

Only the precision you ask for is downloaded, and the workflows are
pointed at those files automatically, so you never touch a dropdown. If
you set a value that is not bf16 or fp8, the pod tells you and uses bf16.

## Krea-2 extras

`download_krea2` also pulls in the raw (undistilled) Krea-2 base and two
LoRAs: the Turbo distillation as a rank-64 LoRA, and Krea-2 Identity Edit
v1.2, into `models/loras/`. No workflow ships for these; they are there
so you can wire your own graph instead of the baked-in Turbo checkpoint
the two shipped Krea-2 workflows use.

## Missing models

If a workflow references a model that is not in the registry (a private
LoRA, for example), the boot log prints a warning listing the missing
basenames. Supply those via `CIVITAI_LORAS` / `CIVITAI_CHECKPOINTS`, or
upload them to `models/loras/` directly.
