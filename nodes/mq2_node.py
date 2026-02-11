#!/usr/bin/env python3
# Copyright 2025 The mq2_gas Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""ROS2 node for MQ-2 gas sensor — publishes gas concentration via ADS1115 ADC."""

import time

from mq2_gas.mq2_driver import FakeMQ2Driver
from mq2_gas.mq2_driver import MQ2Driver
from rcl_interfaces.msg import SetParametersResult
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32
from std_srvs.srv import Trigger


class MQ2GasNode(Node):
    """ROS2 node for MQ-2 gas/smoke sensor."""

    def __init__(self):
        """Initialize MQ-2 gas sensor node."""
        super().__init__('mq2_gas_node')

        # ── Declare parameters ────────────────────────────────────
        self.declare_parameter('fake_mode', True)
        self.declare_parameter('i2c_bus', 1)
        self.declare_parameter('adc_address', 0x48)
        self.declare_parameter('adc_channel', 0)
        self.declare_parameter('pga_gain', 1)
        self.declare_parameter('publish_rate', 1.0)
        self.declare_parameter('vcc', 5.0)
        self.declare_parameter('rl', 10.0)
        self.declare_parameter('r0', 10.0)

        # ── Read parameters ───────────────────────────────────────
        self.fake_mode = self.get_parameter('fake_mode').value
        self.bus_num = self.get_parameter('i2c_bus').value
        self.adc_addr = self.get_parameter('adc_address').value
        self.adc_ch = self.get_parameter('adc_channel').value
        self.pga = self.get_parameter('pga_gain').value
        rate = self.get_parameter('publish_rate').value
        self.vcc = self.get_parameter('vcc').value
        self.rl = self.get_parameter('rl').value
        self.r0 = self.get_parameter('r0').value

        # ── PPM bias (set by calibration) ─────────────────────────
        self.ppm_bias = 0.0

        # ── Initialise driver ─────────────────────────────────────
        self._init_driver()

        # ── Publishers ────────────────────────────────────────────
        self.pub_ppm = self.create_publisher(Float32, 'mq2/lpg_ppm', 10)
        self.pub_voltage = self.create_publisher(Float32, 'mq2/voltage', 10)

        self.timer = self.create_timer(1.0 / rate, self._timer_cb)
        self.get_logger().info(
            f'Publishing on "mq2/lpg_ppm", "mq2/voltage" @ {rate} Hz')

        # ── Services ──────────────────────────────────────────────
        self.create_service(Trigger, 'mq2/calibrate', self._calibrate_cb)
        self.create_service(Trigger, 'mq2/reset', self._reset_cb)
        self.get_logger().info('Services: "mq2/calibrate", "mq2/reset"')

        # ── Parameter change callback ─────────────────────────────
        self.add_on_set_parameters_callback(self._on_param_change)

    # ── Driver init helper ───────────────────────────────────────
    def _init_driver(self):
        """Initialize the MQ-2 driver based on fake_mode setting."""
        if self.fake_mode:
            self.driver = FakeMQ2Driver(r0=self.r0)
            self.get_logger().info(
                'FAKE MODE enabled — generating random gas sensor data')
        else:
            try:
                self.driver = MQ2Driver(
                    bus=self.bus_num, adc_address=self.adc_addr,
                    adc_channel=self.adc_ch, pga_gain=self.pga,
                    vcc=self.vcc, rl=self.rl, r0=self.r0)
                self.get_logger().info(
                    f'MQ-2 initialised via ADS1115  bus={self.bus_num}  '
                    f'adc=0x{self.adc_addr:02X}  ch={self.adc_ch}')
            except Exception as e:
                self.get_logger().fatal(f'Failed to open MQ-2: {e}')
                raise

    # ── Timer callback ───────────────────────────────────────────
    def _timer_cb(self):
        """Read gas sensor and publish PPM + raw voltage."""
        try:
            ppm = self.driver.read_ppm_lpg()
            voltage = self.driver.read_voltage()
        except Exception as e:
            self.get_logger().warn(
                f'Read error: {e}', throttle_duration_sec=2.0)
            return

        ppm_msg = Float32()
        ppm_msg.data = max(0.0, ppm - self.ppm_bias)
        self.pub_ppm.publish(ppm_msg)

        v_msg = Float32()
        v_msg.data = voltage
        self.pub_voltage.publish(v_msg)

    # ── Service: /mq2/calibrate ──────────────────────────────────
    def _calibrate_cb(self, request, response):
        """Calibrate in clean air — set baseline PPM as bias."""
        if self.fake_mode:
            response.success = True
            response.message = 'Calibration complete (fake)'
            self.get_logger().info('Calibration requested in fake mode — skipped')
            return response

        self.get_logger().info(
            'Calibrating MQ-2 in clean air for 5 seconds...')
        samples = []
        end_time = time.monotonic() + 5.0
        while time.monotonic() < end_time:
            try:
                ppm = self.driver.read_ppm_lpg()
                samples.append(ppm)
            except Exception:
                pass
            time.sleep(0.1)

        if not samples:
            response.success = False
            response.message = 'Calibration failed — no samples collected'
            return response

        self.ppm_bias = sum(samples) / len(samples)
        response.success = True
        response.message = (
            f'Calibration complete — {len(samples)} samples, '
            f'baseline={self.ppm_bias:.1f} PPM')
        self.get_logger().info(response.message)
        return response

    # ── Service: /mq2/reset ──────────────────────────────────────
    def _reset_cb(self, request, response):
        """Handle reset service request."""
        self.ppm_bias = 0.0
        self.driver.close()
        self._init_driver()

        response.success = True
        response.message = 'Sensor reset complete'
        self.get_logger().info(response.message)
        return response

    # ── Runtime parameter change ─────────────────────────────────
    def _on_param_change(self, params):
        """Handle runtime parameter changes for publish_rate."""
        for param in params:
            if param.name == 'publish_rate':
                new_rate = param.value
                if new_rate <= 0.0:
                    return SetParametersResult(
                        successful=False,
                        reason='publish_rate must be > 0')
                self.timer.cancel()
                self.timer = self.create_timer(1.0 / new_rate, self._timer_cb)
                self.get_logger().info(f'publish_rate changed to {new_rate} Hz')
        return SetParametersResult(successful=True)


def main(args=None):
    """Entry point for the MQ-2 gas sensor node."""
    rclpy.init(args=args)
    node = MQ2GasNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.driver.close()
        node.destroy_node()
        try:
            rclpy.shutdown()
        except Exception:
            pass


if __name__ == '__main__':
    main()
