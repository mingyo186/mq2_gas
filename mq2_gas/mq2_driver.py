# Copyright 2025 The mq2_gas Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""MQ-2 gas sensor driver — reads analog voltage via ADS1115 ADC."""

import math
import random
import struct
import time


class FakeMQ2Driver:
    """Fake driver that generates random gas sensor data."""

    def __init__(self, **kwargs):
        """Initialize fake driver."""
        self._r0 = kwargs.get('r0', 10.0)

    def read_voltage(self) -> float:
        """Return simulated sensor voltage."""
        return random.gauss(1.0, 0.05)

    def read_rs_r0(self) -> float:
        """Return simulated Rs/R0 ratio (clean air ~9.8)."""
        return random.gauss(9.8, 0.3)

    def read_ppm_lpg(self) -> float:
        """Return simulated LPG concentration in PPM."""
        return random.gauss(50.0, 5.0)

    def close(self):
        """Close fake driver (no-op)."""


class MQ2Driver:
    """Driver for MQ-2 gas sensor via ADS1115 ADC."""

    # ADS1115 registers and constants (same as ads1115_driver)
    _REG_CONVERSION = 0x00
    _REG_CONFIG = 0x01
    _MUX_SINGLE = {0: 0x4000, 1: 0x5000, 2: 0x6000, 3: 0x7000}
    _PGA_TABLE = {
        0: (0x0000, 6.144), 1: (0x0200, 4.096), 2: (0x0400, 2.048),
        3: (0x0600, 1.024), 4: (0x0800, 0.512), 5: (0x0A00, 0.256),
    }

    # MQ-2 datasheet curve approximation (log-log scale)
    # LPG:  log(ppm) = (log(Rs/R0) - 0.467) / -0.358
    # Smoke: log(ppm) = (log(Rs/R0) - 0.551) / -0.448
    _LPG_B = 0.467
    _LPG_M = -0.358
    _SMOKE_B = 0.551
    _SMOKE_M = -0.448

    def __init__(self, bus: int = 1, adc_address: int = 0x48,
                 adc_channel: int = 0, pga_gain: int = 1,
                 vcc: float = 5.0, rl: float = 10.0, r0: float = 10.0):
        """Initialize MQ-2 driver with ADS1115 ADC."""
        from smbus2 import SMBus

        self._bus = SMBus(bus)
        self._adc_addr = adc_address
        self._channel = adc_channel
        self._pga_bits = self._PGA_TABLE[pga_gain][0]
        self._fs_voltage = self._PGA_TABLE[pga_gain][1]
        self._vcc = vcc
        self._rl = rl      # Load resistance in kOhm
        self._r0 = r0       # Sensor resistance in clean air (kOhm)

    def read_voltage(self) -> float:
        """Read analog voltage from MQ-2 sensor via ADS1115."""
        mux = self._MUX_SINGLE[self._channel]
        config = (0x8000 | mux | self._pga_bits | 0x0100 | 0x0080 | 0x0003)
        self._bus.write_i2c_block_data(
            self._adc_addr, self._REG_CONFIG,
            [(config >> 8) & 0xFF, config & 0xFF])

        for _ in range(100):
            buf = self._bus.read_i2c_block_data(
                self._adc_addr, self._REG_CONFIG, 2)
            if buf[0] & 0x80:
                break
            time.sleep(0.001)

        raw = self._bus.read_i2c_block_data(
            self._adc_addr, self._REG_CONVERSION, 2)
        value = struct.unpack('>h', bytes(raw))[0]
        return value * self._fs_voltage / 32767.0

    def read_rs_r0(self) -> float:
        """Calculate Rs/R0 ratio from sensor voltage."""
        vout = self.read_voltage()
        if vout <= 0.0:
            return 999.0
        # Rs = RL * (VCC / Vout - 1)
        rs = self._rl * (self._vcc / vout - 1.0)
        return rs / self._r0

    def read_ppm_lpg(self) -> float:
        """Calculate approximate LPG concentration in PPM."""
        ratio = self.read_rs_r0()
        if ratio <= 0.0:
            return 0.0
        log_ppm = (math.log10(ratio) - self._LPG_B) / self._LPG_M
        return max(0.0, 10.0 ** log_ppm)

    def read_ppm_smoke(self) -> float:
        """Calculate approximate smoke concentration in PPM."""
        ratio = self.read_rs_r0()
        if ratio <= 0.0:
            return 0.0
        log_ppm = (math.log10(ratio) - self._SMOKE_B) / self._SMOKE_M
        return max(0.0, 10.0 ** log_ppm)

    def close(self):
        """Close the I2C bus connection."""
        self._bus.close()
