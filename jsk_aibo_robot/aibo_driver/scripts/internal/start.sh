tmux new -d -s my-session "START_COMMAND='top -c' bash" \; \
            new-window -d "START_COMMAND='sudo journalctl -f -u cron' bash" \; next-window \; \
            new-window -d "ping -c 1 -W 120 8.8.8.8; START_COMMAND='source ~/catkin_ws/devel/setup.bash; rosclean purge -y; roscore' bash" \; next-window \; \
            new-window -d "START_COMMAND='source ~/catkin_ws/devel/setup.bash; roslaunch --screen --wait aibo_driver aibo_driver.launch' bash" \; next-window \; \
            new-window -d "START_COMMAND='source ~/catkin_ws/devel/setup.bash; roslaunch --screen --wait database_talker aibo_diary.launch' bash" \; next-window \; \
            new-window -d "START_COMMAND='source ~/catkin_ws/devel/setup.bash; roslaunch --screen --wait database_talker make_aibo_diary.launch' bash" \; next-window \; \
            new-window -d "START_COMMAND='watch cat /sys/devices/virtual/thermal/thermal_zone0/temp' bash" \; next-window \; \
            new-window -d 'bash -i' \; next-window \; \
                attach \;

            # new-window -d "bash -i <<< 'ping -c 1 -W 120 8.8.8.8; source ~/catkin_ws/devel/setup.bash; roscore; exec </dev/tty'" \; next-window \; \
            # new-window -d "bash -i <<< 'source ~/catkin_ws/devel/setup.bash; roslaunch --screen --wait aibo_driver aibo_driver.launch; exec </dev/tty'" \; next-window \; \
            # new-window -d "bash -i <<< 'source ~/catkin_ws/devel/setup.bash; roslaunch --screen --wait database_talker aibo_diary.launch; exec </dev/tty'" \; next-window \; \
            # new-window -d "bash -i <<< 'source ~/catkin_ws/devel/setup.bash; roslaunch --screen --wait database_talker make_aibo_diary.launch; exec </dev/tty'" \; next-window \; \
            # new-window -d 'bash -i' \; next-window \; \
            #     attach \;
