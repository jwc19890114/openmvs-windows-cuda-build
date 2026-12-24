param(
    [Parameter(Mandatory = $true)][string]$CudaRoot,
    [string]$WorkRoot = (Join-Path (Split-Path $PSScriptRoot -Parent) '.build'),
    [string]$CudaArchitecture = '89',
    [switch]$EnablePython,
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$packageRoot = Split-Path $PSScriptRoot -Parent
$lock = Get-Content -LiteralPath (Join-Path $packageRoot 'build-lock.json') -Raw | ConvertFrom-Json
$cuda = [IO.Path]::GetFullPath($CudaRoot)
$work = [IO.Path]::GetFullPath($WorkRoot)
$source = Join-Path $work 'openmvs'
$vcpkg = Join-Path $work 'vcpkg'
$installed = Join-Path $work 'installed'
$build = Join-Path $work 'build'
$configuration = [ordered]@{ Source = $lock.openmvs.commit; Vcpkg = $lock.vcpkg.commit; CudaRoot = $cuda; Architecture = $CudaArchitecture; WorkRoot = $work; Viewer = $false; Python = [bool]$EnablePython }
if ($PlanOnly) { $configuration | ConvertTo-Json; exit 0 }
function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed with exit $LASTEXITCODE" }
}
foreach ($command in @('git', 'cmake', 'ninja', 'cl')) { Get-Command $command -ErrorAction Stop | Out-Null }
if (-not (Test-Path -LiteralPath (Join-Path $cuda 'bin/nvcc.exe'))) { throw 'CUDA nvcc.exe not found.' }
$nvccVersion = & (Join-Path $cuda 'bin/nvcc.exe') --version
if ($LASTEXITCODE -ne 0 -or ($nvccVersion -join ' ') -notmatch 'release 11\.8') { throw 'This recipe requires CUDA 11.8.' }
$cmakeVersion = & cmake --version
if (($cmakeVersion -join ' ') -notmatch 'cmake version (\d+\.\d+\.\d+)') { throw 'Cannot parse CMake version.' }
if ([version]$Matches[1] -lt [version]'3.22.0') { throw 'CMake 3.22+ is required by the pinned dependencies.' }
New-Item -ItemType Directory -Force -Path $work | Out-Null
function Checkout-Pinned([string]$Url, [string]$Commit, [string]$Destination) {
    if (-not (Test-Path -LiteralPath $Destination)) {
        Invoke-Checked 'git' @('init', $Destination)
        Invoke-Checked 'git' @('-C', $Destination, 'remote', 'add', 'origin', $Url)
    } else {
        $dirty = & git -C $Destination status --porcelain
        if ($LASTEXITCODE -ne 0 -or $dirty) { throw "Refusing to change a dirty source tree: $Destination" }
    }
    Invoke-Checked 'git' @('-C', $Destination, 'fetch', '--depth=1', 'origin', $Commit)
    Invoke-Checked 'git' @('-C', $Destination, 'checkout', '--detach', $Commit)
}
Checkout-Pinned $lock.openmvs.repository $lock.openmvs.commit $source
Checkout-Pinned $lock.vcpkg.repository $lock.vcpkg.commit $vcpkg
$env:CUDA_PATH = $cuda
$env:CUDA_HOME = $cuda
$env:VCPKG_ROOT = $vcpkg
$env:PATH = (Join-Path $cuda 'bin') + ';' + $env:PATH
$pythonBuild = if ($EnablePython) { 'ON' } else { 'OFF' }
Invoke-Checked (Join-Path $vcpkg 'bootstrap-vcpkg.bat') @('-disableMetrics')
# Resolve CUDA and TIFF explicitly instead of relying on ambient Conda paths.
$arguments = @('-S', $source, '-B', $build, '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
    "-DCMAKE_TOOLCHAIN_FILE=$vcpkg/scripts/buildsystems/vcpkg.cmake", '-DVCPKG_TARGET_TRIPLET=x64-windows',
    "-DVCPKG_INSTALLED_DIR=$installed", '-DOpenMVS_USE_CUDA=ON', '-DOpenMVS_BUILD_VIEWER=OFF',
    "-DOpenMVS_USE_PYTHON=$pythonBuild", "-DCMAKE_CUDA_ARCHITECTURES=$CudaArchitecture", "-DCUDAToolkit_ROOT=$cuda",
    "-DCUDA_TOOLKIT_ROOT_DIR=$cuda", "-DCMAKE_CUDA_COMPILER=$cuda/bin/nvcc.exe",
    "-DCUDA_CUDART=$cuda/lib/x64/cudart.lib", "-DCUDA_cudart_LIBRARY=$cuda/lib/x64/cudart.lib",
    "-DCUDA_cublas_LIBRARY=$cuda/lib/x64/cublas.lib", "-DCUDA_cublasLt_LIBRARY=$cuda/lib/x64/cublasLt.lib",
    "-DCUDA_cufft_LIBRARY=$cuda/lib/x64/cufft.lib", "-DCUDA_cuda_driver_LIBRARY=$cuda/lib/x64/cuda.lib",
    "-DTIFF_LIBRARY_RELEASE=$installed/x64-windows/lib/tiff.lib", "-DTIFF_INCLUDE_DIR=$installed/x64-windows/include")
Invoke-Checked 'cmake' $arguments
Invoke-Checked 'cmake' @('--build', $build, '--config', 'Release', '--target', 'InterfaceCOLMAP', 'DensifyPointCloud', 'ReconstructMesh', 'RefineMesh', 'TextureMesh', '--parallel', '8')
Get-ChildItem -LiteralPath $build -Recurse -Filter DensifyPointCloud.exe | ForEach-Object {
    Copy-Item -LiteralPath (Join-Path $cuda 'bin/cudart64_110.dll') -Destination $_.DirectoryName -Force
}
Write-Output "Build complete: $build. Keep the required runtime DLLs and distribution notices with the CLI tools."
