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