import unittest
from periodic_incident_detector import Detector
def win(second,value):
    return {"at":"2026-01-01T10:00:%02dZ"%second,"samples":[value]*5,"median":value}
class DetectorTest(unittest.TestCase):
    def test_requires_two_nominal_two_degraded(self):
        d=Detector()
        for i,v in enumerate((10,11,120)):
            self.assertIsNone(d.observe(win(i,v)))
        result=d.observe(win(3,121))
        self.assertEqual(result["state"],"DETECTED")
        self.assertEqual(result["baseline"],win(1,11))
        self.assertEqual(result["incident"],win(3,121))
        self.assertIs(result["action_authorized"],False)
        with self.assertRaises(ValueError):d.observe(win(4,120))
    def test_unavailable_breaks_both_streaks(self):
        d=Detector()
        for w in (win(0,10),None,win(1,10)):
            self.assertIsNone(d.observe(w))
        self.assertEqual(d.state,"COMMISSIONING")
        d.observe(win(2,10));d.observe(win(3,120));d.observe(None)
        self.assertIsNone(d.observe(win(4,120)))
        self.assertEqual(d.observe(win(5,120))["state"],"DETECTED")
    def test_transient_and_nominal_no_detection(self):
        d=Detector()
        for i,v in enumerate((10,10,120,10,120,10,20,20)):
            self.assertIsNone(d.observe(win(i,v)))
    def test_wrong_samples_or_time(self):
        d=Detector()
        d.observe(win(1,10))
        for w in (win(1,10),dict(win(2,10),median=12),dict(win(2,10),samples=[10]*4),
                  dict(win(2,10),samples=[True]*5,median=True)):
            with self.assertRaises(ValueError):d.observe(w)
    def test_no_aliasing(self):
        d=Detector();w=win(0,10);d.observe(w);w["samples"][0]=900
        self.assertEqual(d.baseline["samples"],[10]*5)
if __name__=="__main__":unittest.main()
