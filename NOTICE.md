# Distribution notices

This is an unofficial build of OpenMVS v2.4.0, not an official upstream release. OpenMVS and its reconstruction algorithms belong to their respective upstream authors. This project contributes build configuration, dependency packaging, and verification records.

OpenMVS source and this repository's scripts use AGPL-3.0; upstream copyright and third-party notices must remain attached. The original upstream copyright file is supplied unchanged. In particular, upstream IBFS contains a research-use-only notice and requests citation of the ESA 2011 paper identified in its source header. These terms are retained; this research preview does not grant unrestricted commercial rights or resolve third-party license compatibility questions.

NVIDIA CUDA Runtime is a separate proprietary redistributable component. Its NVIDIA CUDA 11.8 EULA is included unchanged under `licenses/nvidia/`. NVIDIA driver and compiler files are not redistributed. Windows and Microsoft Visual C++ runtime files are not redistributed; they must be installed separately.

All included third-party libraries retain their own copyright notices and licensing conditions. `dependency-manifest.json` associates bundled DLLs with installed package metadata and source information. `licenses/third-party/` includes the supplied package copyright and source provenance files, including notices for build/header dependencies.

Obtain the corresponding source asset attached to the same GitHub Release as the binary ZIP. It includes the exact upstream OpenMVS revision and pinned vcpkg recipes, the build and package scripts, and identified dependency source materials. Source access is supplied at no additional charge.

No dataset, scan, photograph, calibration file, reconstructed model, platform database, credential, or project-local service configuration is included. Measurements describe a specific test configuration; no model-quality or production-scale guarantee is made.
