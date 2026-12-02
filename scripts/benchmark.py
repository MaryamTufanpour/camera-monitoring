"""Run the actual pipeline for a timed measurement window; not a simulator."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
from src.main import run


def main():
    """Run a timed pipeline benchmark and report where results were saved."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--duration',type=float,default=600)
    p.add_argument('--config',default='config/config.yaml')
    p.add_argument('--cameras',type=int,choices=[2,4])
    p.add_argument('--output')
    a=p.parse_args()
    if a.duration<=0: p.error('duration must be positive')
    output=a.output or str(Path('outputs/benchmarks')/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    run(a.config,a.duration,output,a.cameras)
    print(f'Results: {output}/summary.json and raw.jsonl')


if __name__=='__main__':
    main()
