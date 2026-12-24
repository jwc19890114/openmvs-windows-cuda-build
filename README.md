# OpenMVS Windows CUDA build

Unofficial Windows x64 CLI build of [OpenMVS](https://github.com/cdcseacave/openMVS), maintained by [jwc19890114](https://github.com/jwc19890114). This project provides a pinned build recipe, packaging tools, dependency notices, and a tested CUDA runtime bundle. Reconstruction algorithms are upstream OpenMVS; no algorithm changes are claimed.

## Version and scope

| Item | Value |
|---|---|
| OpenMVS | v2.4.0, commit `58117204c86bbb11a0b25b26a8987676cf11274d` |
| CUDA | 11.8; `cudart64_110.dll` supplied beside the executables |
| CUDA target | `compute_89` / `sm_89` |
| Tested GPU | NVIDIA GeForce RTX 4090, driver 560.94 |
| Tested OS | Windows 10 x64 |
| Tools | InterfaceCOLMAP, DensifyPointCloud, ReconstructMesh, RefineMesh, TextureMesh |
| Build | Release, Ninja, MSVC 14.29; vcpkg dependencies |

The original Windows CUDA package failed on the tested machine. A source build linked to the CUDA 11.8 runtime completed successfully. This repository publishes that working build configuration, without assuming a specific root cause for the upstream package failure.

This artifact is a **research preview**. Upstream includes an IBFS component carrying a research-use-only notice. Its notice and citation requirements are retained in `licenses/openmvs/IBFS.h`; this release makes no unrestricted commercial-use claim. See `NOTICE.md` and the upstream copyright file.

## Download and use

Download the Windows binary ZIP and corresponding source ZIP from **Releases**, along with `SHA256SUMS.txt`. Extract the binary ZIP as a whole; keep `bin/`, `licenses/`, and the notices together.

An NVIDIA driver and the Microsoft Visual C++ x64 runtime must already be installed. The minimal-PATH test used the installed Windows/driver/VC++ runtime; it is not a clean-OS installation test. The CUDA Toolkit is not required for the tested CLI runtime. GPU architectures other than the tested RTX 4090 require separate validation or a rebuild with an appropriate CUDA target. The viewer, Python bindings, NVIDIA driver, CUDA compiler, and COLMAP are not included.

```powershell
# Run from a directory containing a calibrated scene and its referenced images.
& 'C:\tools\openmvs\bin\DensifyPointCloud.exe' `
  -i scene.mvs -o dense.mvs --cuda-device 0 --max-resolution 1600
```

OpenMVS writes diagnostic output to native log files in its working directory. `--help` returns exit code 1 after writing the options to a log; a reconstruction command must return 0 and produce the expected files. Do not use the help exit code alone as a dependency test.

## Build

Use an **x64 Native Tools** terminal with MSVC, CUDA 11.8, CMake 3.22 or later, Ninja, and Git available. CMake 4.5.1 and Ninja 1.13.2 were used for the published original build. Build dependencies are fetched by vcpkg; this can take substantial disk space and time.

```powershell
# Inspect the configuration without downloading or compiling.
.\scripts\build.ps1 -CudaRoot 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v11.8' -PlanOnly

# Clone pinned sources and build; source/build trees stay under .build/.
.\scripts\build.ps1 -CudaRoot 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v11.8'
```

The recipe explicitly sets CUDA import libraries, avoiding accidental linkage to a different Toolkit found through Conda or PATH. It also pins TIFF to the vcpkg installation. Viewer and Python bindings are disabled in this reusable CLI-only recipe. The published original binaries were built with Python support enabled, but their selected CLI dependency closure does not require Python. A rebuild is not claimed to be byte-identical to those binaries.

Use `-EnablePython` to retain the original build's Python configuration. Packaging requires Python with `pefile`; run `python scripts/package.py --help` for explicit source, runtime, installed-dependency and output paths. `--download-sources` fetches dependency sources against their installed vcpkg SHA512 records. The CGAL exception in `source-overrides.json` supplies its official 6.2.1 release source, verified against the GitHub release SHA256 and compared with the installed source headers, instead of its larger repository snapshot. Actual source-archive hashes are recorded in `dependency-sources/source-files.json`. Failed downloads are recorded and must be resolved before publishing binary assets; validated cached downloads are reused on retry.

The CGAL release expands `$URL$`/`$Id$` comments and omits some test/license-template headers. `dependency-sources/cgal-exact-installed-headers.zip` additionally supplies every installed CGAL source header used by this build, including those omitted files; it does not contain compiled library files.

## Verification

The release manifest records binary hashes, imported DLLs, package ownership, and source versions. `validation.json` contains sanitized measurements: a fresh 40-image, 1600px GPU0 densification completed in about 47 seconds and produced 1,174,133 points. This timing covers densification from existing calibrated cameras, not the complete photogrammetry pipeline. No photographs, cultural-heritage records, camera files, or model outputs are distributed.

This release does not establish 150-image capacity, long-run thermal stability, dual-GPU scheduling, geometric accuracy, or complete reconstruction of glossy/textureless objects. GPU results are not bit-reproducible; assess reconstruction quality with appropriate tolerances rather than output hashes.

## Source and licenses

OpenMVS is distributed under its upstream AGPL-3.0 license and accompanying notices. The corresponding source asset includes the exact OpenMVS source, pinned vcpkg build recipes, this build/packaging recipe, and dependency source information. Third-party components retain their own licenses. CUDA runtime remains subject to the NVIDIA CUDA 11.8 EULA; the AGPL does not relicense NVIDIA components. License files and dependency provenance are included with the binary ZIP.

The source/build/packaging scripts in this repository are distributed under AGPL-3.0. Preserve upstream attribution when redistributing the build. See [OpenMVS v2.4.0 license](https://github.com/cdcseacave/openMVS/blob/v2.4.0/LICENSE) and [CUDA 11.8 EULA](https://docs.nvidia.com/cuda/archive/11.8.0/eula/index.html).

## Contributing

Report reproducible build/runtime problems with the release tag, GPU/driver, command, exit code, and relevant native log excerpts. Remove private image names and paths. Build and packaging improvements can be proposed here; algorithm changes should be discussed with upstream OpenMVS.
