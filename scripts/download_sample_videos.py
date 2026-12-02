"""Download a user-selected licensed video and normalize it for RTSP publication."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import urllib.request


def download(url, camera, license_note, directory='data/videos'):
    """Download a camera clip, convert it to H.264, and save its attribution."""
    if not url.startswith(('https://','http://')) or camera not in [f'camera_{i:03}' for i in range(1,5)]:
        raise ValueError('Provide an HTTP(S) URL and camera_001..004')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory/f'{camera}.mp4'
    with tempfile.TemporaryDirectory() as tmp:
        original = Path(tmp)/'video'
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'CameraMonitoringAssignment/1.0 (educational sample download)'}),timeout=60) as response, original.open('wb') as f:
            while chunk := response.read(1024*1024):
                f.write(chunk)
        result = target.with_suffix('.tmp.mp4')
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(original),'-map','0:v:0','-an','-c:v','libx264','-threads','2','-pix_fmt','yuv420p',str(result)],check=True)
        result.replace(target)
    (directory/f'{camera}.license.txt').write_text(f'Source: {url}\nLicense and attribution: {license_note}\n', encoding='utf-8')
    print(target)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url')
    p.add_argument('--camera')
    p.add_argument('--license',help='License, author, attribution, source page')
    p.add_argument('--demo-set',action='store_true',help='Download two licensed Wikimedia videos and reuse them for four streams')
    a=p.parse_args()
    if a.demo_set:
        import shutil
        sources=[('https://upload.wikimedia.org/wikipedia/commons/d/d2/People_waiting_to_cross_the_street.webm', 'Amada44; CC BY-SA 3.0 https://creativecommons.org/licenses/by-sa/3.0/ ; source https://commons.wikimedia.org/wiki/File:People_waiting_to_cross_the_street.webm ; transcoded to H.264, audio removed'),
                 ('https://upload.wikimedia.org/wikipedia/commons/7/70/Street_traffic.webm', 'Editor (YouTube); CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ ; source https://commons.wikimedia.org/wiki/File:Street_traffic.webm ; transcoded to H.264, audio removed')]
        for i,(url,note) in enumerate(sources,1):
            download(url,f'camera_{i:03}',note)
            for ext in ('.mp4','.license.txt'):
                shutil.copy2(f'data/videos/camera_{i:03}{ext}',f'data/videos/camera_{i+2:03}{ext}')
    elif all((a.url,a.camera,a.license)):
        download(a.url,a.camera,a.license)
    else:
        p.error('Use --demo-set or supply --url, --camera and --license')
