"""Interval-level evaluation with video-time delays and negative alert episodes."""
import argparse
import json
import math
from pathlib import Path
import cv2
from src.config import load_config
from src.detector import Detector


def validate_annotations(data, duration=None):
    """Validate the target class and nonoverlapping annotation intervals."""
    if not isinstance(data, dict) or not isinstance(data.get('target_class'), str) or not data['target_class']:
        raise ValueError('target_class required')
    combined=[]
    for key in ('positive_intervals','negative_intervals'):
        intervals=data.get(key)
        if not isinstance(intervals,list) or not intervals:
            raise ValueError(f'{key} must contain at least one interval')
        for interval in intervals:
            try:
                start,end=interval['start'],interval['end']
                if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (start,end)) or not 0<=start<end or (duration is not None and end>duration+1e-6):
                    raise ValueError('Invalid interval bounds')
            except (KeyError,TypeError) as e:
                raise ValueError('Invalid interval') from e
            combined.append((start,end))
    combined.sort()
    if any(b[0]<a[1] for a,b in zip(combined,combined[1:])):
        raise ValueError('Intervals must not overlap')
    return data


def confirmed(scores, threshold, consecutive):
    """Yield a confirmation flag per score based on consecutive hits."""
    count=0
    for score in scores:
        count=count+1 if score>=threshold and score>0 else 0
        yield count>=consecutive


def evaluate_scores(samples, annotations, threshold, consecutive=1):
    """Measure detection rates, delays, and false alarms from timed scores."""
    # Samples pair video seconds in order with peak target confidence (0 if absent).
    validate_annotations(annotations)
    if not 0<=threshold<=1 or consecutive<1:
        raise ValueError('Invalid threshold or confirmation length')
    delays=[]; missed=[]; false_alarms=[]; false_positive_times=[]; uncovered=[]
    for interval in annotations['positive_intervals']:
        subset=[(t,s) for t,s in samples if interval['start']<=t<interval['end']]
        if not subset:
            uncovered.append(interval); continue
        hit=next((t for (t,_), yes in zip(subset, confirmed((s for _,s in subset),threshold,consecutive)) if yes),None)
        if hit is None:
            missed.append(interval)
        else:
            delays.append({'start':interval['start'],'delay_s':hit-interval['start'],'first_detection_s':hit})
    negative_seconds=0
    for interval in annotations['negative_intervals']:
        subset=[(t,s) for t,s in samples if interval['start']<=t<interval['end']]
        if not subset:
            uncovered.append(interval); continue
        negative_seconds+=interval['end']-interval['start']
        previous=False
        for (t,_), yes in zip(subset,confirmed((s for _,s in subset),threshold,consecutive)):
            if yes and not previous:
                false_alarms.append(t)
            if yes:
                false_positive_times.append(t)
            previous=yes
    total=len(delays)+len(missed)
    return {'threshold':threshold,'consecutive':consecutive,'negative_seconds':negative_seconds,
            'false_alarm_events':len(false_alarms),'false_alarms_per_hour':len(false_alarms)*3600/negative_seconds if negative_seconds else None,
            'detected_intervals':len(delays),'missed_intervals':len(missed),'detection_rate':len(delays)/total if total else None,
            'mean_first_detection_delay_s':sum(x['delay_s'] for x in delays)/len(delays) if delays else None,
            'first_detection_delays':delays,'missed_positive_intervals':missed,'false_alarm_times_s':false_alarms,
            'false_positive_examples_s':false_positive_times[:5], 'uncovered_intervals':uncovered}


def recommend(rows):
    """Select the best threshold result with complete interval coverage."""
    valid=[r for r in rows if r['detection_rate'] is not None and r['false_alarms_per_hour'] is not None and not r['uncovered_intervals']]
    if not valid: return None
    # Prefer detection coverage, then false alarms, then delay, then higher threshold.
    return min(valid,key=lambda r:(-r['detection_rate'],r['false_alarms_per_hour'],r['mean_first_detection_delay_s'] if r['mean_first_detection_delay_s'] is not None else float('inf'),-r['threshold']))


def evaluate(video, annotations_path, config, thresholds, consecutive, output):
    """Score detections on an annotated video and save the evaluation results."""
    data=validate_annotations(json.loads(Path(annotations_path).read_text()))
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    cap=cv2.VideoCapture(str(video))
    if not cap.isOpened(): raise ValueError('Cannot open evaluation video')
    try:
        fps=cap.get(cv2.CAP_PROP_FPS); n=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(fps) or fps<=0 or n<=0: raise ValueError('A constant-FPS video with known duration is required')
        validate_annotations(data,n/fps)
        c=dict(config['inference'],target_classes=[data['target_class']])
        detector=Detector(c)
        samples=[]; frame_index=0
        while True:
            ok,image=cap.read()
            if not ok: break
            t=frame_index/fps
            detections=detector.predict([image],max(.001,min(thresholds)))[0]
            samples.append((t,max((d['confidence'] for d in detections),default=0)))
            frame_index+=1
        if not samples or frame_index < n-1:
            raise RuntimeError(f'Video decode incomplete: {frame_index}/{n} frames')
        rows=[evaluate_scores(samples,data,t,k) for k in sorted(set([1,consecutive])) for t in thresholds]
        chosen=recommend([r for r in rows if r['consecutive']==consecutive])
        result={'video':str(video),'fps':fps,'decoded_frames':frame_index,'model':c['model'],'target_class':data['target_class'],
                'threshold_results':rows,'recommended':chosen,'timestamp_method':'frame_index / constant FPS'}
        (output/'scores.json').write_text(json.dumps(samples))
        (output/'evaluation.json').write_text(json.dumps(result,indent=2))
        # Save representative mistakes, with predictions drawn at the chosen threshold.
        if chosen:
            examples=[('false_positive',t) for t in chosen['false_positive_examples_s'][:3]]+[( 'missed_interval', (x['start']+x['end'])/2) for x in chosen['missed_positive_intervals'][:3]]
            for i,(kind,t) in enumerate(examples):
                cap.set(cv2.CAP_PROP_POS_FRAMES,int(t*fps)); ok,image=cap.read()
                if not ok: continue
                for d in detector.predict([image],max(.001,chosen['threshold']))[0]:
                    b=d['bounding_box']; x,y=b['x'],b['y']
                    cv2.rectangle(image,(x,y),(x+b['width'],y+b['height']),(0,255,0),2)
                    cv2.putText(image,f"{d['class']} {d['confidence']:.2f}",(x,max(15,y-4)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,0),1)
                cv2.imwrite(str(output/f'{kind}_{i}_{t:.2f}s.jpg'),image)
        return result
    finally: cap.release()


def main():
    """Run the video evaluation from command-line arguments."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--video',required=True); p.add_argument('--annotations',required=True)
    p.add_argument('--config',default='config/config.yaml'); p.add_argument('--thresholds',type=float,nargs='+',default=[.3,.4,.5,.6,.7])
    p.add_argument('--consecutive',type=int,default=3); p.add_argument('--output',default='outputs/evaluation/run1')
    a=p.parse_args()
    if any(not 0<x<=1 for x in a.thresholds) or a.consecutive<1: p.error('Invalid thresholds or consecutive')
    result=evaluate(a.video,a.annotations,load_config(a.config),a.thresholds,a.consecutive,a.output)
    print(json.dumps(result['recommended'],indent=2))

if __name__=='__main__': main()
