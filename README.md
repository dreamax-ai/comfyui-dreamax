# DreamAX Nodes for ComfyUI

**English** | [한국어](README_KR.md)

Version: **1.0.0**.

Custom nodes and ready-to-use workflows for image generation, video generation, and reference-based editing in ComfyUI. Models run through the DreamAX API; no local model weights are required.

These nodes, example workflows, and setup instructions provide a **starting reference for customers integrating the DreamAX API with ComfyUI**. Adapt and extend the examples for your own workflows. This is not an SDK covering every DreamAX API.

## DreamAX node workflow example

![DreamAX node workflow example in ComfyUI](docs/images/image-generation-workflow.png)

## Before you start

- **Each execution of a generation template starts a new generation.** Running it again, even with the same prompt, may consume Credits. Execution identifiers are managed automatically.
- If billing consent is off, a confirmation dialog lets you approve or cancel this execution. Canceling does not send a generation request and is not treated as a failure.
- To view an existing result, use **Recent result preview (no regeneration)** or a recovery template.
- Register your API Key in **Settings → DreamAX → API Key**, or keep using an environment variable. Never enter the raw key in a node.
- Pre-generation Credit estimates are not currently displayed for ordinary image/video generation. Draft-to-final generation has a separate cost lookup.

## Installation and first run

Repository: [dreamax-ai/comfyui-dreamax](https://github.com/dreamax-ai/comfyui-dreamax).

For a Git installation, run the following from your ComfyUI `custom_nodes` directory:

```text
git clone https://github.com/dreamax-ai/comfyui-dreamax.git ComfyUI-DreamAX
```

Alternatively, download the repository ZIP, extract it, and rename the extracted folder to
`ComfyUI-DreamAX`. Do not copy a `.git` directory from another installation.

1. Fully exit ComfyUI.
2. Place the `ComfyUI-DreamAX` folder from the ZIP or repository under the `custom_nodes` directory of your actual ComfyUI installation. Skip this copy if you already cloned it there. Back up an existing installation outside `custom_nodes` before replacing it, and avoid duplicate copies.
3. Install `requirements.txt` using **the Python interpreter used by ComfyUI**:
   ```text
   <ComfyUI Python> -m pip install -r <path-to-ComfyUI-DreamAX>/requirements.txt
   ```
   Replace the placeholders with your actual paths; quote paths containing spaces.
4. Choose an authentication method: register the key after restarting via **Settings → DreamAX → API Key**, or set the user environment variable `DREAMAX_API_KEY`. Do not include the `Bearer ` prefix.
5. Restart ComfyUI and refresh its frontend.
6. Open **Templates → Extensions → ComfyUI-DreamAX → 01. 이미지 생성** (text-to-image generation).
7. In the connection node, run **연결·인증 확인 (생성 안 함)** (check connection/authentication without generating), select a model, enter your prompt and options, then execute.

ComfyUI Desktop installation paths depend on the location you selected during setup. Check its logs for the ComfyUI and Python paths. The directory where you save workflows with `Ctrl + S` is not the `custom_nodes` installation directory.

See the [User guide (Korean)](docs/USER_GUIDE_KR.md) for environment setup, reference examples, result recovery, and troubleshooting. Node labels and template display names are currently Korean; the English descriptions here explain their purpose.

## Included features

### API Key settings and existing environment variables

Open **Settings → DreamAX → API Key** and click **Register / change / delete** (shown as `등록 / 변경 / 삭제`). You can also use **API Key 등록 / 변경** in the connection node. Paste a new key into the password field and save it; the dialog never displays an existing key. Saved changes apply without restarting: check the connection and refresh models afterward.

- The saved key takes priority for `https://dreamax.ai` with the default `DREAMAX_API_KEY` variable name. If no saved key exists, the existing environment variable is used. Custom API addresses or variable names continue to use environment variables only.
- Keys are stored in the OS credential vault, not workflow JSON, ordinary ComfyUI settings, or browser storage. Install the updated requirements using ComfyUI's Python. Supported vault backends are Windows Credential Manager, macOS Keychain, and Secret Service; unavailable vaults retain environment-variable authentication.
- Deleting a saved key does not delete an environment variable. The connection then falls back to that variable if present.
- Key management is restricted to direct localhost access, not LAN/proxy connections. On a shared server, the key belongs to the server process/OS account; this is not per-browser or per-ComfyUI-user secret isolation.

| Feature | Description |
|---|---|
| Model selection | Model-name lists for images, videos, editing, frames, and audio references; no manual internal model ID entry in the basic flow |
| Generation options | Aspect ratio, resolution, duration, FPS, seed, output count, and supported additional options from the selected model's schema |
| References | Image/video/audio uploads, reference roles, and multiple-reference connections |
| Generation and editing | Image generation/editing, T2V, I2V, start/end frames, and video reference/editing |
| Results | Image/video previews in the generation node, file downloads, and connections to Preview/Save nodes |
| Job management | Status lookup, completion waiting, job ID copying, server cancellation requests, and existing-result recovery |
| Draft | Draft options on supported models, final-generation Credit estimates, and a separate 1080p request after checking the allowed cost limit |

Audio is supported as **reference input for video generation**. Standalone TTS/music generation, MCP/OAuth, dedicated upscaling nodes, and complete API administration are outside the current scope. Actual model capabilities and parameter support follow DreamAX API responses.

## Choosing a template

The library includes 15 templates. Menu display names are Korean; JSON/JPG filenames remain English.

| Number | Purpose |
|---|---|
| 01 | Text-to-image generation |
| 02 / 03 | Single-image editing / multiple-reference editing and compositing |
| 04 / 05 / 06 | Text-to-video / image-to-video / start-and-end-frame video |
| 07 / 08 | Video reference/editing / audio-reference video |
| 09 | Look up an existing job, wait for completion, and download files |
| 10 / 11 | Check Draft-to-final cost / request a separate 1080p generation |
| 12 / 13 | Check job status / request server-side cancellation |
| 14 / 15 | Recover existing video / image results |

Exact filenames and reference roles are listed in the [template inventory (Korean)](docs/USER_GUIDE_KR.md#템플릿-전체-목록).

## Existing workflows and results

You do not need to overwrite saved workflows with new templates.

1. Save your current workflow before updating.
2. Replace the package, fully restart ComfyUI, and refresh the frontend.
3. If the layout is misaligned, use **배치 정리 (입력 유지)** (tidy layout while keeping inputs) in the connection node, then save. Inputs and connections of the included DreamAX nodes are preserved. Workflows containing other custom nodes are not automatically rearranged.
4. For an existing result, use **최근 결과 미리보기 (재생성 없음)** (recent result preview without regeneration) in the generation node.
5. If the local file or execution record is unavailable, enter the existing job ID in template 14 or 15 to download it again.

Preview reopens an existing local result. Recovery looks up and downloads an existing server job. **Neither requires executing a new-generation template.**

## Understanding job states

| Message or state | Meaning |
|---|---|
| Input needs attention | Fix required connections, options, or identifiers; no execution request is sent |
| Canceled before execution | Billing confirmation was canceled; no generation request or charge |
| ComfyUI execution/polling stopped | An accepted server job may still run; check the existing job |
| Server cancellation requested | The request was sent; cancellation or refund is not yet confirmed |
| Canceled | The server reports cancellation; Preview/Save is skipped if there is no media |
| Generation failed | A generation error occurred; check the reason, job ID, and refund status |

**Stopping ComfyUI execution and canceling a server job are separate actions.** Use template 13 to request cancellation and template 12 to check the result.

## Security and sharing

- Never enter or save the raw API Key in workflow JSON.
- Use HTTPS. Authentication headers are sent only to the DreamAX API and relative `/files/` paths, not to external result URLs or download redirects.
- Downloads use size limits and temporary files.
- A shared ComfyUI server uses the DreamAX account configured in its OS credential vault or process environment. Separate execution environments for different users or customers are recommended.
- Exported workflows may contain prompts, job IDs, or recent-result information. Review them before sharing.
- Distributed default templates contain example prompts and an environment variable name, not real customer API Keys or generation job IDs.

## License, API terms, and support scope

- The DreamAX-authored integration code and included examples are provided under the [MIT License](LICENSE). You may use, customize, and redistribute them, including commercially, while retaining the required copyright and license notices.
- This license does not grant access to the DreamAX API or free generation Credits. API use requires a DreamAX account, an API Key, and the appropriate permissions, and remains subject to the applicable DreamAX agreement, service terms, and Credit billing policies.
- This package is a starting integration reference, not a complete SDK or a guarantee of compatibility with every model or ComfyUI version. Available functionality follows the DreamAX API and the environment in which the package runs.
- Support covers the supplied reference implementation. Customer-specific modifications, additional features, and compatibility work require separate agreement; they are not automatically included in support.
- ComfyUI and third-party dependencies retain their own licenses. This package's MIT License does not relicense those components. The software is provided without warranty as stated in the license.


