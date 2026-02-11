# Contributing to mq2_gas

Thank you for your interest in contributing!

## How to contribute

1. Fork this repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit your changes (`git commit -am 'Add my feature'`)
4. Push to the branch (`git push origin feature/my-feature`)
5. Open a Pull Request

## Development Setup

```bash
cd ~/ros2_ws
colcon build --packages-select mq2_gas --symlink-install
source install/setup.bash
```

## Testing

```bash
colcon test --packages-select mq2_gas
colcon test-result --verbose
```

## Code Style

This project follows ROS2 Python style guidelines:
- PEP 257 docstrings
- flake8 linting
- ament_copyright headers
