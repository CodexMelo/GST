import pytest

from gst.audio_capture.device_manager import list_output_devices, default_device_name


def test_list_devices():
    devs = list_output_devices()
    assert isinstance(devs, list)
    if not devs:
        pytest.skip("nenhum dispositivo de áudio nesta máquina (CI/headless)")
    assert default_device_name() is not None
