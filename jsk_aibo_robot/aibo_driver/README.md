aibo_driver
===========

## How to setup

see https://wiki.seeedstudio.com/Quantum-Mini-Linux-Development-Kit and use https://drive.google.com/drive/u/1/folders/1EUZUTlVMhlqg82mqEVaZlsr8PLQya9Q1

## How to configure

Use followiing `crontab` settings, each script file are stored in aibo_driver/scripts/internal/

```
# m h  dom mon dow   command
*/5 * * * * /home/pi/sanshiro.sh   2>&1 | logger -t cron
@hourly     /home/pi/make_diary.sh 2>&1 | logger -t cron
@reboot bash -i /home/pi/start.sh  2>&1 | logger -t cron
#
# `journalctl -f -u cron -n 100` to cehck the log
# 

```

## Tips

`mpu6050_driver` settings. Lower pub rate helps CPU usages

```
--- a/config/mpu_settings.yaml
+++ b/config/mpu_settings.yaml
@@ -1,18 +1,20 @@
 # I2C Bus URI used to comunicate with I2C devices (default: "/dev/i2c-1")
-bus_uri: "/dev/i2c-1"
+bus_uri: "/dev/i2c-0"

 # I2C address of MPU6050 (default: 0x68)
 mpu_address: 0x68

 # Frequency in Hertz wich IMU data is published (default: 30)
-pub_rate: 25
+pub_rate: 10
```
