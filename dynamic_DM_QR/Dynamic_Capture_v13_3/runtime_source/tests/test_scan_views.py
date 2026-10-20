import unittest
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from camera.fpga.scan_views import make_scan_plan,map_box_to_frame


class ScanPlanTest(unittest.TestCase):
    def test_center_priority_and_zoom(self):
        views=make_scan_plan((480,640,3))
        self.assertEqual(views[0].name,'full')
        self.assertEqual(views[1].name,'center_1p5x')
        self.assertGreaterEqual(views[3].scale,2.7)

    def test_detail_tiles_cover_every_pixel(self):
        views=make_scan_plan((480,640,3))
        cover=np.zeros((480,640),np.uint8)
        for view in views:
            if view.name.startswith('detail_'):
                cover[view.y0:view.y1,view.x0:view.x1]=1
        self.assertTrue(cover.all())

    def test_coordinates_return_to_source_frame(self):
        center=make_scan_plan((480,640,3))[1]
        self.assertEqual(map_box_to_frame([0,0,127,127],center,(480,640,3)),
                         [center.x0,center.y0,center.x1-1,center.y1-1])

    def test_no_image_content_dependency(self):
        a=make_scan_plan(np.zeros((480,640,3),np.uint8).shape)
        b=make_scan_plan(np.random.default_rng(1).integers(0,256,(480,640,3),np.uint8).shape)
        self.assertEqual(a,b)

if __name__=='__main__': unittest.main(verbosity=2)
