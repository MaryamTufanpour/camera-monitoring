import argparse
from src.config import load_config
from src.frame_storage import FrameStorage

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--config',default='config/config.yaml')
    c=load_config(p.parse_args().config)['storage']
    print('Removed:',FrameStorage(c['directory']).cleanup(c['retention_days']))
