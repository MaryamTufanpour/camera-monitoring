import copy
import pytest
from scripts.evaluate_model import evaluate_scores,validate_annotations,recommend


@pytest.fixture
def annotation():
    """Provide positive and negative video intervals for evaluation."""
    return {'target_class':'person','positive_intervals':[{'start':2,'end':5},{'start':8,'end':10}],'negative_intervals':[{'start':0,'end':2},{'start':5,'end':8}]}


def test_false_alarm_delay_missed(annotation):
    """Verify false alarms, detection delays, misses, and threshold selection."""
    samples=[(0,.8),(.5,.8),(1,0),(1.5,.9),(2,0),(3,.7),(4,.9),(5,.1),(6,.8),(7,.8),(8,0),(9,.1)]
    r=evaluate_scores(samples,annotation,.5)
    assert r['false_alarm_events']==3 and r['false_alarms_per_hour']==2160
    assert r['detected_intervals']==1 and r['missed_intervals']==1 and r['detection_rate']==.5
    assert r['mean_first_detection_delay_s']==1
    r2=evaluate_scores(samples,annotation,.5,2)
    assert r2['false_alarm_events']==2 and r2['mean_first_detection_delay_s']==2
    assert recommend([r,r2])==r2


@pytest.mark.parametrize('bad',[{'start':-1,'end':1},{'start':3,'end':2},{'start':3,'end':4},{'start':10,'end':99}])
def test_invalid(annotation,bad):
    """Verify invalid or overlapping annotation intervals are rejected."""
    annotation['negative_intervals']=[bad]
    with pytest.raises(ValueError): validate_annotations(annotation,10)


def test_no_observations(annotation):
    """Verify empty samples produce no rates or threshold recommendation."""
    r=evaluate_scores([],annotation,.5)
    assert r['detection_rate'] is None and r['false_alarms_per_hour'] is None and recommend([r]) is None
