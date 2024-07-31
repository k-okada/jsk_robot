aibo_driver
===========

## How to setup

see https://wiki.seeedstudio.com/Quantum-Mini-Linux-Development-Kit and use https://drive.google.com/drive/u/1/folders/1EUZUTlVMhlqg82mqEVaZlsr8PLQya9Q1

## How to configure

Use followiing `crontab` settings, each script file are stored in aibo_driver/scripts/internal/

To avoid all robot write their diaries at exactly the same time, add `sleep $((RANDOM / 30))` before executing `./make_diary.sh`. This will delay the execution of script by 0-10 min, as `RANDOM` returns an integer value between 0 to 32767. Do not forget to add `SHELL=/bin/bash` on top of your file.

```
SHELL=/bin/bash
# https://superuser.com/questions/264528/problem-with-random-in-crontab
# m h  dom mon dow   command
*/5 * * * * /home/pi/sanshiro.sh   2>&1 | logger -t cron
@hourly     sleep $((RANDOM / 30)); /home/pi/make_diary.sh 2>&1 | logger -t cron
@reboot bash -i /home/pi/start.sh  2>&1 | logger -t cron
#
# `journalctl -f -u cron -n 100` to check the log
# 

```

`start.sh` uses START_COMMAND to keep bash running after command execution. Please add following line to your `~/.bashrc` file:
```
# https://unix.stackexchange.com/a/123192
if [[ -n "START_COMMAND" ]]; then
  start_command="$START_COMMAND"
  unset START_COMMAND
  history -s "$start_command"
  eval "$start_command"
fi
```

Enable tmux panes have their own history, add following line to your `~/.bashrc` file:
```
# https://stackoverflow.com/questions/55816863/how-can-i-make-all-tmux-panes-have-their-own-unique-shell-history
if [[ $TMUX_PANE ]]; then
  HISTFILE=$HOME/.bash_history_tmux_${TMUX_PANE:1}
fi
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
