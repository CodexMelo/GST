import os
import tempfile

from gst.ocr.region import RegionManager, RegionSelector
from gst.ocr.ocr_engine import OCREngine, available_engines
from gst.ocr.ocr_pipeline import OCRPipeline
from gst.settings.settings import Settings


def test_ocr_imports():
    assert isinstance(available_engines(), list)
    rm = RegionManager()
    rm.add("r1", 0, 0, 10, 10)
    assert len(rm.regions) == 1
    rm.remove(0)
    assert len(rm.regions) == 0


def test_ocr_pipeline_constructs():
    s = Settings(path=os.path.join(tempfile.mkdtemp(), "c.json"))
    rm = RegionManager(s)
    engines = available_engines()
    if not engines:
        return
    oe = OCREngine(engine=engines[0])
    # translator may be heavy; use a fake
    class FakeTranslator:
        def translate(self, text, src_lang="auto"):
            return text
    pipe = OCRPipeline(settings=s, region_manager=rm, ocr_engine=oe, translator=FakeTranslator())
    assert pipe is not None
    assert not pipe.is_running
