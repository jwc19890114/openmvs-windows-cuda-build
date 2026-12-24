"""Create a minimal binary bundle and a matching source/provenance bundle.

Developer dependencies: pefile. Fetches open-source dependency archives using their
installed vcpkg SHA512 records; downloads never contain repository credentials.
"""
import argparse
import concurrent.futures
import hashlib
import json
import shutil
import subprocess
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import pefile

TOOLS = ('InterfaceCOLMAP', 'DensifyPointCloud', 'ReconstructMesh', 'RefineMesh', 'TextureMesh')
SYSTEM = {'nvcuda.dll', 'kernel32.dll', 'msvcp140.dll', 'vcomp140.dll', 'vcruntime140.dll',
          'vcruntime140_1.dll', 'concrt140.dll', 'ole32.dll', 'user32.dll', 'advapi32.dll',
          'shell32.dll', 'ws2_32.dll', 'bcrypt.dll', 'ntdll.dll', 'gdi32.dll', 'version.dll'}


def digest(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def git_revision(path):
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def archive_git(repo, revision, target, prefix):
    subprocess.run(['git', '-C', str(repo), 'archive', '--format=tar', '--prefix=' + prefix,
                    '-o', str(target), revision], check=True)


def archive_url(location):
    if not location.startswith('git+'):
        if location.startswith('https://ftpmirror.gnu.org/'):
            return location.replace('https://ftpmirror.gnu.org/', 'https://ftp.gnu.org/gnu/', 1).replace('/gnu/gnu/', '/gnu/')
        return location
    repo, ref = location[4:].rsplit('@', 1)
    path = urllib.parse.urlsplit(repo).path.strip('/').removesuffix('.git')
    if urllib.parse.urlsplit(repo).hostname == 'github.com':
        return f'https://codeload.github.com/{path}/tar.gz/{urllib.parse.quote(ref, safe="")}'
    if urllib.parse.urlsplit(repo).hostname == 'gitlab.com':
        return f'https://gitlab.com/{path}/-/archive/{ref}/{path.split("/")[-1]}-{ref}.tar.gz'
    raise ValueError('Unsupported source host: ' + repo)


def download_source(item, cache, overrides):
    key = item['sha512']
    if key in overrides:
        replacement = overrides[key]
        alternate = cache / 'overrides' / replacement['sha256']
        alternate.parent.mkdir(exist_ok=True)
        if not alternate.exists() or digest(alternate) != replacement['sha256']:
            temporary = alternate.with_suffix('.part')
            with urllib.request.urlopen(replacement['url'], timeout=300) as response, temporary.open('wb') as stream:
                shutil.copyfileobj(response, stream)
            assert digest(temporary) == replacement['sha256'], 'Official replacement source digest mismatch'
            temporary.replace(alternate)
        return alternate
    target = cache / key
    if target.exists() and digest(target, 'sha512') == key:
        return target
    url = archive_url(item['location'])
    request = urllib.request.Request(url, headers={'User-Agent': 'openmvs-windows-cuda-build/1.0'})
    temporary = cache / (key + '.part')
    with urllib.request.urlopen(request, timeout=300) as response, temporary.open('wb') as stream:
        shutil.copyfileobj(response, stream)
    actual = digest(temporary, 'sha512')
    if actual != key:
        raise ValueError('Source SHA512 mismatch for ' + item['port'] + ': ' + url)
    temporary.replace(target)
    return target


def zip_tree(source, destination):
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path in sorted(source.rglob('*')):
            if path.is_file():
                output.write(path, str(path.relative_to(source.parent)).replace('\\', '/'))


def main():
    parser = argparse.ArgumentParser()
    for arg in ('source', 'bin', 'installed', 'vcpkg', 'cuda', 'output', 'validation'):
        parser.add_argument('--' + arg, required=True, type=Path)
    parser.add_argument('--download-sources', action='store_true')
    args = parser.parse_args()
    for name in ('source', 'bin', 'installed', 'vcpkg', 'cuda', 'output', 'validation'):
        setattr(args, name, getattr(args, name).resolve())
    kit = Path(__file__).resolve().parents[1]
    lock = json.loads((kit / 'build-lock.json').read_text(encoding='utf-8'))
    overrides = json.loads((kit / 'source-overrides.json').read_text(encoding='utf-8'))
    assert git_revision(args.source) == lock['openmvs']['commit'], 'Unexpected OpenMVS source revision'
    assert git_revision(args.vcpkg) == lock['vcpkg']['commit'], 'Unexpected vcpkg revision'
    args.output.mkdir(parents=True, exist_ok=True)
    stage = args.output / 'stage'
    stage.mkdir(exist_ok=True)
    stem = 'openmvs-2.4.0-windows-x64-cuda11.8-sm89'
    binary = stage / stem
    binaries = binary / 'bin'
    binaries.mkdir(parents=True, exist_ok=True)
    lookup = {p.name.lower(): p for p in args.bin.iterdir() if p.is_file()}
    pending = [name + '.exe' for name in TOOLS]
    selected, system, imports = {}, set(), {}
    while pending:
        name = pending.pop().lower()
        if name in selected or name in system:
            continue
        if name not in lookup:
            if name.startswith(('api-ms-win-', 'ext-ms-win-')) or name in SYSTEM:
                system.add(name)
                continue
            raise RuntimeError('Unresolved non-system dependency: ' + name)
        source = lookup[name]
        selected[name] = source
        pe = pefile.PE(str(source))
        dependencies = [entry.dll.decode('ascii').lower() for table in ('DIRECTORY_ENTRY_IMPORT', 'DIRECTORY_ENTRY_DELAY_IMPORT')
                        for entry in getattr(pe, table, [])]
        imports[source.name] = dependencies
        pending.extend(dependencies)
    owner = {}
    info = args.installed / 'vcpkg/info'
    for listing in info.glob('*_x64-windows.list'):
        port = listing.name.split('_', 1)[0]
        for line in listing.read_text(encoding='utf-8').splitlines():
            if '/bin/' in line and not '/debug/' in line:
                owner[Path(line).name.lower()] = port
    share = args.installed / 'x64-windows/share'
    files = []
    for name, source in sorted(selected.items()):
        port = owner.get(name)
        if source.suffix.lower() == '.dll' and name != 'cudart64_110.dll':
            assert port, 'No package ownership: ' + name
            assert digest(source) == digest(args.installed / 'x64-windows/bin' / source.name), 'Installed DLL mismatch: ' + name
        elif name == 'cudart64_110.dll':
            assert digest(source) == digest(args.cuda / 'bin' / source.name), 'CUDA runtime mismatch'
            port = 'nvidia-cuda-runtime-11.8'
        shutil.copy2(source, binaries / source.name)
        files.append({'file': 'bin/' + source.name, 'bytes': source.stat().st_size,
                      'sha256': digest(source), 'package': port or 'openmvs-2.4.0'})
    notices = binary / 'licenses'
    for destination, source in [('openmvs/LICENSE', args.source / 'LICENSE'),
                                ('openmvs/COPYRIGHT.md', args.source / 'COPYRIGHT.md'),
                                ('openmvs/IBFS.h', args.source / 'libs/Math/IBFS/IBFS.h'),
                                ('nvidia/CUDA-11.8-EULA.txt', args.cuda / 'EULA.txt')]:
        target = notices / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    resources = []
    for copyright_file in sorted(share.glob('*/copyright')):
        port = copyright_file.parent.name
        dest = notices / 'third-party' / port
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(copyright_file, dest / 'copyright.txt')
        record = copyright_file.parent / 'vcpkg-spdx-resources.json'
        if record.exists():
            shutil.copy2(record, dest / 'sources.json')
            if port != 'cuda':
                for resource in json.loads(record.read_text(encoding='utf-8')).get('packages', []):
                    hashes = {v['algorithm'].lower(): v['checksumValue'] for v in resource.get('checksums', [])}
                    location = resource.get('downloadLocation', '')
                    if 'sha512' in hashes and location.startswith(('https:', 'git+https:')):
                        resources.append({'port': port, 'location': location, 'sha512': hashes['sha512'],
                                          'name': resource.get('packageFileName', resource.get('name', port))})
    for name in ['README.md', 'NOTICE.md', 'LICENSE', 'build-lock.json', 'source-overrides.json']:
        shutil.copy2(kit / name, binary / name)
    validation = json.loads(args.validation.read_text(encoding='utf-8'))
    write_json(binary / 'validation.json', validation)
    manifest = {'openmvs': lock['openmvs'], 'vcpkg': lock['vcpkg'], 'files': files,
                'imports': imports, 'required_system_libraries': sorted(system),
                'dependency_source_resources': resources, 'source_archive_overrides': overrides,
                'licenses_include_build_dependency_superset': True}
    write_json(binary / 'dependency-manifest.json', manifest)
    source_root = stage / (stem + '-source')
    source_root.mkdir(exist_ok=True)
    for repo, revision, name in [(args.source, lock['openmvs']['commit'], 'openmvs'),
                                 (args.vcpkg, lock['vcpkg']['commit'], 'vcpkg')]:
        # Keep Git's generated source archives intact; no repository metadata or local build files.
        archive_git(repo, revision, source_root / (name + '-source.tar'), name + '/')
    shutil.copytree(kit, source_root / 'build-kit', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('.git', '.build', 'dist', '__pycache__', '.env', '.env.*', '.git-credentials', '*.pem', '*.key'))
    shutil.copytree(notices, source_root / 'licenses', dirs_exist_ok=True)
    write_json(source_root / 'dependency-manifest.json', manifest)
    write_json(source_root / 'validation.json', validation)
    failed = []
    if args.download_sources:
        cache = args.output / 'source-cache'
        cache.mkdir(exist_ok=True)
        archived = source_root / 'dependency-sources'
        archived.mkdir(exist_ok=True)
        unique = {r['sha512']: r for r in resources}
        print(f'Fetching {len(unique)} pinned source resources...', flush=True)
        source_files = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            jobs = {pool.submit(download_source, item, cache, overrides): item for item in unique.values()}
            for index, future in enumerate(concurrent.futures.as_completed(jobs), 1):
                item = jobs[future]
                try:
                    path = future.result()
                    # Content-addressed names avoid ambiguous upstream archive names.
                    shutil.copy2(path, archived / (item['port'] + '-' + item['sha512'][:16] + '.source'))
                    source_files.append({'archive': item['port'] + '-' + item['sha512'][:16] + '.source',
                                         'port': item['port'], 'provided_archive_sha256': digest(path),
                                         'vcpkg_resource_sha512': item['sha512'],
                                         'official_release_source': overrides.get(item['sha512'])})
                    print(f'{index}/{len(unique)} source OK: {item["port"]}', flush=True)
                except Exception as error:
                    failed.append({**item, 'error': str(error)})
                    print(f'{index}/{len(unique)} source UNAVAILABLE: {item["port"]}: {type(error).__name__}', flush=True)
        write_json(source_root / 'source-download-failures.json', failed)
        write_json(source_root / 'dependency-sources/source-files.json', source_files)
        # CGAL's official release expands source-control comment keywords and
        # omits some test/license templates. Supply the exact installed source
        # headers as well, so the preferred source used by this build is kept.
        cgal_headers = args.installed / 'x64-windows/include/CGAL'
        if cgal_headers.is_dir():
            with zipfile.ZipFile(archived / 'cgal-exact-installed-headers.zip', 'w', zipfile.ZIP_DEFLATED) as output:
                for path in sorted(cgal_headers.rglob('*')):
                    if path.is_file():
                        output.write(path, 'include/CGAL/' + path.relative_to(cgal_headers).as_posix())
    result = {'binary_tree': str(binary), 'source_tree': str(source_root), 'file_count': len(files),
              'source_download_failures': failed, 'sources_download_requested': args.download_sources,
              'source_tree_ready': args.download_sources and not failed}
    write_json(args.output / 'package-state.json', result)
    zip_tree(binary, args.output / (stem + '.zip'))
    zip_tree(source_root, args.output / (stem + '-source.zip'))
    with (args.output / 'SHA256SUMS.txt').open('w', encoding='ascii') as stream:
        for path in sorted(args.output.glob('*.zip')):
            stream.write(digest(path) + '  ' + path.name + '\n')
    print(json.dumps({**result, 'source_download_failures': len(failed)}, indent=2), flush=True)
    if failed:
        raise SystemExit('Some corresponding source downloads are unavailable; do not publish binary assets yet.')


if __name__ == '__main__':
    main()
