"""Create a local annotated JPEG from a saved frame and its detection message."""
import argparse,json
from pathlib import Path
import cv2

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('message',help='JSON file from consumer (message or wrapper)'); p.add_argument('--root',default='outputs/frames'); p.add_argument('--output',default='outputs/annotated.jpg'); a=p.parse_args()
    msg=json.loads(Path(a.message).read_text()); msg=msg.get('message',msg)
    if not msg['frame_ref']: p.error('No saved frame for this message')
    image=cv2.imread(str(Path(a.root)/msg['frame_ref'].removeprefix('frames/')))
    if image is None: p.error('Frame cannot be read')
    for d in msg['results']:
        b=d['bounding_box']; x,y=b['x'],b['y']; cv2.rectangle(image,(x,y),(x+b['width'],y+b['height']),(0,255,0),2)
        cv2.putText(image,f"{d['object_id']} {d['class']} {d['confidence']:.2f}",(x,max(y-5,15)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,0),1)
    Path(a.output).parent.mkdir(parents=True,exist_ok=True)
    if not cv2.imwrite(a.output,image): raise OSError('Unable to write output image')
    print(a.output)
