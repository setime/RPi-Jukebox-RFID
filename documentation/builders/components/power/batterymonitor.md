# Battery Monitor

> [!CAUTION]
> Lithium and other batteries are dangerous and must be treated with care.
> Rechargeable Lithium Ion batteries are potentially hazardous and can
> present a serious **FIRE HAZARD** if damaged, defective, or improperly used.
> Do not use this circuit for a lithium-ion battery without the expertise and
> training in handling and using batteries of this type.
> Use appropriate test equipment and safety protocols during development.
> There is no warranty, this may not work as expected!

## Battery Monitor based on a ADS1015

The script in [src/jukebox/components/battery_monitor/batt_mon_i2c_ads1015/\_\_init\_\_.py](../../../../src/jukebox/components/battery_monitor/batt_mon_i2c_ads1015/__init__.py) is intended to read out the voltage of a single Cell LiIon Battery using a [CY-ADS1015 Board](https://www.adafruit.com/product/1083):

```text
                                              3.3V
                                               +
                                               |
                                          .----o----.
                    ___                   |         |  SDA
          .--------|___|---o----o---------o AIN0    o------
          |         2MΩ    |    |         |         |  SCL
          |               .-.   |         | ADS1015 o------
         ---              | |  ---        |         |
 Battery  -          1.5MΩ| |  ---100nF   '----o----'
 2.9V-4.2V|               '-'   |              |
          |                |    |              |
         ===              ===  ===            ===
```

> [!WARNING]
>
> * the circuit is constantly draining the battery! (leak current up to: 2.1µA)
> * the time between sample needs to be a minimum 1sec with this high impedance voltage divider don't use the continuous conversion method!

## Battery Monitor based on an INA219

The script in [src/jukebox/components/battery_monitor/batt_mon_i2c_ina219/\_\_init\_\_.py](../../../../src/jukebox/components/battery_monitor/batt_mon_i2c_ina219/__init__.py) is intended to read out the voltage of a single cell or multiple LiIon Battery using a [INA219 Board](https://www.adafruit.com/product/904):

```text
                                                  3.3V
                                                   +
                                                   |
                                              .----o----.
                                              |         |  SDA
              .-------------------------------o AIN     o------
              |                               | INA219  |  SCL
              |                    .----------o AOUT    o------
             ---                   |          |         |
     Battery  -           Regulator + Raspi   '----o----'
     2.9V-4.2V|                    |               |
              |                    |               |
             ===                  ===             ===
```

## Battery Monitor based on a BQ25895 charger

Many battery and UPS HATs use the TI BQ25895 charger IC (I2C address `0x6A`).
Besides the battery voltage it reports whether the battery is charging, what
powers the system, the charge current, the battery temperature state and
faults. The settings page shows all of this in the system status card.

The driver in
[src/jukebox/components/battery_monitor/batt_mon_i2c_bq25895/\_\_init\_\_.py](../../../../src/jukebox/components/battery_monitor/batt_mon_i2c_bq25895/__init__.py)
talks to the chip through the kernel's `/dev/i2c-N` interface, so no extra
Python package is required. Enable I2C (for example with `raspi-config`) and
make sure the Phoniebox user is in the `i2c` group. Check that the chip answers
with `i2cdetect -y 1`.

```yaml
modules:
  named:
    battmon: battery_monitor.batt_mon_i2c_bq25895
battmon:
  bq25895:
    bus: 1
    address: 0x6A
  warning_action:
  all_clear_action:
```

Restart the Jukebox service afterwards. The percentage is estimated from the
battery voltage with a rough single-cell LiPo/Li-ion curve; it is only
meaningful with low load and while not charging.

On every reading the driver follows the vendor procedure: it sets the minimum
system voltage to 3.0 V (so the monitor keeps working on battery alone), resets
the charger watchdog and triggers a one-shot ADC conversion.

## Configuration example

The battery monitoring is configured in the jukebox.yml file.

The "battmon" module has to be added to the modules setting.

```yaml
modules:
  named:
    # Do not change the order!
    publishing: publishing
    ...
    battmon: battery_monitor.batt_mon_i2c_ina219
```

The battmon module needs further configuration:

```yaml
battmon:
  scale_to_phy_num: 1
  scale_to_phy_denom: 0
  warning_action:
  all_clear_action:
```

The setting "scale_to_phy_denom" does not influence the INA219. However, the scale can be adjusted to fit multiple LiIon cells.
