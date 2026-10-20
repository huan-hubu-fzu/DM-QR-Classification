from .fake_quant import fake_quantize_per_channel, fake_quantize_per_tensor
from .observers import MinMaxObserver, MovingAverageMinMaxObserver

__all__ = [
    "fake_quantize_per_channel",
    "fake_quantize_per_tensor",
    "MinMaxObserver",
    "MovingAverageMinMaxObserver",
]
