# Copyright 2025 The mq2_gas Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""Launch file for mq2_gas package."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    """Generate launch description for MQ-2 gas sensor node."""
    pkg_dir = get_package_share_directory('mq2_gas')
    default_params = os.path.join(pkg_dir, 'config', 'mq2_params.yaml')

    return LaunchDescription([
        # ── Launch arguments (override on CLI) ────────
        DeclareLaunchArgument(
            'params_file',
            default_value=default_params,
            description='Full path to the parameter YAML file',
        ),

        # ── MQ-2 Gas Sensor Node ─────────────────────
        Node(
            package='mq2_gas',
            executable='mq2_node.py',
            name='mq2_gas_node',
            output='screen',
            parameters=[LaunchConfiguration('params_file')],
        ),
    ])
