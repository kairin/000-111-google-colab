# Google Colab learning notebooks

## Privacy and setup policy for everyone

This [project-wide policy](docs/colab-execution-plan.md#public-repository-and-private-deployment) applies to every user, contributor, maintainer and automated agent across all workflows and releases.

- Publish generic examples and sanitized artifacts only. Keep everyone's credentials, personal information, account identifiers, images and run data out of Git, public logs, issues and releases.
- Each user configures their own authorized Google Drive destination and rclone profile outside the checkout. Local preparation uses rclone to stage and verify files. Colab uses its own authorized Drive mount. Keep local credentials on the local machine.
- A fresh checkout must never depend on a maintainer's account or silently fall back to another user's storage. If configuration is missing, explain what to configure and stop before transferring data or allocating a runtime.

## Getting started

The proposed [agent-operated Colab batch](docs/colab-execution-plan.md) includes an optional read-only live view and [per-original image evidence](docs/colab-image-dataset.md). Hosted launch remains disabled.

Start with the [Colab Manager design and implementation plan](docs/colab-manager.md) for local preparation, live monitoring, Google Drive storage and remote GPU execution. The [Ideogram weight inventory](docs/ideogram-models.json) records ten candidate pins. Runtime validation is pending.

The [local notebook archive](archive/local-2026-12-14/) collects experiments and earlier versions. Saved outputs and runtime metadata have been removed. The suffix distinguishes versions with different content. Review cells and supply your own Drive paths before running them. These copies have not been execution-tested.

## Colab setup reference

Read the [single-runtime setup and verification guide](docs/colab-comfyui-reference.md) before using the [original notebook](notebooks/comfyui_colab.ipynb). The notebook is a historical example from 2024. Running every cell would repeat installations and attempt several ways of exposing the server. The guide compares the old setup with newer approaches and lists checks for a replacement.

## Ideogram workbench

[Run the local manager](docs/manager-development.md#run-the-local-workbench) to validate the notebook and rehearse a fixture without Colab. Preparing a registered workflow can run local ComfyUI and write to Drive. Paid execution remains disabled.

See [manager operations](docs/manager-operations.md) for profile registration, offline checks, recovery and release verification.

See the [Colab progress record](docs/ideogram-colab-progress.md), [dependency inventory](docs/colab-dependencies/README.md) and [archived setup draft](archive/2026-12-14/README.md).

See the [judge-reviewed Spec Kit delivery order](docs/spec-kit-delivery.md) for team assignments and recovery.
