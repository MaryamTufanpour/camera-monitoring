from types import SimpleNamespace as S
import numpy as np
import pytest
from src.detector import Detector, bounding_box, filter_detections


class Model:
    names={0:'person',2:'car',3:'dog'}
    def predict(self,images,**kwargs):
        self.kwargs=kwargs
        return [S(names=self.names,boxes=[S(conf=np.array(.8),cls=np.array(0),xyxy=np.array([[1,2,11+i,22]]))]) for i,_ in enumerate(images)]


def test_batched_predictions(config,frame):
    m=Model(); d=Detector(config['inference'],m)
    result=d.predict([frame.image,frame.image],.4)
    assert len(result)==2 and result[0][0]['bounding_box']['width']==10 and result[1][0]['bounding_box']['width']==11
    assert m.kwargs['device']=='cpu' and m.kwargs['classes']==[0,2] and m.kwargs['conf']==.4


def test_empty(config,frame):
    m=Model(); m.predict=lambda *a,**k:[S(names=m.names,boxes=[])]
    d=Detector(config['inference'],m)
    assert d.predict([frame.image],.5)==[[]]
    assert d.predict([],.5)==[]


def test_filter(detection):
    assert filter_detections([detection],['person'],.9)==[detection]
    assert filter_detections([detection],['person'],.95)==[]
    assert filter_detections([detection],['car'],.2)==[]


def test_bbox(): assert bounding_box([-1,2,100,80],64,48)=={'x':0,'y':2,'width':64,'height':46}


def test_bad_batch(config,frame):
    m=Model(); m.predict=lambda *a,**k:[]
    with pytest.raises(RuntimeError): Detector(config['inference'],m).predict([frame.image],.5)


def test_inference_error(config,frame):
    m=Model()
    def fail(*a,**k): raise OSError('inference failed')
    m.predict=fail
    with pytest.raises(OSError): Detector(config['inference'],m).predict([frame.image],.5)


def test_unknown_class(config):
    config['inference']['target_classes']=['person','alien']
    with pytest.raises(ValueError): Detector(config['inference'],Model())
