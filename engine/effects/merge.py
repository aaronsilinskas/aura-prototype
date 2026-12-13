from __future__ import annotations

from engine.state import EffectReceipt, MergeStrategy

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    from effects.effect import PixelBuffer

_FULL_LEVEL: Final = 256


def _level_of(receipt: EffectReceipt | None) -> int:
    """The receipt's brightness as an integer scale in ``0..256``, where 256 is full.

    A channel scaled as ``(channel * level) >> 8`` is within one step of
    ``int(channel * brightness)``.
    """
    return _FULL_LEVEL if receipt is None else int(receipt.brightness * _FULL_LEVEL + 0.5)


def _scale_into(dest: list[int], offset: int, src: list[int], count: int, level: int) -> None:
    for i in range(count):
        c = src[i]
        dest[offset + i] = (
            ((((c >> 16) & 255) * level >> 8) << 16)
            | ((((c >> 8) & 255) * level >> 8) << 8)
            | ((c & 255) * level >> 8)
        )


class SplitMerge(MergeStrategy):
    """Divides the region into one contiguous, non-overlapping part per buffer."""

    def prepare_buffers(self, buffers: list[PixelBuffer]) -> None:
        """Size each buffer to its contiguous slice of the full region, bottom-to-top.

        The region divides evenly by ``len(buffers)`` where possible; the
        first ``region % len(buffers)`` parts each get one extra pixel.  When
        there are more buffers than pixels, the surplus buffers are sized to
        zero.
        """
        region = buffers[0].capacity
        base, remainder = divmod(region, len(buffers))
        for i, buf in enumerate(buffers):
            buf.resize(base + 1 if i < remainder else base)

    def merge(
        self, buffers: list[PixelBuffer], receipts: list[EffectReceipt | None]
    ) -> PixelBuffer:
        """Copy each buffer's (brightness-scaled) part into its slice of ``buffers[0]``."""
        dest = buffers[0]
        dest_raw = dest.raw
        region = dest.capacity
        offset = 0
        for k in range(len(buffers)):
            buf = buffers[k]
            src = buf.raw
            level = _level_of(receipts[k])
            part_len = len(buf)
            if level != _FULL_LEVEL:
                _scale_into(dest_raw, offset, src, part_len, level)
            elif buf is not dest:
                for i in range(part_len):
                    dest_raw[offset + i] = src[i]
            offset += part_len
        dest.resize(region)
        return dest


class AdditiveMerge(MergeStrategy):
    """Composites all buffers over the full region by per-channel additive blend."""

    def prepare_buffers(self, buffers: list[PixelBuffer]) -> None:
        region = buffers[0].capacity
        for buf in buffers:
            buf.resize(region)

    def merge(
        self, buffers: list[PixelBuffer], receipts: list[EffectReceipt | None]
    ) -> PixelBuffer:
        dest = buffers[0]
        dest_raw = dest.raw
        region = len(dest)
        level = _level_of(receipts[0])
        if level != _FULL_LEVEL:
            _scale_into(dest_raw, 0, dest_raw, region, level)

        for k in range(1, len(buffers)):
            src = buffers[k].raw
            level = _level_of(receipts[k])
            for i in range(region):
                c1 = dest_raw[i]
                c2 = src[i]
                r = min(255, ((c1 >> 16) & 255) + (((c2 >> 16) & 255) * level >> 8))
                g = min(255, ((c1 >> 8) & 255) + (((c2 >> 8) & 255) * level >> 8))
                b = min(255, (c1 & 255) + ((c2 & 255) * level >> 8))
                dest_raw[i] = (r << 16) | (g << 8) | b
        return dest


SPLIT: Final = SplitMerge()
ADDITIVE: Final = AdditiveMerge()
