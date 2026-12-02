"""Register-level access to the Grove Base Hat ADC.

The Base Hat carries an STM32F030F4 (newer boards an MM32F031), **not** an
ADS1015. A register is selected with ``write_byte`` and read back as a 16-bit
word. This module is the one place that knows the protocol; both the
environment check and the light sensor use it.

Registers:
    0x00  product id (0x0004 Pi HAT, 0x0005 Pi Zero HAT)
    0x02  firmware version
    0x10+ch  raw 12-bit value (0..4095)
    0x20+ch  input voltage in mV
    0x29  Grove supply voltage in mV
    0x30+ch  input/supply ratio in 0.1 % steps
"""

from __future__ import annotations

from typing import Any

I2C_BUS = 1
BASE_HAT_ADDRESSES = (0x04, 0x08)  # STM32 and MM32 variants

REG_PID = 0x00
REG_FIRMWARE = 0x02
REG_ADC_RAW = 0x10
REG_ADC_MV = 0x20
REG_SUPPLY_MV = 0x29
REG_ADC_RATIO = 0x30

PID_NAMES = {
    0x0004: "Grove Base Hat for Raspberry Pi",
    0x0005: "Grove Base Hat for Raspberry Pi Zero",
}


def read_register(bus: Any, address: int, register: int) -> int:
    """Select ``register`` and read its 16-bit value."""
    bus.write_byte(address, register)
    return bus.read_word_data(address, register)


def identify(bus: Any, address: int) -> tuple[int, int] | None:
    """Return ``(product_id, firmware)`` if a Base Hat answers at ``address``."""
    pid = read_register(bus, address, REG_PID)
    if pid not in PID_NAMES:
        return None
    return pid, read_register(bus, address, REG_FIRMWARE)


def read_adc(bus: Any, address: int, channel: int) -> tuple[int, int, float]:
    """Return ``(raw 0..4095, mV, percent of supply)`` for one ADC channel."""
    raw = read_register(bus, address, REG_ADC_RAW + channel)
    millivolts = read_register(bus, address, REG_ADC_MV + channel)
    ratio = read_register(bus, address, REG_ADC_RATIO + channel) / 10.0
    return raw, millivolts, ratio


class BaseHatADC:
    """Open the HAT controller and read its analogue channels.

    Pass ``bus`` to inject a fake in tests; otherwise an ``smbus2.SMBus`` is
    opened lazily and the HAT is located by its product ID.
    """

    def __init__(self, address: int | None = None, bus: Any | None = None) -> None:
        self.address = address
        self.pid: int | None = None
        self.firmware: int | None = None
        self._owns_bus = bus is None
        self._bus: Any = bus

        if bus is not None:
            return

        from smbus2 import SMBus  # lazy: keeps the package importable off-Pi

        candidates = (address,) if address is not None else BASE_HAT_ADDRESSES
        for candidate in candidates:
            candidate_bus = SMBus(I2C_BUS)
            try:
                info = identify(candidate_bus, candidate)
            except OSError:  # nothing answers there: try the other address
                info = None
            if info is not None:
                self._bus = candidate_bus
                self.address = candidate
                self.pid, self.firmware = info
                return
            candidate_bus.close()

        addresses = " or ".join(f"0x{addr:02x}" for addr in candidates)
        raise OSError(
            f"no Grove Base Hat found at {addresses} - check that it is seated "
            "and that I2C is enabled"
        )

    def read(self, channel: int) -> tuple[int, int, float]:
        return read_adc(self._bus, self.address, channel)

    def close(self) -> None:
        if self._owns_bus and self._bus is not None:
            self._bus.close()
