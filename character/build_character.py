"""Build a review candidate from a static GLB. Never write to the game asset tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--rig', type=Path, required=True)
    parser.add_argument('--pose', type=Path, required=True)
    parser.add_argument('--profile', choices=['generic', 'robe'], default='generic')
    parser.add_argument('--arm-deg', type=float)
    parser.add_argument('--split-hands', action='store_true', help='Robe profile only: cut fused cuffs for an engine-side finger rig')
    parser.add_argument('--height', type=float, required=True)
    parser.add_argument('--joints', type=int, required=True)
    parser.add_argument('--max-tris', type=int, required=True)
    parser.add_argument('--max-tex', type=int, required=True)
    parser.add_argument('--render', action='store_true')
    args = parser.parse_args()
    folder = args.directory.resolve()
    scripts = Path(__file__).resolve().parent
    blender = os.environ.get('BLENDER_BIN', 'blender')
    version = subprocess.check_output([blender, '--version'], text=True).splitlines()[0]
    inputs = {key: digest(getattr(args, key)) for key in ('raw', 'rig', 'pose')}
    folder.mkdir(parents=True, exist_ok=False)
    candidate = folder / 'character.glb'

    def run(script, *params):
        cmd = [blender, '-b', '--factory-startup', '--python-exit-code', '1',
               '-P', scripts / script, '--', *params]
        with (folder / (script + '.log')).open('w') as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)

    budget = [f'--height={args.height}', f'--max-tris={args.max_tris}', f'--max-tex={args.max_tex}']
    arm = [] if args.arm_deg is None else [f'--arm-deg={args.arm_deg}']
    if args.split_hands:
        arm.append('--split-hands')
    run('rig_ai_character.py', args.raw.resolve(), candidate, '--rig', args.rig.resolve(),
        '--blend', folder / 'character.blend', '--profile', args.profile, *arm, *budget)
    run('pose_test.py', candidate, folder / 'test', '--pose', args.pose.resolve(),
        f'--joints={args.joints}', *budget, *([] if args.render else ['--check-only']))
    result = json.loads((folder / 'test.pose.json').read_text())
    if args.render:
        run('render_final.py', candidate, folder / 'views')
    report = dict(blender=version, inputs=inputs, options=vars(args), checks=result,
                  sha256=digest(candidate), status='needs-art-and-engine-review')
    (folder / 'candidate.json').write_text(json.dumps(report, default=str, indent=2))
    print(folder / 'candidate.json')


if __name__ == '__main__':
    main()
