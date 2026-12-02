"""Tests for the Grove Base Hat register protocol, using a fake I2C bus."""

from __future__ import annotations

import sys
import types

from station.sensors.base_hat_adc import (
    BASE_HAT_ADDRESSES,
    REG_ADC_MV,
    REG_ADC_RATIO,
    REG_ADC_RAW,
    REG_FIRMWARE,
    REG_PID,
    BaseHatADC,
    identify,
    read_adc,
)


class FakeBus:
    def __init__(self, registers: dict[int, int]) -> None:
        self.registers = registers
        self.selected: int | None = None
        self.closed = False

    def write_byte(self, address: int, register: int) -> None:
        self.selected = register

    def read_word_data(self, address: int, register: int) -> int:
        assert register == self.selected, "register pointer must be set first"
        return self.registers.get(register, 0)

    def close(self) -> None:
        self.closed = True


def test_identify_reads_pid_and_firmware() -> None:
    bus = FakeBus({REG_PID: 0x0004, REG_FIRMWARE: 2})
    assert identify(bus, 0x04) == (0x0004, 2)


def test_identify_rejects_unknown_device() -> None:
    assert identify(FakeBus({REG_PID: 0x1234}), 0x04) is None


def test_read_adc_scales_ratio() -> None:
    bus = FakeBus({REG_ADC_RAW: 812, REG_ADC_MV: 1310, REG_ADC_RATIO: 398})
    assert read_adc(bus, 0x04, 0) == (812, 1310, 39.8)
    assert bus.selected == REG_ADC_RATIO


def test_base_hat_adc_uses_channel_offsets() -> None:
    bus = FakeBus(
        {
            REG_ADC_RAW + 1: 900,
            REG_ADC_MV + 1: 1400,
            REG_ADC_RATIO + 1: 410,
        }
    )
    adc = BaseHatADC(bus=bus)
    assert adc.read(1) == (900, 1400, 41.0)
    adc.close()
    assert not bus.closed, "an injected bus is owned by the caller"


def test_addresses_match_the_hardware_doc() -> None:
    assert BASE_HAT_ADDRESSES == (0x04, 0x08)


def test_finds_the_hat_at_the_second_address(monkeypatch) -> None:
    """On the MM32 boards nothing answers at 0x04, which raises OSError."""

    class OnlyAt08(FakeBus):
        def write_byte(self, address: int, register: int) -> None:
            if address != 0x08:
                raise OSError(121, "Remote I/O error")
            super().write_byte(address, register)

    buses = []

    def open_bus(number):
        buses.append(OnlyAt08({REG_PID: 0x0004, REG_FIRMWARE: 2}))
        return buses[-1]

    monkeypatch.setitem(sys.modules, "smbus2", types.SimpleNamespace(SMBus=open_bus))
    adc = BaseHatADC()
    assert adc.address == 0x08
    assert buses[0].closed and not buses[1].closed
