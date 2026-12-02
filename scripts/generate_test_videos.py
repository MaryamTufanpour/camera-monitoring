"""Deterministic original synthetic fixtures. FFmpeg only, no Python dependencies."""
import argparse
from pathlib import Path
import subprocess


def generate(output, missing_only=False, seconds=12):
    """Create synthetic clips for four camera streams."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for i in range(1,5):
        path = output/f'camera_{i:03}.mp4'
        if missing_only and path.exists() and path.stat().st_size:
            continue
        tmp = path.with_suffix('.tmp.mp4')
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','lavfi','-i',
                        f'testsrc2=size=640x360:rate=15:duration={seconds}', '-vf', f'hue=h={i*35}',
                        '-an','-c:v','libx264','-threads','2','-preset','ultrafast','-g','15','-pix_fmt','yuv420p',str(tmp)],check=True)
        tmp.replace(path)
        print(path)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', default='data/videos')
    p.add_argument('--missing-only', action='store_true')
    p.add_argument('--seconds', type=int, default=12)
    a = p.parse_args()
    generate(a.output, a.missing_only, a.seconds)
