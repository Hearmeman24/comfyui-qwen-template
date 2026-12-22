# Qwen-Image, Z-Image, Boogu, Krea-2, Flux Klein 3 and MOSS-Image, ComfyUI on RunPod

<p align="center"><a href="https://get.runpod.io/qwen-template"><img src=".github/assets/template-card.webp" alt="Image generation ComfyUI Runpod template: Qwen Image, Z-Image, Krea 2, Flux Klein and more" width="720"></a></p>

<p align="center"><a href="https://get.runpod.io/qwen-template"><img src=".github/assets/deploy-on-runpod.png" alt="Deploy on Runpod" height="44"></a></p>

> **Want every model in one pod?** The [All-in-One template](https://github.com/Hearmeman24/comfyui-aio-template) runs MiniMax H3, Wan 2.2, LTX 2.5 and the image models on one pod. Pick models in a web app, with no environment variables.

Created by HearmemanAI. Something not working, or a question about a workflow? Ask in
help-and-support on [my Discord](https://discord.gg/ZVWVhT43GW). That is the only place I do
support, and it is also where new releases are announced.

For full workflow descriptions and required models, refer to the
[Qwen Image RunPod template page](https://hearmemanai.com/runpod-templates/qwen/) on
hearmemanai.com. Direct links to the workflow pages are under
[Workflows on hearmemanai.com](#workflows-on-hearmemanaicom) below.

Six image model families on one pod, each behind its own flag, so you only download the ones you
want.

## Before you deploy

Set all of this on the template before you click Deploy, not after.

Click Edit Template and open the environment variables tab. Set at least one download flag to
true. They are all off by default. A pod with no flag set boots a working but empty ComfyUI, so the
workflows open with blank loader dropdowns and look broken. The full list is in the next section.

If you want your own CivitAI LoRAs or checkpoints on the pod, set `civitai_token` and the ID
variables below. The steps are
[written up on my Discord](https://discord.com/channels/1359855405613715495/1536707221788950708),
and in
[this article](https://civitai.red/articles/12333/how-to-use-hearmemans-civitai-downloader-when-deploying-a-runpod-template).

Then deploy. The first boot takes 5 to 30 minutes depending on which flags you set. ComfyUI comes
up while the models are still downloading, so you can look around before it finishes. Later deploys
on the same network volume are much faster.

FYI: this template is built for CUDA 13.0 and above.

## Environment variables

| Variable | Default | What it does |
|---|---|---|
| `DOWNLOAD_QWEN_IMAGE` | false | Qwen-Image base, with its four workflows |
| `DOWNLOAD_QWEN_IMAGE_EDIT` | false | Qwen-Image-Edit, with its three workflows |
| `download_qwen_21` | false | Qwen Image 2.1, with text-to-image and ten-image reference workflows |
| `DOWNLOAD_Z_IMAGE` | false | Z-Image Turbo, with its three workflows |
| `download_boogu` | false | Boogu-Image, with its three workflows: base, edit and turbo |
| `download_krea2` | false | Krea-2, with its two workflows |
| `DOWNLOAD_KLEIN3` | false | FLUX.3 Klein distilled INT8, with official Comfy-Org text-to-image and image-edit workflows. Requires `HF_TOKEN` and model access; failed preflight skips Klein 3 and continues setup. |
| `DOWNLOAD_MOSS` | false | MOSS-Image SFT INT8 and Kromoss INT8, with the Qwen3.5-9B W4A8 text encoder, small Flux 2 VAE, Kromoss 8-step LoRA, and the MOSS Image workflow. Public weights; ComfyUI 0.42.1 loads them with built-in nodes. |
| `DOWNLOAD_MING` | false | Ming Image 0.2 Design INT8, with text-to-image and image-edit workflows and the Qwen3.8 27B Magic Prompt model. About 43 GB. Public weights; needs ComfyUI 0.48.0 or newer. |
| `QWEN_IMAGE_PRECISION` | bf16 | bf16 or fp8 for the Qwen-Image base model. Qwen-Image-Edit is not affected, it ships as a single build. |
| `BOOGU_PRECISION` | bf16 | bf16 or fp8 for the Boogu models. Independent of the one above. |
| `civitai_token` | empty | Your CivitAI API token |
| `CIVITAI_LORAS` | empty | Comma-separated CivitAI version IDs. They go to `models/loras`. |
| `CIVITAI_CHECKPOINTS` | empty | Comma-separated CivitAI version IDs. They go to `models/checkpoints`. |
| `HF_TOKEN` | empty | Required for Klein 3: an explicit read token from an account with access to its gated model repository. Optional for other model families; raises your Hugging Face rate limit. |
| `GITHUB_PAT` | empty | Only for my paid workflows. It installs the extra node packs those graphs need. Everything in this template works without it. |

Turn on as many download flags as you want. A model that two of them share is only downloaded once.
Only the workflows belonging to the flags you enabled are installed, so the menu shows you what your
models can actually run.

Enabling the Qwen, Z-Image, Boogu or Krea-2 model families also installs
[ComfyUI-VAE-Utils](https://github.com/spacepxl/ComfyUI-VAE-Utils) and downloads its 2x Wan VAE to
`models/vae`. A pod with every model-family flag disabled still stays empty.

Every pod also installs
[Qwen Image References Manager](https://github.com/Hearmeman24/ComfyUI-QwenImageRefPack) at boot.
It manages up to ten image references for Qwen Image 2.1 and does not generate prompts.

About the precision switches: bf16 is the default and runs everywhere. fp8 is a smaller download and
is faster on cards with native fp8 support, which is the 4090, L40, H100, H200 and RTX 50xx. Only
the precision you ask for is downloaded, and the copied workflows are pointed at those files for
you, so you never touch a dropdown.

## Flux Klein 3

Accept the model license at
[black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy),
then set `DOWNLOAD_KLEIN3=true` and `HF_TOKEN` to a read token from that account.
Fine-grained tokens must allow reading that gated repository. A cached Hugging Face login alone
does not enable this set.

Before queueing downloads, setup validates the token with Hugging Face and checks access to all
four required files: the distilled INT8 diffusion model, INT8 Qwen3-VL encoder, W4A8 prompt
upsampler and Flux 2 VAE. Each request has a 10-second timeout. Missing, invalid or expired tokens,
denied model access, and network failures produce a clear `ERROR [Klein 3]` in
`/workspace/comfyui.log`. Only Klein 3 models and workflows are skipped for that boot; the rest of
setup continues. Fix the reported issue and restart to retry. Tokens are never printed.

Klein 3 requires the updated template image based on ComfyUI v0.42.1. Redeploy using the new
image after the shared base release; restarting an older image does not upgrade its approved core.
The standard `COMFYUI_VERSION=approved` behavior is retained. If an explicit version override or
an older image lacks FLUX.3 support, Klein 3 is skipped with a clear error.

The two bundled workflows are copied from Comfy-Org's official workflow templates. The image-edit
example expects an input image; upload your own in its image loader before running.

## MOSS-Image and Kromoss

Set `DOWNLOAD_MOSS=true`. Setup then queues five public files through the same Hugging Face
downloader as the other families:

- `moss_image_sft_int8_convrot.safetensors` from Comfy-Org/MOSS-Image into `models/diffusion_models`
- `qwen3.5_9b_w4a8_gptq.safetensors` from Comfy-Org/MOSS-Image into `models/text_encoders`
- `flux2-vae_small.safetensors` from Comfy-Org/MOSS-Image into `models/vae`
- `kromoss_int8_convrot.safetensors` from lodestones/Kromoss into `models/diffusion_models`
- `8-steps-dmd-lora.safetensors` from lodestones/Kromoss into `models/loras`

ComfyUI 0.42.1, the version pinned by this template, loads MOSS-Image with its built-in nodes.
`HF_TOKEN` stays optional for this flag and only raises the Hugging Face rate limit. The flag
copies `workflows/MOSS Image/MOSS_Image_Workflow.json`. Leave KROMOSS off for the 25-step MOSS SFT
pass, or turn it on for Kromoss with the 8-step LoRA. The toggle selects both the model and sampler, and only the selected path runs. Add compatible
optional LoRAs in Power LoRA Loader (rgthree), already included in the image. Kromoss receives its
8-step DMD LoRA before your optional LoRAs; MOSS SFT does not. Leave Power LoRA Loader empty
for generation without extra LoRAs. Workflow instructions use Markdown Note nodes.

## Workflows on hearmemanai.com

These workflows each have a page on hearmemanai.com with a preview, recommended settings and the
models they need. The two Flux Klein 3 workflows are Comfy-Org's official templates and have no
page there.

**Qwen Image 2512**

- [Qwen Image 2512 · detail pass](https://hearmemanai.com/comfyui-workflows/qwen-image-2512-detail-pass/)
- [Qwen Image 2512 · classic](https://hearmemanai.com/comfyui-workflows/qwen-image-2512-classic/)
- [Qwen Image 2512 + PiD](https://hearmemanai.com/comfyui-workflows/qwen-image-pid/)
- [Qwen Image 2512](https://hearmemanai.com/comfyui-workflows/qwen-image-2512/)

**Qwen Image 2.1**

- [Qwen Image 2.1 text to image](https://hearmemanai.com/comfyui-workflows/qwen-image-2-1/)
- [Qwen Image 2.1 reference editing](https://hearmemanai.com/comfyui-workflows/qwen-image-2-1-reference/)

**Qwen Image Edit**

- [Qwen Image Edit 2511](https://hearmemanai.com/comfyui-workflows/qwen-image-edit-2511/)
- [Qwen reference to dataset](https://hearmemanai.com/comfyui-workflows/qwen-reference-to-dataset/)
- [Qwen multiple angles](https://hearmemanai.com/comfyui-workflows/qwen-multiple-angles/)

**Z-Image**

- [Z Image Turbo + upscale](https://hearmemanai.com/comfyui-workflows/z-image-turbo-upscale/)
- [Z Image Turbo](https://hearmemanai.com/comfyui-workflows/z-image-turbo/)
- [Z Image Turbo + PiD](https://hearmemanai.com/comfyui-workflows/z-image-turbo-pid/)

**Boogu**

- [Boogu Base](https://hearmemanai.com/comfyui-workflows/boogu-base-text-to-image/)
- [Boogu Edit](https://hearmemanai.com/comfyui-workflows/boogu-image-edit/)
- [Boogu Turbo](https://hearmemanai.com/comfyui-workflows/boogu-turbo-text-to-image/)

**Krea 2**

- [Krea 2 Turbo + PiD](https://hearmemanai.com/comfyui-workflows/krea-2-turbo-pid/)
- [Krea 2 Turbo](https://hearmemanai.com/comfyui-workflows/krea-2-turbo-base/)

**MOSS Image**

- [MOSS Image](https://hearmemanai.com/comfyui-workflows/moss-image-text-to-image/)

**Ideogram 4.6**

- [Ideogram 4.6 Text to Image](https://hearmemanai.com/comfyui-workflows/ideogram-4-6-text-to-image/)
- [Ideogram 4.6 Image Edit](https://hearmemanai.com/comfyui-workflows/ideogram-4-6-image-edit/)

## Once it is up

Click Connect, then open port 8188 for ComfyUI or port 8888 for JupyterLab. The boot log is at
`/workspace/comfyui.log`.

Open the Workflows tab in ComfyUI. Workflows are grouped in a folder per model family, and each one
carries notes in the graph telling you what it does and which settings matter, which is a better
place to read than this page. The pod also writes three notes into the top of that same list on
first boot: Welcome, Adding Models, and Troubleshooting.

[My other templates](https://docs.google.com/spreadsheets/d/1NfbfZLzE9GIAD5B_y6xjK1IdW95c14oS1JuIG9QihL8/edit)

[All HearmemanAI RunPod templates](https://hearmemanai.com/runpod-templates/)

---

<p align="center">If this template saves you time, a ⭐ helps other people find it.</p>
