"""Build a source-only ZIP deterministically; never include local secrets."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent
NAMES = ('.env.example', '.gitignore', 'README.md', 'SPECIFICATION.md', 'VALIDATION.json', 'build_zip.py', 'examples/buyer.py', 'package.json', 'src/keygen.ts', 'src/product.ts', 'src/server.ts', 'test/product.test.ts', 'tsconfig.json')

def build():
    entries = {}
    for name in NAMES:
        path = ROOT / name
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError('Symlinks are not allowed: ' + name)
        if not path.is_file():
            raise FileNotFoundError(name)
        entries[name] = path.read_bytes()
    manifest = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}
    entries['PACKAGE_MANIFEST.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    output = ROOT / 'output'
    if output.is_symlink():
        raise ValueError('Output directory cannot be a symlink')
    output.mkdir(exist_ok=True)
    target = output / 'commerceos_direct_seller_rebuilt.zip'
    sidecar = output / (target.name + '.sha256')
    if target.is_symlink() or sidecar.is_symlink():
        raise ValueError('Output files cannot be symlinks')
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo('commerceos-direct-seller/' + name, (2026, 10, 15, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compresslevel=9)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError('Archive CRC failure')
        for name, digest in manifest.items():
            if hashlib.sha256(archive.read('commerceos-direct-seller/' + name)).hexdigest() != digest:
                raise ValueError('Manifest mismatch: ' + name)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    sidecar.write_text(digest + '  ' + target.name + '\n', encoding='utf-8')
    print(json.dumps({'archive': target.name, 'files': len(entries), 'bytes': target.stat().st_size, 'sha256': digest}))

if __name__ == '__main__':
    build()
