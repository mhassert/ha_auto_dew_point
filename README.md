
# Auto Dew Point

Auto Dew Point is a Home Assistant custom integration that creates dew-point
sensors for devices with exactly one temperature sensor and one humidity sensor.
It supports temperature sources in Celsius or Fahrenheit and humidity in percent;
calculated dew points are reported in Celsius. Devices with ambiguous source
sensors are skipped.

## Source requirements

The source entities must belong to the same Home Assistant device and meet these
requirements:

- Temperature: a sensor entity with the temperature device class and a unit of
  Celsius or Fahrenheit.
- Humidity: a sensor entity with the humidity device class and a unit of percent
  (`%`).
- Both entities must be enabled and associated with a device in Home Assistant.

The integration creates a dew-point sensor only when the device has exactly one
eligible temperature entity and exactly one eligible humidity entity. If either
type has multiple eligible entities, the device is skipped until the ambiguity is
resolved. Disabling an otherwise eligible entity excludes it from discovery. The
integration also watches for source entity changes while it is loaded and updates
the generated sensor accordingly.

## Installation

Install with HACS, or copy `custom_components/auto_dew_point` into your Home
Assistant configuration's `custom_components` directory and restart Home
Assistant.

## Setup

In Home Assistant, go to **Settings → Devices & services → Add integration**,
then select **Auto Dew Point**. The integration discovers eligible devices
automatically; no additional options are required.
