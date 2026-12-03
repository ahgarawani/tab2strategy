"""Extract explicitly selected classroom resources without executing/importing them."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):h.update(part)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=ROOT/'outputs/focused_course/resources');args=p.parse_args()
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    config=json.loads((ROOT/'config/focused_course_resources.json').read_text())
    archive=ROOT/config['archive'];archive_hash=digest(archive)
    manifest_path=output/'manifest.json'
    if manifest_path.exists() and json.loads(manifest_path.read_text())['archive_sha256']!=archive_hash:
        raise ValueError('Archive differs; use another output directory')
    resources=[]
    with ZipFile(archive) as z:
        for name in config['resources']:
            member=PurePosixPath(name)
            if member.is_absolute() or '..' in member.parts or any(':' in p for p in member.parts):raise ValueError('Unsafe member')
            info=z.getinfo(name)
            if info.file_size>20*1024*1024 or (info.external_attr>>16)&0o170000==0o120000:raise ValueError('Unsupported archive member')
            target=output/'files'/str(member)
            if not target.resolve().is_relative_to(output) or target.is_symlink():raise ValueError('Unsafe output path')
            payload=z.read(info);expected=sha256(payload).hexdigest()
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() and digest(target)!=expected:raise ValueError('Resource edited; preserve your work and choose another output directory')
            if not target.exists():target.write_bytes(payload)
            resources.append({'path':name,'bytes':len(payload),'sha256':expected})
    manifest={'archive':config['archive'],'archive_sha256':archive_hash,'resources':resources,
              'scripts_executed':False,'nested_archives_extracted':False,'vendor_objects_imported':False,
              'vendor_exercises_executed':False,'scope':'Byte-identical file preparation only; not platform validation'}
    manifest_path.write_text(json.dumps(manifest,indent=2)+'\n')
    (output/'README.md').write_text('# Focused course resources\n\nOriginal selected files are under `files/`, with course paths preserved.\n'
      'See manifest.json for hashes. Preparation runs no archive code and imports no vendor objects.\n'
      'Embedded HTML, JavaScript, notebooks and packages require inspection and environment adaptation before use.\n'
      'The exercise guide is docs/study/FOCUSED_STRATEGY_COURSE.md.\n')
    print(json.dumps({'resources':len(resources),'output':str(output),'vendor_exercises_executed':False}))


if __name__=='__main__':main()
