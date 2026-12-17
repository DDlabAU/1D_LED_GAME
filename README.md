# 1D LED Game

A compact, one-dimensional reaction game built with an addressable LED strip and arcade controls. This repository includes the game firmware and an SVG file for the enclosure.

## Hardware

- Adafruit ESP32 Feather S3
- NeoPixel addressable LED strip
- Arcade buttons
- Small solenoid with a motor controller driver for haptic feedback
- External power supply
- Power switch
- Wiring and connectors

## Files

- `src/` — ESP32 game firmware
- `*.svg` — Enclosure layout and dimensions

## Features

- LED-based game mechanics displayed along a single strip
- Arcade button controls
- Haptic feedback from a solenoid
- Portable enclosure with an external power switch

## Assembly

1. Cut and assemble the enclosure using the included SVG file.
2. Wire the NeoPixel strip, arcade buttons, solenoid, and power switch to the ESP32 Feather S3 and controller board.
3. Upload the game firmware to the ESP32 using Arduino IDE or your preferred ESP32 development environment.
4. Verify the power supply and wiring before closing the enclosure.
