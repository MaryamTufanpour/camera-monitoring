import copy
import pytest
import yaml
from src.config import load_config, select_device


def test_valid(config):
    """Verify the sample configuration contains four cameras with two enabled."""
    assert len(config['cameras'])==4
    assert sum(c['enabled'] for c in config['cameras'])==2


@pytest.mark.parametrize('case',['duplicate','threshold','interval','batch','device','missing','storage','decoder','empty_classes','timeout','bad_id','url','topics'])
def test_invalid(config,tmp_path,case):
    """Verify invalid configuration settings raise a validation error."""
    c=copy.deepcopy(config)
    if case=='duplicate': c['cameras'][1]['id']=c['cameras'][0]['id']
    if case=='threshold': c['cameras'][0]['confidence_threshold']=1.5
    if case=='interval': c['cameras'][0]['frame_interval']=0
    if case=='batch': c['inference']['batch_size']=0
    if case=='device': c['inference']['device']='tpu'
    if case=='missing': del c['kafka']
    if case=='storage': c['storage']['directory']=str(tmp_path/'file'); (tmp_path/'file').touch()
    if case=='decoder': c['pipeline']['decoder']='x'
    if case=='empty_classes': c['inference']['target_classes']=[]
    if case=='timeout': c['pipeline']['read_timeout_seconds']=0
    if case=='bad_id': c['cameras'][0]['id']='../../x'
    if case=='url': c['cameras'][0]['url']='local.mp4'
    if case=='topics': c['kafka']['camera_status_topic']=c['kafka']['detections_topic']
    p=tmp_path/'bad.yml'; p.write_text(yaml.safe_dump(c))
    with pytest.raises(ValueError): load_config(p)


def test_yaml_error(tmp_path):
    """Verify malformed YAML raises a parsing error."""
    p=tmp_path/'bad.yml'; p.write_text('foo: [')
    with pytest.raises(yaml.YAMLError): load_config(p)


@pytest.mark.parametrize('mode,available,expected',[('cpu',True,'cpu'),('auto',False,'cpu'),('auto',True,'cuda'),('cuda',True,'cuda')])
def test_device(mode,available,expected):
    """Verify device selection for each mode and CUDA availability."""
    assert select_device(mode,available)==expected


def test_cuda_missing():
    """Verify explicitly requesting unavailable CUDA raises an error."""
    with pytest.raises(RuntimeError): select_device('cuda',False)


def test_host_override(monkeypatch):
    """Verify environment overrides for RTSP and Kafka hosts."""
    monkeypatch.setenv('RTSP_HOST','localhost'); monkeypatch.setenv('KAFKA_BOOTSTRAP','localhost:29092')
    c=load_config('config/config.yaml')
    assert c['cameras'][0]['url'].startswith('rtsp://localhost:')
    assert c['kafka']['bootstrap_servers']=='localhost:29092'
