import sys
import json
import queue
import time
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import cv2
import numpy as np
import zxingcpp
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'camera_app'))
from detection import locate
from pipeline import worker
from keyboard import Edge
from startup import await_ready

class Tests(unittest.TestCase):
    def test_blank(self):
        for value in (0,128,255):
            image,reason,meta=locate(np.full((288,288,3),value,np.uint8))
            self.assertIsNone(image)
            self.assertEqual(reason,'near_uniform_no_candidate')

    def test_readable_codes(self):
        for fmt in (zxingcpp.BarcodeFormat.QRCode,zxingcpp.BarcodeFormat.DataMatrix):
            a=np.asarray(zxingcpp.write_barcode(fmt,'V264 test',256,256))
            image,reason,meta=locate(cv2.cvtColor(a,cv2.COLOR_GRAY2BGR))
            self.assertIsNotNone(image)
            self.assertTrue(meta['presence_confirmed'])

    def test_undecodable_texture_is_explicitly_unverified(self):
        a=np.random.default_rng(1).integers(0,255,(288,288,3),dtype=np.uint8)
        image,reason,meta=locate(a)
        self.assertIsNotNone(image)
        self.assertFalse(meta['presence_confirmed'])

    def test_key_hold(self):
        e=Edge()
        self.assertTrue(e.update(True,True,True))
        self.assertFalse(e.update(True,True,True))

    def test_startup_success_and_error(self):
        q=queue.Queue(); q.put(('ready',None))
        self.assertGreaterEqual(await_ready(q,Mock()),0)
        q.put(('error','test'))
        with self.assertRaises(RuntimeError):
            await_ready(q,Mock())

    def test_none_timing_and_skip(self):
        with tempfile.TemporaryDirectory() as d,patch('pipeline.JtagTransport') as cls:
            root=Path(d); (root/'images').mkdir()
            requests,replies=queue.Queue(),queue.Queue(); stop=threading.Event()
            thread=threading.Thread(target=worker,args=(requests,replies,stop,root))
            thread.start()
            try:
                self.assertEqual(replies.get(timeout=3)[0],'ready')
                requests.put((1,np.full((288,288,3),255,np.uint8),time.perf_counter()))
                kind,(result,image)=replies.get(timeout=3)
                self.assertEqual(kind,'result')
                self.assertEqual(result['prediction'],'None')
                self.assertGreater(result['total_ms'],0)
                self.assertGreaterEqual(result['total_ms'],result['detect_ms'])
                cls.return_value.infer.assert_not_called()
            finally:
                stop.set(); thread.join(3)

if __name__=='__main__':
    unittest.main()
